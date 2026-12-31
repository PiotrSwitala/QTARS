"""The 44 tests. Each one gives (result, value in English, value in Polish).
Results: ok PASS · wa attention · no FAIL · na not on this machine · cf confirmed by the tester · sk not done"""
import json, re, struct, time

LIMITS = {"battery_remark": 80, "battery_strong": 70, "battery_fail": 50, "wear_fail": 90, "temp_remark": 80, "temp_fail": 90, "slowdown_remark": 30,
          "cpu_minutes": 10, "memtest_passes": 1, "memtest_hours": 24}

GROUPS = [("Identity and specs", "Identyfikacja i specyfikacja", 1, 6), ("Power and battery", "Zasilanie i bateria", 7, 11), ("Memory", "Pamięć", 12, 13),
          ("Drive", "Dysk", 14, 18), ("Processor, graphics, heat", "CPU, GPU, temperatury", 19, 23), ("Screen", "Matryca", 24, 27), ("Input", "Wejście", 28, 30),
          ("Sound and video", "Audio i wideo", 31, 34), ("Ports and network", "Porty i komunikacja", 35, 39),
          ("Security and firmware", "Bezpieczeństwo i firmware", 40, 43), ("Overall", "Ocena ogólna", 44, 44)]

# number: English, Polish, kind (auto, hand, confirm), in the quick test
T = {1: ("Model, serial number, UUID", "Model, numer seryjny, UUID", "auto", 1), 2: ("Processor", "Procesor", "auto", 1),
     3: ("Memory modules", "Kości pamięci RAM", "auto", 1), 4: ("Drive", "Dysk", "auto", 1), 5: ("Screen panel", "Matryca", "auto", 1),
     6: ("BIOS and Secure Boot", "BIOS i Secure Boot", "auto", 1), 7: ("Battery wear", "Zużycie baterii", "auto", 1),
     8: ("Battery cycles", "Cykle baterii", "auto", 1), 9: ("Voltage and temperature", "Napięcie i temperatura", "auto", 1),
     10: ("Charger", "Ładowarka", "confirm", 1), 11: ("Speed on battery", "Praca na baterii", "hand", 0),
     12: ("Quick memory test", "Szybki test pamięci", "auto", 1), 13: ("Deep memory test", "Pełny test pamięci", "auto", 1),
     14: ("Drive health (SMART)", "Stan dysku (SMART)", "auto", 1), 15: ("SSD wear and data written", "Zużycie SSD i zapis", "auto", 1),
     16: ("Reading speed", "Prędkość odczytu", "auto", 0), 17: ("Surface scan", "Skan powierzchni", "auto", 0),
     18: ("Wipe and check", "Kasowanie i weryfikacja", "auto", 0), 19: ("Processor under load", "Obciążenie procesora", "auto", 0),
     20: ("Highest temperature", "Temperatura maksymalna", "auto", 0), 21: ("Slowdown under load", "Spadek taktowania", "auto", 0),
     22: ("Graphics under load", "Obciążenie grafiki", "auto", 0), 23: ("Fans", "Wentylatory", "auto", 0),
     24: ("Dead pixels", "Martwe piksele", "hand", 1), 25: ("Backlight", "Podświetlenie", "hand", 1), 26: ("Colours", "Kolory", "hand", 1),
     27: ("Resolution and refresh", "Rozdzielczość i odświeżanie", "auto", 1), 28: ("Keyboard", "Klawiatura", "hand", 1),
     29: ("Touchpad", "Touchpad", "hand", 0), 30: ("Function keys", "Klawisze funkcyjne", "hand", 0), 31: ("Speakers", "Głośniki", "hand", 0),
     32: ("Microphone", "Mikrofon", "hand", 0), 33: ("Camera", "Kamera", "hand", 0), 34: ("Headphone jack", "Gniazdo słuchawkowe", "hand", 0),
     35: ("USB ports", "Porty USB", "hand", 1), 36: ("Wi-Fi", "Wi-Fi", "auto", 0), 37: ("Bluetooth", "Bluetooth", "auto", 0),
     38: ("Network cable", "Ethernet RJ45", "auto", 1), 39: ("Video output", "Wyjście wideo", "hand", 1),
     40: ("BIOS password", "Hasło BIOS", "confirm", 1), 41: ("Anti-theft lock", "Zamek antykradzieżowy", "confirm", 1), 42: ("TPM", "TPM", "auto", 1),
     43: ("Windows key in the BIOS", "Klucz Windows w BIOS-ie", "auto", 1), 44: ("Looks", "Ocena kosmetyczna", "hand", 1)}

# the order they run in: what takes a second first, the long and heavy ones last, and wiping after everything else has read the drive
ORDER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 27, 42, 43, 38, 37, 36, 13, 14, 15, 16, 22, 12, 19, 20, 21, 23, 17, 18]
NOTHING = re.compile(r"^(|0+|x+|none|n/?a|default string|to be filled.*|system serial number|not specified|unknown|invalid|123456789?0?|\W+)$", re.I)


def num(x, digits=0, lang="en"):
    s = f"{x:,.{digits}f}"
    return s if lang == "en" else s.replace(",", " ").replace(".", ",")


def both(fmt, x, digits=0):
    return fmt.format(num(x, digits)), fmt.format(num(x, digits, "pl"))


def real(s):
    return "" if NOTHING.match(s.strip()) else s.strip()


# ---------- what the machine is ----------
def identity(b):
    d = lambda k: real(b.read("/sys/class/dmi/id/" + k))
    vendor, name, ver = d("sys_vendor"), d("product_name"), d("product_version")
    if re.match("lenovo", vendor, re.I) and re.search("[a-z]{3}", ver, re.I):
        name = f"{ver} ({name})"        # Lenovo keeps the name people know in "version"
    if vendor and name.lower().startswith(vendor.lower()):
        vendor = ""
    kind = b.number("/sys/class/dmi/id/chassis_type")
    return {"model": f"{vendor} {name}".strip(), "serial": d("product_serial") or d("board_serial"), "board_serial": d("board_serial"), "uuid": d("product_uuid"),
            "laptop": kind in (8, 9, 10, 11, 14, 30, 31, 32) or bool(batteries(b)), "ram_mb": (meminfo(b).get("MemTotal", 0)) // 1024}


def meminfo(b):
    return {k: int(v) for k, v in re.findall(r"^(\w+):\s+(\d+)", b.read("/proc/meminfo"), re.M)}


def batteries(b):
    return [p for p in b.glob("/sys/class/power_supply/*") if b.read(p + "/type") == "Battery" and b.read(p + "/scope") != "Device" and b.read(p + "/present", "1") != "0"]


def modules(b):
    out = []
    for block in b.run(["dmidecode", "-t", "17"], name="dmidecode-memory")[1].split("\n\n"):
        f = dict(re.findall(r"^\s+([^:\n]+): (.+)$", block, re.M))
        m = re.match(r"(\d+) (MB|GB)", f.get("Size", ""))
        if m:
            out.append({"mb": int(m[1]) * (1024 if m[2] == "GB" else 1), "type": f.get("Type", ""), "speed": real(f.get("Configured Memory Speed") or f.get("Speed", "")),
                        "slot": f.get("Locator", ""), "part": real(f.get("Part Number", ""))})
    return out


def stick(b):
    """The name of the drive QTARS itself runs from (sda), so it is never tested or listed."""
    m = re.search(r"^(\S+) /run/live/medium ", b.read("/proc/mounts"), re.M)
    dev = m[1].rsplit("/", 1)[-1] if m else ""
    up = b.read(f"/sys/class/block/{dev}/partition") and b.run(["lsblk", "-no", "PKNAME", "/dev/" + dev], name="stick")[1].strip()
    return up or dev


def drives(b):
    try:
        all_ = json.loads(b.run(["lsblk", "-J", "-b", "-d", "-o", "NAME,MODEL,SIZE,ROTA,TRAN,SERIAL,TYPE,RM"], name="lsblk")[1])["blockdevices"]
    except (ValueError, KeyError):
        return []
    me, out = stick(b), []
    for d in all_:
        if d["type"] != "disk" or d["name"] == me or d.get("tran") == "usb" or re.match(r"(loop|zram|ram|fd|sr|nbd|mmcblk\d+(boot|rpmb))", d["name"]) or not int(d["size"] or 0):
            continue
        n = d["name"]
        out.append({"dev": "/dev/" + n, "name": (d.get("model") or n).strip(), "bytes": int(d["size"]), "serial": (d.get("serial") or "").strip(),
                    "kind": "NVMe" if n.startswith("nvme") else "eMMC" if n.startswith("mmc") else "HDD" if d.get("rota") in (True, "1", 1) else "SSD"})
    return out


def size(n):
    return f"{n / 1e12:.1f} TB".replace(".0 ", " ") if n >= 1e12 else f"{round(n / 1e9)} GB"


NODRIVER = ("sk", "can't be read without a graphics driver", "nie do odczytania bez sterownika grafiki")      # safe graphics, or a card Linux doesn't know


def connectors(b):
    out = []
    for p in b.glob("/sys/class/drm/card*-*"):
        name = p.rsplit("/", 1)[-1].split("-", 1)[1]
        if name.startswith("Writeback"):
            continue
        out.append({"name": name, "inside": bool(re.match(r"(eDP|LVDS|DSI)", name)), "on": b.read(p + "/status") == "connected",
                    "edid": b.bytes(p + "/edid"), "modes": b.read(p + "/modes").split()})
    return out


def edid(raw):
    if len(raw) < 128 or raw[:8] != b"\0\xff\xff\xff\xff\xff\xff\0":
        return None
    m = struct.unpack(">H", raw[8:10])[0]
    who = "".join(chr(64 + (m >> s & 31)) for s in (10, 5, 0))
    name, d = "", raw[54:72]
    for i in range(54, 126, 18):
        if raw[i:i + 3] == b"\0\0\0" and raw[i + 3] in (0xFC, 0xFE):
            name = raw[i + 5:i + 18].split(b"\n")[0].decode("ascii", "replace").strip() or name
    clock = struct.unpack("<H", d[:2])[0] * 10000
    w, hb, h, vb = d[2] | (d[4] & 0xF0) << 4, d[3] | (d[4] & 15) << 8, d[5] | (d[7] & 0xF0) << 4, d[6] | (d[7] & 15) << 8
    return {"panel": f"{who} {name}".strip(), "w": w, "h": h, "hz": round(clock / ((w + hb) * (h + vb))) if clock and w and h else 0}


def panel(b):
    return next((c for c in connectors(b) if c["inside"]), None)


def temps(b):
    """The processor's temperature now, in °C."""
    best = None
    for h in b.glob("/sys/class/hwmon/hwmon*"):
        if b.read(h + "/name") in ("coretemp", "k10temp", "zenpower", "cpu_thermal"):
            v = [x for x in (b.number(p) for p in b.glob(h + "/temp*_input")) if x and 0 < x < 130000]
            best = max(v + ([best] if best else [])) if v else best
    if best is None:
        for z in b.glob("/sys/class/thermal/thermal_zone*"):
            if b.read(z + "/type") in ("x86_pkg_temp", "acpitz"):
                v = b.number(z + "/temp")
                best = v if v and 0 < v < 130000 and (best is None or v > best) else best
    return best / 1000 if best else None


def fans(b):
    return [v for v in (b.number(p) for p in b.glob("/sys/class/hwmon/hwmon*/fan*_input")) if v is not None]


def mhz(b):
    v = [x for x in (b.number(p) for p in b.glob("/sys/devices/system/cpu/cpu[0-9]*/cpufreq/scaling_cur_freq")) if x]
    if v:
        return sum(v) / len(v) / 1000
    v = [float(x) for x in re.findall(r"^cpu MHz\s*: ([\d.]+)", b.read("/proc/cpuinfo"), re.M)]
    return sum(v) / len(v) if v else None


def plugged(b):
    v = [b.number(p + "/online") for p in b.glob("/sys/class/power_supply/*") if b.read(p + "/type") in ("Mains", "USB")]
    return any(v) if v else None


def charging(b):
    """What the machine itself says about the charger."""
    if not batteries(b):
        return ("no battery in this machine", "ten komputer nie ma baterii")
    p, on = batteries(b)[0], plugged(b)
    w = b.number(p + "/power_now")
    if not w and b.number(p + "/current_now"):
        w = b.number(p + "/current_now") * (b.number(p + "/voltage_now") or 0) // 10 ** 6
    s = b.read(p + "/status")
    if s == "Charging" and w:
        return both("charging at {} W", w / 1e6)[0], both("ładowanie {} W", w / 1e6)[1]
    if s == "Charging":
        return "charging", "ładuje"
    if on:
        return ("plugged in, battery full", "podłączona, bateria pełna") if s == "Full" else ("plugged in, not charging", "podłączona, nie ładuje")
    return "not plugged in", "nie podłączona"


def bios_password(b):
    """yes, no, or None when the machine doesn't say."""
    v = [b.read(p) for p in b.glob("/sys/class/firmware-attributes/*/authentication/Admin/is_enabled") + b.glob("/sys/class/firmware-attributes/*/authentication/Setup Password/is_enabled")]
    if v:
        return "1" in v
    m = re.search(r"Administrator Password Status: (\w+)", b.run(["dmidecode", "-t", "24"], name="dmidecode-security")[1])
    return {"Enabled": True, "Disabled": False}.get(m[1]) if m else None


def theft_lock(b):
    for p in b.glob("/sys/class/firmware-attributes/*/attributes/*"):
        if re.search(r"absolute|computrace", p, re.I) and b.read(p + "/current_value"):
            return b.read(p + "/current_value")
    return None


def machine_says(b):
    """Beside each of the three ticks: what Linux could read."""
    pw, lock = bios_password(b), theft_lock(b)
    return {40: ("password set", "hasło ustawione") if pw else ("no password set", "brak hasła") if pw is False else None,
            41: (lock, lock) if lock else None, 10: charging(b)}


# ---------- the tests that run by themselves ----------
class Checks:
    def __init__(self, box, limits=None, tell=None, memtest=None, wipe=()):
        self.b, self.lim, self.tell, self.memtest = box, {**LIMITS, **(limits or {})}, tell or (lambda *a: None), memtest
        self.load, self.wipe = {}, list(wipe)

    def run(self, n):
        return getattr(self, f"t{n}")()

    def t1(self):
        i = identity(self.b)
        self.b.keep("dmidecode", self.b.run(["dmidecode", "-t", "0,1,2,3"])[1])
        if not i["model"]:
            return "wa", "the machine doesn't give its name", "komputer nie podaje modelu"
        return ("ok" if i["serial"] else "wa"), i["model"] + ("" if i["serial"] else ", no serial number"), i["model"] + ("" if i["serial"] else ", brak numeru seryjnego")

    def t2(self):
        c = self.b.read("/proc/cpuinfo")
        self.b.keep("cpuinfo", c)
        name = re.search(r"^model name\s*: (.+)$", c, re.M)
        cores = len(set(re.findall(r"^physical id\s*: (\d+)[\s\S]*?^core id\s*: (\d+)", c, re.M))) or 1
        threads = len(re.findall(r"^processor\s*:", c, re.M))
        top = self.b.number("/sys/devices/system/cpu/cpu0/cpufreq/cpuinfo_max_freq")
        n = re.sub(r"\((R|TM)\)|CPU|Processor|@.*|\d+-Core|with Radeon.*|w/ Radeon.*", "", name[1] if name else "?", flags=re.I)
        n = " ".join(n.split())
        g = both(", {} GHz", top / 1e6, 1) if top else ("", "")
        return "ok", f"{n}, {cores} cores, {threads} threads{g[0]}", f"{n}, rdzenie: {cores}, wątki: {threads}{g[1]}"

    def t3(self):
        m = modules(self.b)
        if not m:
            g = round(meminfo(self.b).get("MemTotal", 0) / 1024 ** 2)
            return "ok", f"about {g} GB", f"około {g} GB"
        same = len({(x["mb"], x["type"], x["speed"]) for x in m}) == 1
        t = (f"{len(m)} × {m[0]['mb'] // 1024} GB {m[0]['type']}" if same else " + ".join(f"{x['mb'] // 1024} GB {x['type']}" for x in m)) + (f", {m[0]['speed']}" if m[0]["speed"] else "")
        return "ok", t, t

    def t4(self):
        d = drives(self.b)
        if not d:
            return "wa", "no drive inside", "brak dysku"
        t = "; ".join(f"{x['name']}, {x['kind']}, {size(x['bytes'])}" for x in d)
        return "ok", t, t

    def t5(self):
        p = panel(self.b)
        if not connectors(self.b):
            return NODRIVER
        if not p:
            return ("wa", "the panel doesn't answer", "matryca się nie zgłasza") if identity(self.b)["laptop"] else ("na", "no built-in screen", "brak wbudowanej matrycy")
        e = edid(p["edid"])
        if e:
            self.b.keep("panel", json.dumps(e))
            return "ok", f"{e['panel']}, {e['w']} × {e['h']}", f"{e['panel']}, {e['w']} × {e['h']}"
        t = (p["modes"] or ["?"])[0].replace("x", " × ")
        return "ok", t, t

    def secure_boot(self):
        v = self.b.glob("/sys/firmware/efi/efivars/SecureBoot-*")
        d = self.b.bytes(v[0]) if v else b""
        return bool(d and d[-1])

    def t6(self):
        d = lambda k: self.b.read("/sys/class/dmi/id/" + k)
        if not self.b.exists("/sys/firmware/efi"):
            return "ok", f"{d('bios_version')} ({d('bios_date')}), old-style start (Legacy)", f"{d('bios_version')} ({d('bios_date')}), tryb Legacy"
        s = self.secure_boot()
        return "ok", f"{d('bios_version')} ({d('bios_date')}), UEFI, Secure Boot {'on' if s else 'off'}", f"{d('bios_version')} ({d('bios_date')}), UEFI, Secure Boot {'włączony' if s else 'wyłączony'}"

    def nobattery(self):
        return ("wa", "no battery found", "nie wykryto baterii") if self.b.number("/sys/class/dmi/id/chassis_type") in (8, 9, 10, 14, 31, 32) else ("na", "no battery in this machine", "ten komputer nie ma baterii")

    def t7(self):
        worst = None
        for p in batteries(self.b):
            self.b.keep("battery-" + p.rsplit("/", 1)[-1], self.b.read(p + "/uevent"))
            for k in ("energy", "charge"):
                full, new = self.b.number(f"{p}/{k}_full"), self.b.number(f"{p}/{k}_full_design")
                if full and new:
                    worst = min(worst if worst is not None else 999, round(100 * full / new))
                    break
        if worst is None:
            return self.nobattery() if not batteries(self.b) else ("wa", "the battery doesn't give its size", "bateria nie podaje pojemności")
        worst = min(worst, 100)
        L = self.lim
        r = "no" if worst < L["battery_fail"] else "wa" if worst < L["battery_remark"] else "ok"
        low = worst < L["battery_strong"] and r == "wa"
        return r, f"{worst}% of new" + (", clearly worn" if low else ""), f"{worst}% nowej" + (", wyraźnie zużyta" if low else "")

    def t8(self):
        p = batteries(self.b)
        if not p:
            return self.nobattery()
        c = self.b.number(p[0] + "/cycle_count")
        return ("ok", str(c), str(c)) if c else ("na", "this battery doesn't count them", "bateria nie podaje cykli")

    def t9(self):
        p = batteries(self.b)
        if not p:
            return self.nobattery()
        v, t = self.b.number(p[0] + "/voltage_now"), self.b.number(p[0] + "/temp")
        a, z = both("{} V", (v or 0) / 1e6, 1)
        if t:
            a, z = f"{a}, {t // 10} °C", f"{z}, {t // 10} °C"
        return ("wa" if t and t > 450 else "ok" if v else "wa"), a, z

    def t12(self):
        mb = min(256, meminfo(self.b).get("MemAvailable", 0) // 1024 // 2)      # a sample, a few minutes; memtest86+ tests all of it
        if mb < 64:
            return "sk", "too little free memory", "za mało wolnej pamięci"
        rc, out = self.b.run(["memtester", f"{mb}M", "1"], limit=900, name="memtester", each=lambda x: self.tell(x.split(":")[0].strip()[:40]) if ":" in x else None)
        if rc == 0:
            return "ok", f"{mb} MB sample, 0 errors", f"próbka {mb} MB, 0 błędów"
        if rc & 6:
            return "no", "errors found", "wykryto błędy"
        return "sk", "couldn't run", "nie udało się uruchomić"

    def t13(self):
        m = self.memtest
        if not m:
            return "sk", "left out: no certificate", "pominięty: bez certyfikatu"
        if m["errors"]:
            return "no", f"{m['passes']} pass{'es' * (m['passes'] != 1)}, {m['errors']} errors", f"przebiegi: {m['passes']}, błędy: {m['errors']}"
        return "ok", f"{m['passes']} pass{'es' * (m['passes'] != 1)}, 0 errors", f"przebiegi: {m['passes']}, błędy: 0"

    def smart(self, d):
        try:
            return json.loads(self.b.run(["smartctl", "-j", "-a", d["dev"]], limit=60, name="smartctl-" + d["dev"][5:])[1])
        except ValueError:
            return {}

    @staticmethod
    def attr(s, i):
        for a in (s.get("ata_smart_attributes") or {}).get("table", []):
            if a["id"] == i:
                return a["raw"]["value"]
        return None

    @staticmethod
    def used(s):
        """How much of the SSD's life is gone, in %."""
        v = (s.get("nvme_smart_health_information_log") or {}).get("percentage_used")
        return v if v is not None else (s.get("endurance_used") or {}).get("current_percent")

    def t14(self):
        ds, bad, note = drives(self.b), [], []
        if not ds:
            return "na", "no drive inside", "brak dysku"
        said = 0
        for d in ds:
            s = self.smart(d)
            ok = (s.get("smart_status") or {}).get("passed")
            said += ok is not None
            if ok is False:
                bad.append(("the drive says it is failing", "dysk zgłasza awarię"))
            for i, en, pl in ((5, "moved sectors", "przeniesione sektory"), (197, "waiting sectors", "oczekujące sektory")):
                v = self.attr(s, i)
                if v and v & 0xFFFFFFFF:
                    bad.append((f"{en}: {v & 0xFFFFFFFF}", f"{pl}: {v & 0xFFFFFFFF}"))
            u = self.used(s)
            if u is not None and u > self.lim["wear_fail"]:
                bad.append((f"{u}% worn", f"zużycie {u}%"))
            m = (s.get("nvme_smart_health_information_log") or {}).get("media_errors")
            if m:
                note.append((f"media errors: {m}", f"błędy nośnika: {m}"))
        if bad or note:
            x = bad or note
            return ("no" if bad else "wa"), "; ".join(a for a, _ in x), "; ".join(z for _, z in x)
        return ("ok", "healthy", "sprawny") if said else ("sk", "this drive doesn't tell its health", "dysk nie podaje stanu")

    def t15(self):
        out = []
        for d in drives(self.b):
            if d["kind"] in ("HDD", "eMMC"):
                continue
            s = self.smart(d)
            u, w = self.used(s), (s.get("nvme_smart_health_information_log") or {}).get("data_units_written")
            tb = w * 512000 / 1e12 if w is not None else (self.attr(s, 241) or 0) * (s.get("logical_block_size") or 512) / 1e12 or None
            en = ", ".join(x for x in (f"{u}% worn" if u is not None else "", f"{num(tb, 1)} TB written" if tb else "") if x)
            pl = ", ".join(x for x in (f"zużycie {u}%" if u is not None else "", f"zapisano {num(tb, 1, 'pl')} TB" if tb else "") if x)
            if en:
                out.append(("no" if (u or 0) > self.lim["wear_fail"] else "ok", en, pl))
        if not out:
            return "na", "no SSD that tells it", "brak SSD, który to podaje"
        return ("no" if any(x[0] == "no" for x in out) else "ok"), "; ".join(x[1] for x in out), "; ".join(x[2] for x in out)

    def t16(self):
        out, bad = [], False
        for d in drives(self.b):
            self.tell(d["name"])
            # only reads: --readonly makes fio refuse to write whatever else it is told
            rc, txt = self.b.run(["fio", "--readonly", "--name=read", "--filename=" + d["dev"], "--rw=read", "--bs=1M", "--direct=1", "--ioengine=libaio", "--iodepth=8",
                                  "--runtime=15", "--time_based", "--output-format=json"], limit=60, name="fio-" + d["dev"][5:])
            try:
                mb = json.loads(txt[txt.index("{"):])["jobs"][0]["read"]["bw_bytes"] / 1e6
            except (ValueError, KeyError, IndexError):
                mb = 0
            bad = bad or rc != 0 or not mb
            out.append(both("{} GB/s", mb / 1000, 1) if mb >= 1000 else both("{} MB/s", mb))
        if not out:
            return "na", "no drive inside", "brak dysku"
        return ("no" if bad else "ok"), "; ".join(x[0] for x in out), "; ".join(x[1] for x in out)

    def t17(self):
        ds, bad = drives(self.b), 0
        if not ds:
            return "na", "no drive inside", "brak dysku"
        for d in ds:
            def line(x):
                m = re.search(r"([\d.]+)% done", x)
                if m:
                    self.tell(f"{d['name']}: {m[1]}%")
            rc, out = self.b.run(["badblocks", "-s", "-v", "-b", "4096", "-c", "1024", d["dev"]], limit=300, name="badblocks-" + d["dev"][5:], each=line)
            m = re.search(r"(\d+) bad blocks found", out)
            if rc or not m:
                return "sk", "couldn't read the whole drive", "nie udało się odczytać całego dysku"
            bad += int(m[1])
        return ("no" if bad else "ok"), f"bad blocks: {bad}", f"uszkodzone bloki: {bad}"

    def t18(self):
        from .wipe import wipe
        return wipe(self.b, self.wipe, self.tell)

    # one run under load gives four answers: 19, 20, 21 and 23
    def t19(self):
        secs, L = int(self.lim["cpu_minutes"] * 60), []
        import threading
        over, before = threading.Event(), self.hw_errors()

        def watch():
            t0 = time.monotonic()
            while not over.is_set():
                c, f = temps(self.b), mhz(self.b)
                L.append((time.monotonic() - t0, c, f, max(fans(self.b) or [-1])))
                left = max(0, secs - int(L[-1][0]))
                self.tell(f"{left // 60}:{left % 60:02d}" + (f" · {c:.0f} °C" if c else ""))
                over.wait(1)
        w = threading.Thread(target=watch, daemon=True)
        w.start()
        try:
            rc, out = self.b.run(["stress-ng", "--cpu", "0", "--cpu-method", "all", "--verify", "--timeout", f"{secs}s", "--metrics-brief"], limit=secs + 120, name="stress-ng")
        finally:
            over.set()
            w.join(3)
        self.load = {"samples": L}
        self.b.keep("load", "seconds;degrees;mhz;fan\n" + "\n".join(";".join("" if v is None else f"{v:.0f}" for v in x) for x in L))
        if rc == 127:
            return "sk", "couldn't run", "nie udało się uruchomić"
        new = self.hw_errors() - before
        if rc or new > 0:
            return "no", "calculation errors" if rc else "hardware errors reported", "błędy obliczeń" if rc else "zgłoszono błędy sprzętowe"
        return "ok", f"{secs // 60} min, no errors", f"{secs // 60} min, bez błędów"

    def hw_errors(self):
        return len(re.findall(r"mce: \[Hardware Error\]|Machine check events logged", self.b.run(["dmesg"], name="dmesg")[1]))

    def samples(self, i):
        return [x[i] for x in self.load.get("samples", []) if x[i] is not None]

    def t20(self):
        v = self.samples(1)
        if not v:
            return "sk", "no temperature reading", "brak odczytu temperatury"
        m = round(max(v))
        return ("no" if m > self.lim["temp_fail"] else "wa" if m >= self.lim["temp_remark"] else "ok"), f"{m} °C", f"{m} °C"

    def t21(self):
        s = [x for x in self.load.get("samples", []) if x[2]]
        if len(s) < 20:
            return "sk", "no speed reading", "brak odczytu taktowania"
        a, z = [x[2] for x in s[3:13]], [x[2] for x in s[-max(10, len(s) // 10):]]
        d = max(0, round(100 * (1 - (sum(z) / len(z)) / (sum(a) / len(a)))))
        return ("wa" if d > self.lim["slowdown_remark"] else "ok"), f"{d}%", f"{d}%"

    def t23(self):
        v = self.samples(3)
        m = max(v) if v else -1
        if m < 0:
            return "na", "this machine doesn't give the fan's speed", "komputer nie podaje obrotów"
        return ("ok", f"{num(m)} rpm", f"{num(m, 0, 'pl')} obr./min") if m else ("wa", "didn't turn under load", "nie obracał się pod obciążeniem")

    def t22(self):
        each = 30 if self.b.fake is None else 1
        scenes = ["build:use-vbo=true", "texture", "shading:shading=phong", "bump:bump-render=high-poly", "effect2d", "pulsar", "desktop", "ideas", "terrain", "refract"]
        # in a window system of its own that has no screen, so the tester keeps this one
        cmd = ["env", "WLR_BACKENDS=headless", "cage", "--", "glmark2-es2-wayland", "--off-screen", "-s", "1280x720"]
        for s in scenes:
            cmd += ["-b", f"{s}:duration={each}.0"]
        k = [0]

        def line(x):
            if x.startswith("["):
                k[0] += 1
                self.tell(f"{k[0]}/{len(scenes)}")
            return "GL_RENDERER" in x and re.search("llvmpipe|softpipe|swrast", x)        # no driver: nothing to test
        rc, out = self.b.run(cmd, limit=120, name="glmark2", each=line, user=True)
        r = re.search(r"GL_RENDERER:\s*(.+)", out)
        if rc == 127 or not r:
            return "sk", "couldn't run", "nie udało się uruchomić"
        if re.search("llvmpipe|softpipe|swrast", r[1]):
            return "sk", "the graphics driver didn't load", "sterownik grafiki się nie załadował"
        if rc or re.search(r"GPU HANG|GPU reset|ring \w+ timeout", self.b.run(["dmesg"], name="dmesg")[1]):
            return "no", "the graphics stopped", "grafika się zawiesiła"
        s = re.search(r"glmark2 Score:\s*(\d+)", out)
        name = re.sub(r"\(.*", "", r[1]).strip()
        return "ok", f"{name}, score {s[1] if s else '?'}", f"{name}, wynik {s[1] if s else '?'}"

    def t27(self):
        p = panel(self.b) or next((c for c in connectors(self.b) if c["on"]), None)
        if not connectors(self.b):
            return NODRIVER
        if not p:
            return "na", "no screen that answers", "brak ekranu"
        e = edid(p["edid"])
        if e and e["hz"]:
            return "ok", f"{e['w']} × {e['h']}, {e['hz']} Hz", f"{e['w']} × {e['h']}, {e['hz']} Hz"
        t = (p["modes"] or ["?"])[0].replace("x", " × ")
        return "ok", t, t

    def cards(self, wifi):
        return [p.rsplit("/", 1)[-1] for p in self.b.glob("/sys/class/net/*") if self.b.exists(p + "/device") and self.b.exists(p + "/wireless") == wifi
                and self.b.read(p + "/type") == "1" and "/usb" not in self.link(p + "/device")]

    def link(self, p):
        import os
        try:
            return os.path.realpath(self.b.path(p))
        except OSError:
            return ""

    def t36(self):
        c = self.cards(True)
        if not c:
            return ("wa", "no Wi-Fi found", "nie wykryto Wi-Fi") if identity(self.b)["laptop"] else ("na", "no Wi-Fi in this machine", "brak Wi-Fi")
        self.b.run(["rfkill", "unblock", "all"], name="rfkill")
        self.b.run(["ip", "link", "set", c[0], "up"], name="ip")
        n = 0
        for _ in range(3):
            self.b.wait(2)
            rc, out = self.b.run(["iw", "dev", c[0], "scan"], limit=40, name="wifi-scan")
            n = len(re.findall(r"^BSS ", out, re.M))
            if n:
                break
        self.b.keep("wifi-scan", f"networks seen: {n}")     # never the neighbours' names
        return ("ok", f"networks seen: {n}", f"widoczne sieci: {n}") if n else ("wa", "found, but sees no network", "wykryto, ale nie widzi żadnej sieci")

    def t37(self):
        c = self.b.glob("/sys/class/bluetooth/hci*")
        if c:
            return "ok", "found", "wykryto"
        return ("wa", "not found", "nie wykryto") if identity(self.b)["laptop"] else ("na", "no Bluetooth in this machine", "brak Bluetooth")

    def t38(self):
        c = self.cards(False)
        if not c:
            return "na", "no port", "brak portu"
        for x in c:
            self.b.run(["ip", "link", "set", x, "up"], name="ip")
        for _ in range(6):
            self.b.wait(1)
            for x in c:
                if self.b.read(f"/sys/class/net/{x}/carrier") == "1":
                    s = self.b.number(f"/sys/class/net/{x}/speed") or 0
                    return "ok", f"{s} Mb/s" if s > 0 else "cable found", f"{s} Mb/s" if s > 0 else "wykryto kabel"
        return "sk", "port found, no cable in it", "port jest, brak kabla"

    def t42(self):
        v = self.b.read("/sys/class/tpm/tpm0/tpm_version_major")
        return ("ok", {"2": "2.0", "1": "1.2"}.get(v, v), {"2": "2.0", "1": "1.2"}.get(v, v)) if v else ("wa", "not found, or off in the BIOS", "nie wykryto lub wyłączony w BIOS-ie")

    def t43(self):
        # only whether it is there: the key itself is never read, shown or saved
        return ("ok", "present", "jest") if self.b.exists("/sys/firmware/acpi/tables/MSDM") else ("na", "none", "brak")


def verdict(results, wanted):
    """(PASS | REMARKS | FAIL, the numbers worth telling)"""
    r = {n: x["r"] for n, x in results.items()}
    if "no" in r.values():
        return "FAIL"
    open_ = [n for n in wanted if r.get(n, "sk") == "sk" and n not in (18, 38)]
    noted = [n for n, x in results.items() if x["r"] == "cf" and (x.get("note") or x.get("bad"))]
    return "REMARKS" if "wa" in r.values() or open_ or noted else "PASS"
