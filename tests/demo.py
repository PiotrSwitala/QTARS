"""The screens with a made-up laptop, in any browser: python3 tests/demo.py [port] [old|desktop|nomem]"""
import datetime, os, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "app"), HERE]
from machine import Machine, memtest
from qtars import inputs
from qtars.box import Box
from qtars.server import make
from qtars.session import Session
from qtars.store import Store

kind = sys.argv[2] if len(sys.argv) > 2 else ""
root, stick = tempfile.mkdtemp(), tempfile.mkdtemp()
m = Machine(root, laptop=kind != "desktop", **(dict(battery=(27000, 57000), temp=92, password=1) if kind == "old" else {}))
if kind != "nomem":
    with open(os.path.join(stick, "MT86P_01.TXT"), "w") as f:
        f.write(memtest(date=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")))


def fake(cmd):
    time.sleep({"stress-ng": 6, "badblocks": 8, "memtester": 3, "env": 4, "pw-play": 1, "pw-record": 3, "dd": 8}.get(cmd[0], 0.1))
    return m(cmd)


def start(self):
    self.keys, self.jack, self.first, self.ports, self.on = [], False, self.usb(), set(), True

    def press():
        for c in list(range(1, 90)) + [96, 97, 98, 100, 103, 105, 106, 108, 111, 113, 114, 115, 125, 224, 225]:
            time.sleep(0.02)
            if not self.on:
                return
            self.keys.append(c)
        self.jack = True
    threading.Thread(target=press, daemon=True).start()


inputs.Inputs.start = start
s = Session(Box(root, fake), Store(stick, mounted=False), "1.0.0")
s.lim["cpu_minutes"] = 0.1
print("http://127.0.0.1:" + (sys.argv[1] if len(sys.argv) > 1 else "8044"), stick, flush=True)
make(s, int(sys.argv[1]) if len(sys.argv) > 1 else 8044).serve_forever()
