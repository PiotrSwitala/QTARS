"""The machine under test: its files and the free tools. Tests of the code give it a made-up root folder and made-up answers."""
import glob, os, signal, subprocess, threading, time


class Stopped(Exception):
    """The tester pressed Stop or Skip."""


class NoAnswer(Exception):
    """A tool went past its time limit."""


class Box:
    def __init__(self, root="/", fake=None):
        self.root, self.fake, self.raw, self.stop, self.lock = root.rstrip("/"), fake, {}, threading.Event(), threading.Lock()

    def path(self, p):
        return self.root + p

    def read(self, p, default=""):
        try:
            with open(self.path(p), "rb") as f:
                return f.read().decode("utf-8", "replace").strip("\0 \n\t")
        except OSError:
            return default

    def bytes(self, p):
        try:
            with open(self.path(p), "rb") as f:
                return f.read()
        except OSError:
            return b""

    def number(self, p):
        try:
            return int(self.read(p))
        except ValueError:
            return None

    def exists(self, p):
        return os.path.exists(self.path(p))

    def glob(self, p):
        return sorted(x[len(self.root):] for x in glob.glob(self.path(p)))

    def keep(self, name, text):
        """What a tool said, for the .zip beside the certificate."""
        with self.lock:
            self.raw[name] = text

    def run(self, cmd, limit=30, name=None, each=None, user=False):
        """Runs a tool: (exit code, what it said). `each` gets every line as it comes and may say True: enough, end it. Past `limit` seconds without
        a new line it is killed: NoAnswer. A missing tool is exit code 127."""
        if self.fake is not None:
            rc, out = self.fake(cmd)
            for line in out.splitlines() if each else ():
                if each(line):
                    break
            self.keep(name or cmd[0], out)
            return rc, out
        if user:
            cmd = ["setpriv", "--reuid=qtars", "--regid=qtars", "--init-groups", "env", "HOME=/home/qtars", "XDG_RUNTIME_DIR=/run/qtars-user",
                   "WAYLAND_DISPLAY=" + (self.read("/run/qtars-user/display") or "wayland-0")] + cmd
        try:
            p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
                                 env={**os.environ, "LC_ALL": "C.UTF-8"})
        except OSError as e:
            return 127, str(e)
        out, last, enough = [], [time.monotonic()], threading.Event()

        def reader():
            part = b""
            while True:
                b = os.read(p.stdout.fileno(), 65536)
                if not b:
                    break
                last[0] = time.monotonic()
                out.append(b)
                if each:
                    part += b.replace(b"\r", b"\n").replace(b"\b", b"")
                    *lines, part = part.split(b"\n")
                    for x in lines:
                        if each(x.decode("utf-8", "replace")):
                            enough.set()
            if each and part:
                each(part.decode("utf-8", "replace"))
        t = threading.Thread(target=reader, daemon=True)
        t.start()
        why = None
        while p.poll() is None or t.is_alive():
            if self.stop.is_set():
                why = Stopped()
            elif time.monotonic() - last[0] > limit:
                why = NoAnswer(cmd[0])
            if why or enough.is_set():
                self._kill(p)
                break
            time.sleep(0.05)
        t.join(2)
        if not t.is_alive():
            p.stdout.close()
        text = b"".join(out).decode("utf-8", "replace")
        self.keep(name or os.path.basename(cmd[0]), text)
        if why:
            raise why
        return p.returncode, text

    @staticmethod
    def _kill(p):
        for s in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(p.pid, s)
                p.wait(3)
                return
            except (OSError, subprocess.TimeoutExpired):
                pass

    def wait(self, seconds):
        if self.stop.wait(0 if self.fake is not None else seconds):
            raise Stopped()
