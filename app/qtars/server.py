"""The screen's own little server: only this machine can reach it (127.0.0.1), and nothing goes out."""
import json, math, os, struct, subprocess, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from . import cert
from .checks import GROUPS, T, charging, connectors, mhz, plugged
from .inputs import Inputs

WEB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web")
KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml"}


class Hands:
    """What the tests by hand need from the machine."""

    def __init__(self, box):
        self.b, self.inputs, self.cam, self.frame, self.speed = box, Inputs(box), None, b"", {}

    def tone(self, side):
        """A second of sound on the left, the right, or both."""
        rate, out = 48000, bytearray()
        for i in range(rate):
            v = int(9000 * math.sin(2 * math.pi * 440 * i / rate) * min(1, i / 2000, (rate - i) / 2000))
            out += struct.pack("<hh", v if side in ("l", "b") else 0, v if side in ("r", "b") else 0)
        p = "/run/qtars-user/tone.wav" if self.b.fake is None else os.devnull
        with open(p, "wb") as f:
            f.write(b"RIFF" + struct.pack("<I", 36 + len(out)) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, 2, rate, rate * 4, 4, 16) + b"data" + struct.pack("<I", len(out)) + out)
        self.b.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "0"], user=True, name="sound")
        self.b.run(["wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "0.7"], user=True, name="sound")
        rc, out = self.b.run(["pw-play", p], user=True, name="sound-play", limit=10)
        return {"ok": rc == 0}

    def record(self):
        """Three seconds from the microphone: how loud it was, 0 to 100, and then it is played back."""
        p = "/run/qtars-user/mic.wav"
        self.b.run(["wpctl", "set-mute", "@DEFAULT_AUDIO_SOURCE@", "0"], user=True, name="sound")
        self.b.run(["timeout", "3", "pw-record", "--rate", "48000", "--channels", "1", "--format", "s16", p], user=True, name="sound-record", limit=10)
        d = self.b.bytes(p)[44:]
        if len(d) < 20000:
            return {"ok": False}
        v = struct.unpack(f"<{len(d) // 2}h", d[:len(d) // 2 * 2])[9600:]
        rms = math.sqrt(sum(x * x for x in v) / len(v))
        self.b.run(["pw-play", p], user=True, name="sound-play", limit=10)
        try:
            os.remove(self.b.path(p))
        except OSError:
            pass
        return {"ok": True, "level": max(0, min(100, round((20 * math.log10(max(rms, 1) / 32768) + 70) / 60 * 100)))}

    def camera(self, on):
        if self.cam:
            self.cam.kill()
            self.cam = None
        self.frame = b""
        for dev in self.b.glob("/dev/video*") if on else []:
            if "Video Capture" not in self.b.run(["v4l2-ctl", "-d", dev, "--info"], name="camera")[1].split("Device Caps")[-1]:
                continue
            self.b.run(["v4l2-ctl", "-d", dev, "--list-formats-ext"], name="camera")
            p = self.cam = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-f", "v4l2", "-video_size", "1280x720", "-i", dev, "-r", "8", "-q:v", "6", "-f", "mjpeg", "-"],
                                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)

            def read():
                buf = b""
                while True:
                    x = p.stdout.read1(65536)
                    if not x:
                        break
                    buf += x
                    e = buf.rfind(b"\xff\xd9")
                    s = buf.rfind(b"\xff\xd8", 0, e)
                    if s >= 0 and e > s:
                        self.frame, buf = buf[s:e + 2], buf[e + 2:]
            threading.Thread(target=read, daemon=True).start()
            return {"ok": True}
        return {"ok": False}

    def work(self, where):
        """How much the processor does in 10 seconds, with the charger and without it."""
        on = plugged(self.b)
        if where == "ac" and on is False or where == "battery" and on:
            return {"ok": False, "plugged": on}
        t0 = time.monotonic()
        rc, out = self.b.run(["stress-ng", "--cpu", "0", "--cpu-method", "matrixprod", "--timeout", "10s", "--metrics-brief"], limit=40, name="speed-" + where)
        n = next((float(x.split()[4]) for x in out.splitlines() if " cpu " in x and len(x.split()) > 8 and x.split()[3] == "cpu"), 0)
        self.speed[where] = n
        a, z = self.speed.get("ac"), self.speed.get("battery")
        return {"ok": bool(n), "drop": max(0, round(100 * (1 - z / a))) if a and z else None, "seconds": round(time.monotonic() - t0)}

    def screens(self):
        c = connectors(self.b)
        return {"outside": [x["name"] for x in c if not x["inside"]], "on": [x["name"] for x in c if not x["inside"] and x["on"]]}


def make(session, port=8044, off=lambda: None):
    hands = Hands(session.b)
    base = {"tests": {str(n): {"en": t[0], "pl": t[1], "kind": t[2], "quick": bool(t[3])} for n, t in T.items()},
            "groups": [{"en": a, "pl": b, "from": c, "to": d} for a, b, c, d in GROUPS]}

    def act(name, d):
        s = session
        if name == "lang":
            s.set_lang(d.get("lang"))
        elif name == "confirm" and s.phase == "before" and int(d.get("n", 0)) in s.confirm:
            s.confirm[int(d["n"])] = {"ok": bool(d.get("ok")), "note": str(d.get("note", ""))[:300]}
        elif name == "tester" and s.phase == "before":
            s.tester = str(d.get("name", ""))[:60]
        elif name == "memtest" and s.phase == "before":
            s.look_memtest()
            s.asked = bool(d.get("mine"))
        elif name == "wipe":
            return {"ok": s.set_wipe(d.get("on"), d.get("dev"), d.get("ok"), d.get("word"))}
        elif name == "says" and s.phase == "before":
            s.says[10] = charging(s.b)
        elif name == "start":
            return {"ok": s.start(d.get("mode"), bool(d.get("without")))}
        elif name == "resume":
            return {"ok": s.resume()}
        elif name == "forget":
            s.unfinished = None
        elif name in ("skip", "stop", "back"):
            getattr(s, name)()
        elif name == "hand":
            return {"ok": s.hand(int(d.get("n", 0)), d.get("r"), d.get("en", ""), d.get("pl", ""), d.get("note", ""))}
        elif name == "finish":
            return {"ok": s.finish()}
        elif name == "notes" and not s.saved:
            s.notes = str(d.get("text", ""))[:1000]
        elif name == "save":
            return {"ok": bool(s.save()), "error": s.error}
        elif name == "off":
            off()
        elif name == "inputs":
            hands.inputs.start() if d.get("on") else hands.inputs.finish()
        elif name == "tone":
            return hands.tone(d.get("side", "b"))
        elif name == "record":
            return hands.record()
        elif name == "camera":
            return hands.camera(bool(d.get("on")))
        elif name == "work":
            return hands.work(d.get("where"))
        else:
            return {"ok": False}
        return {"ok": True}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def out(self, body, kind="application/json; charset=utf-8", code=200):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def js(self, v, code=200):
            self.out(json.dumps(v, ensure_ascii=False).encode(), code=code)

        def ours(self):
            return self.headers.get("Host", "") in (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")

        def do_GET(self):
            try:
                self.show()
            except (BrokenPipeError, ConnectionResetError):
                pass
            except Exception as e:      # the page asks again a moment later
                self.js({"error": type(e).__name__}, 500)

        def show(self):
            p = self.path.split("?")[0]
            if not self.ours():
                return self.js({}, 403)
            if p == "/api/base":
                return self.js(base)
            if p == "/api/state":
                return self.js(session.state())
            if p == "/api/inputs":
                return self.js({"keys": hands.inputs.keys, "jack": hands.inputs.jack, "ports": hands.inputs.look() if hands.inputs.on else 0, "screens": hands.screens(),
                                "plugged": plugged(session.b), "mhz": mhz(session.b)})
            if p == "/api/camera.jpg":
                return self.out(hands.frame, "image/jpeg", 200 if hands.frame else 404)
            if p == "/api/certificate.html":
                n = (session.saved or {}).get("number") or ("QTARS-…" if session.certified else None)
                return self.out(cert.page(session.data(n), session.lang).encode(), KINDS[".html"])
            if p == "/api/reports":
                r = session.store.reports()
                keep = ("number", "when", "verdict", "certified", "file", "machine", "mode")
                e = session.earlier()
                return self.js({"reports": [{k: x.get(k) for k in keep} for x in r], "earlier": e and {"when": e["when"], "results": e["results"], "number": e.get("number")}})
            f = os.path.realpath(os.path.join(WEB, p.lstrip("/") or "index.html"))
            if f.startswith(os.path.realpath(WEB) + os.sep) and os.path.isfile(f):
                with open(f, "rb") as x:
                    return self.out(x.read(), KINDS.get(os.path.splitext(f)[1], "application/octet-stream"))
            self.js({}, 404)

        def do_POST(self):
            if not self.ours() or not self.path.startswith("/api/") or self.headers.get("Content-Type") != "application/json":
                return self.js({}, 403)
            try:
                d = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
                self.js(act(self.path[5:], d if isinstance(d, dict) else {}))
            except (ValueError, TypeError) as e:
                self.js({"ok": False, "error": str(e)}, 400)
            except Exception as e:      # a tool that was stopped or gave no answer: the page says it didn't work
                self.js({"ok": False, "error": type(e).__name__})

    return ThreadingHTTPServer(("127.0.0.1", port), H)
