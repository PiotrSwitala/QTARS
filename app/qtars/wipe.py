"""Test 18, the only one that writes: it erases the drives the tester ticked, and nothing else.
An NVMe drive first erases itself; then every drive is overwritten with zeros and read back in many places."""
import json, mmap, os, random, re
from .box import NoAnswer, Stopped
from .checks import drives, stick

WORDS = ("WIPE", "KASUJ")
NOT_CHOSEN = ("sk", "not chosen", "nie wybrano")
SAMPLES, PIECE = 2000, 1 << 20


def same(a, b):
    return all(a[k] == b[k] for k in ("dev", "name", "serial", "bytes"))


def wipeable(b):
    """The drives inside. None at all when it isn't certain which drive QTARS itself runs from."""
    me = stick(b)
    names = b.run(["lsblk", "-dno", "NAME"], name="lsblk-names")[1].split()
    return drives(b) if me and me in names else []


def in_use(b, dev):
    """Mounted, swapped to, or part of something bigger (RAID, LVM, an opened encrypted drive)."""
    part = re.compile(re.escape(dev) + r"(p?\d+)?$")
    used = [x.split()[0] for p in ("/proc/mounts", "/proc/swaps") for x in b.read(p).splitlines() if x.split()]
    n = dev.rsplit("/", 1)[-1]
    return any(part.match(x) for x in used) or bool(b.glob(f"/sys/class/block/{n}/holders/*") + b.glob(f"/sys/class/block/{n}/{n}*/holders/*"))


def own_erase(b, d):
    """The drive's own secure erase (NVMe Format, user data erase). It also reaches the spare area that writing can't."""
    n = d["dev"].rsplit("/", 1)[-1]
    m = re.match(r"(nvme\d+n)\d+$", n)
    if not m or len([p for p in b.glob(f"/sys/class/block/{m[1]}*") if re.search(r"/nvme\d+n\d+$", p)]) > 1:
        return False            # with several parts on one drive, this could erase one that wasn't ticked
    try:
        can = int(json.loads(b.run(["nvme", "id-ctrl", d["dev"], "-o", "json"], name="wipe-id-" + n)[1]).get("oacs", 0)) & 2
    except (ValueError, TypeError, AttributeError):
        return False
    return bool(can) and b.run(["nvme", "format", d["dev"], "--ses=1", "--force", "--timeout=3600000"], limit=3700, name="wipe-erase-" + n)[0] == 0


def overwrite(b, d, tell):
    def line(x):
        m = re.match(r"(\d+) bytes", x)
        if m:
            tell(f"{d['name']}: {min(100, int(m[1]) * 100 // d['bytes'])}%")
    # nocreat: if the drive is gone, no file is made in its place
    return b.run(["dd", "if=/dev/zero", "of=" + d["dev"], "bs=4M", f"count={d['bytes']}", "iflag=count_bytes", "oflag=direct", "conv=nocreat,fsync", "status=progress"],
                 limit=300, name="wipe-write-" + d["dev"].rsplit("/", 1)[-1], each=line)[0] == 0


def is_empty(b, d):
    """Only zeros at the start, at the end, and in 2000 places between, read from the drive and not from memory."""
    last = -(-max(0, d["bytes"] - PIECE) // 4096) * 4096           # rounded up, so the piece read there reaches the very end
    places = sorted({0, last} | {random.randrange(0, last + 1) // 4096 * 4096 for _ in range(SAMPLES)})
    try:
        try:
            f = os.open(b.path(d["dev"]), os.O_RDONLY | os.O_DIRECT)
        except OSError:
            f = os.open(b.path(d["dev"]), os.O_RDONLY)
        try:
            with mmap.mmap(-1, PIECE) as buf:       # O_DIRECT wants memory that starts on a page
                for at in places:
                    if b.stop.is_set():
                        raise Stopped()
                    n = os.preadv(f, [buf], at)
                    if n < min(PIECE, d["bytes"] - at) or buf[:n].count(0) != n:
                        return False
        finally:
            os.close(f)
    except OSError:
        return False
    return True


def one(b, d, tell):
    """(result, English, Polish) for one drive."""
    who = d["name"] + (f" (S/N {d['serial']})" if d["serial"] else "")
    say = lambda r, en, pl: (r, f"{who}: {en}", f"{who}: {pl}")
    if not any(same(d, x) for x in wipeable(b)):
        return say("wa", "not wiped, it isn't the same drive any more", "nie skasowano, to już nie ten sam dysk")
    if in_use(b, d["dev"]):
        return say("wa", "not wiped, it is in use", "nie skasowano, dysk jest w użyciu")
    tell(d["name"])
    try:
        own = own_erase(b, d)
        if not overwrite(b, d, tell):
            return say("no", "couldn't be wiped completely", "nie udało się skasować całego dysku")
        if not is_empty(b, d):
            return say("no", "data is still there after wiping", "po kasowaniu nadal są na nim dane")
    except NoAnswer:
        return say("no", "stopped answering while being wiped", "przestał odpowiadać podczas kasowania")
    if own:
        return say("ok", "erased by the drive itself, overwritten, checked", "skasowany własną funkcją dysku, nadpisany, sprawdzony")
    if d["kind"] == "HDD":
        return say("ok", "overwritten, checked", "nadpisany, sprawdzony")
    return say("ok", "overwritten, checked; the spare area of the memory can't be reached this way", "nadpisany, sprawdzony; zapasowy obszar pamięci jest w ten sposób niedostępny")


def wipe(b, chosen, tell):
    if not chosen:
        return NOT_CHOSEN
    out = []
    for i, d in enumerate(chosen):
        try:
            out.append(one(b, d, tell))
        except Stopped:
            out.append(("wa", f"{d['name']}: wiping was stopped, it is NOT safely wiped", f"{d['name']}: kasowanie przerwano, dysk NIE jest bezpiecznie skasowany"))
            out += [("wa", f"{x['name']}: not wiped", f"{x['name']}: nie skasowano") for x in chosen[i + 1:]]
            break
    r = [x[0] for x in out]
    return "no" if "no" in r else "wa" if "wa" in r else "ok", "; ".join(x[1] for x in out), "; ".join(x[2] for x in out)
