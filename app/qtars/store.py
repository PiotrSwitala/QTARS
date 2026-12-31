"""The stick: certificates, reports and settings. It is only writable while something is being saved."""
import datetime, json, os, re, shutil, subprocess, threading, zipfile

MEDIUM = "/run/live/medium"


class Store:
    def __init__(self, folder=MEDIUM, mounted=True):
        self.dir, self.mounted, self.lock, self.depth = folder, mounted, threading.RLock(), 0
        self.can = not mounted or self._type() in ("vfat", "exfat")

    def _type(self):
        try:
            with open("/proc/mounts") as f:
                return next((x.split()[2] for x in f if x.split()[1] == self.dir), "")
        except OSError:
            return ""

    def _mount(self, how):
        subprocess.run(["mount", "-o", "remount," + how, self.dir], check=how == "rw", capture_output=True, timeout=60)

    def __enter__(self):
        self.lock.acquire()
        try:
            if self.mounted and self.depth == 0:
                self._mount("rw")
        except Exception:
            self.lock.release()
            raise
        self.depth += 1
        return self

    def __exit__(self, *a):
        self.depth -= 1
        try:
            if self.mounted and self.depth == 0:
                os.sync()
                self._mount("ro")
        finally:
            self.lock.release()

    def path(self, *p):
        return os.path.join(self.dir, *p)

    def write(self, name, data):
        """Written beside it first, so a stick pulled out too early keeps the old file."""
        p = self.path(*name.split("/"))
        with self:
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p + ".new", "wb") as f:
                f.write(data if isinstance(data, bytes) else data.encode())
                f.flush()
                os.fsync(f.fileno())
            os.replace(p + ".new", p)
        return p

    def read_json(self, name, default):
        try:
            with open(self.path(*name.split("/")), encoding="utf-8-sig") as f:
                v = json.load(f)
            return v if isinstance(v, type(default)) else default
        except (OSError, ValueError):
            return default

    def read_text(self, name):
        try:
            with open(self.path(*name.split("/")), encoding="utf-8") as f:
                return f.read(4096).strip()
        except OSError:
            return ""

    def write_json(self, name, v):
        self.write(name, json.dumps(v, ensure_ascii=False, indent=1))

    def reports(self):
        """Every finished test on the stick, the newest first."""
        out = []
        try:
            names = os.listdir(self.path("raporty"))
        except OSError:
            return out
        for n in names:
            if n.endswith(".zip"):
                try:
                    with zipfile.ZipFile(self.path("raporty", n)) as z:
                        r = json.loads(z.read("qtars.json"))
                    out.append({**r, "file": n[:-4]})
                except (OSError, KeyError, ValueError, zipfile.BadZipFile):
                    pass
        return sorted(out, key=lambda r: r.get("when", ""), reverse=True)

    def next_number(self, year):
        """QTARS-2026-000123: one more than the highest on this stick, whether counted in its settings or in a file name."""
        top = self.read_json("raporty/licznik.json", {}).get(str(year), 0)
        try:
            for n in os.listdir(self.path("raporty")):
                m = re.match(rf"QTARS-{year}-(\d{{6}})", n)
                top = max(top, int(m[1])) if m else top
        except OSError:
            pass
        return top + 1

    def use_number(self, year, n):
        self.write_json("raporty/licznik.json", {**self.read_json("raporty/licznik.json", {}), str(year): n})

    def retire(self, name):
        """A memory report that went into a certificate can't be used for the next machine."""
        with self:
            os.makedirs(self.path("raporty", "processed"), exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            if os.path.exists(self.path(name)):
                shutil.move(self.path(name), self.path("raporty", "processed", f"{stamp}_{name}"))


def safe(s):
    return re.sub(r"[^A-Za-z0-9-]+", "-", s).strip("-")[:40] or "NO-SN"
