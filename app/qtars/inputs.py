"""Keys, the headphone jack and USB ports, straight from the kernel, so no key is lost to the window."""
import glob, os, re, select, struct, threading

EVENT = struct.Struct("llHHi")
SW_HEADPHONE, EV_KEY, EV_SW = 2, 1, 5


class Inputs:
    def __init__(self, box):
        self.b, self.keys, self.jack, self.ports, self.on = box, [], False, set(), False
        self.first = set()

    def start(self):
        self.keys, self.jack, self.first, self.ports = [], False, self.usb(), set()
        if not self.on and self.b.fake is None:
            self.on = True
            threading.Thread(target=self._read, daemon=True).start()

    def finish(self):
        self.on = False

    def usb(self):
        """Every USB port that has something in it now, by its place (1-2, 2-1)."""
        return {p.rsplit("/", 1)[-1] for p in self.b.glob("/sys/bus/usb/devices/*") if re.match(r"\d+-[\d.]+$", p.rsplit("/", 1)[-1])}

    def look(self):
        """Ports something was plugged into since the test began. The two speeds of one socket have two names, so ports
        are counted by the socket the firmware ties them to, when it does."""
        for p in self.usb() - self.first:
            bus, port = p.split("-", 1)
            if "." in port:
                continue        # behind a hub
            peer = os.path.realpath(self.b.path(f"/sys/bus/usb/devices/usb{bus}/{bus}-0:1.0/usb{bus}-port{port}/connector")) if self.b.exists(f"/sys/bus/usb/devices/usb{bus}/{bus}-0:1.0/usb{bus}-port{port}/connector") else p
            self.ports.add(peer.rsplit("/", 1)[-1] if peer != p else p)
        return len(self.ports)

    def _read(self):
        files = {}
        try:
            while self.on:
                for p in glob.glob("/dev/input/event*"):
                    if p not in files:
                        try:
                            files[p] = os.open(p, os.O_RDONLY | os.O_NONBLOCK)
                        except OSError:
                            files[p] = -1
                ready = select.select([f for f in files.values() if f >= 0], [], [], 0.5)[0]
                for f in ready:
                    try:
                        data = os.read(f, EVENT.size * 64)
                    except OSError:
                        files = {k: (-1 if v == f else v) for k, v in files.items()}
                        os.close(f)
                        continue
                    for i in range(0, len(data) - EVENT.size + 1, EVENT.size):
                        _, _, kind, code, value = EVENT.unpack_from(data, i)
                        if kind == EV_KEY and value == 1 and not 0x100 <= code < 0x160:
                            self.keys.append(code)
                        elif kind == EV_SW and code == SW_HEADPHONE and value:
                            self.jack = True
        finally:
            for f in files.values():
                if f >= 0:
                    os.close(f)
