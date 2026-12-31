"""Made-up machines for the tests: a folder that looks like /sys and /proc, and answers like the real tools give."""
import json, math, os, struct

CPUINFO = "\n\n".join(f"processor\t: {i}\nmodel name\t: Intel(R) Core(TM) i5-8350U CPU @ 1.70GHz\nphysical id\t: 0\nsiblings\t: 8\ncore id\t\t: {i % 4}\ncpu MHz\t\t: 3400.0" for i in range(8))


def edid(who="AUO", w=1920, h=1080, clock=13850, hb=160, vb=31, name="B140HAN03"):
    b = bytearray(128)
    b[0:8] = b"\0\xff\xff\xff\xff\xff\xff\0"
    b[8:10] = struct.pack(">H", (ord(who[0]) - 64) << 10 | (ord(who[1]) - 64) << 5 | ord(who[2]) - 64)
    b[54:56] = struct.pack("<H", clock)
    b[56], b[57], b[58] = w & 255, hb & 255, (w >> 8) << 4 | hb >> 8
    b[59], b[60], b[61] = h & 255, vb & 255, (h >> 8) << 4 | vb >> 8
    b[72:90] = b"\0\0\0\xfe\0" + (name.encode() + b"\n").ljust(13)
    return bytes(b)


def memtest(serial="SAMPLE123", date="2026-12-29 10:00:00", mb=15800, passes=4, errors=0, result=None):
    return (f"Memtest86+ v9.20 Test Report\n============================\n\nDate: {date}\n\nSystem Information\n------------------\nCPU: Intel Core i5\nMotherboard: LENOVO 20L5\nBIOS: N24ET70W\n"
            f"System Serial: {serial}\nBaseboard Serial: L1HF00000\nMemory: {mb} MB (DDR4)\n\nPer-Test Results:\nTest 0 Errors: 0\n\nPasses completed: {passes}\nErrors: {errors}\nECC Errors: 0\n"
            f"Final Result: {result or ('FAIL' if errors else 'PASS')}\n")


class Machine:
    def __init__(self, root, laptop=True, battery=(51000, 57000), cycles=212, serial="SAMPLE123", temp=78, slow=4000, smart=None, hang=None, tools=None, password=None):
        self.root, self.temp, self.slow, self.hang, self.tools, self.t, self.calls = str(root), temp, slow, hang, tools or {}, 0, []
        w = self.put
        d = "/sys/class/dmi/id/"
        for k, v in dict(sys_vendor="LENOVO" if laptop else "Dell Inc.", product_name="20L5CTO1WW" if laptop else "OptiPlex 7060", product_version="ThinkPad T480" if laptop else "", product_serial=serial,
                         product_uuid="00000000-aaaa-bbbb-cccc-000000000001", board_serial="L1HF00000", chassis_type="10" if laptop else "3", bios_version="N24ET70W", bios_date="05/12/2023").items():
            w(d + k, v)
        w("/proc/cpuinfo", CPUINFO)
        w("/proc/meminfo", "MemTotal:       16200000 kB\nMemFree:        12000000 kB\nMemAvailable:   14000000 kB")
        w("/proc/mounts", "/dev/sda1 /run/live/medium vfat ro,noatime 0 0\n")
        w("/sys/class/block/sda1/partition", "1")
        for i in range(8):
            w(f"/sys/devices/system/cpu/cpu{i}/cpufreq/scaling_cur_freq", "3400000")
            w(f"/sys/devices/system/cpu/cpu{i}/cpufreq/cpuinfo_max_freq", "3600000")
        w("/sys/class/hwmon/hwmon1/name", "coretemp")
        w("/sys/class/hwmon/hwmon1/temp1_input", str(temp * 1000))
        w("/sys/class/hwmon/hwmon2/name", "thinkpad")
        w("/sys/class/hwmon/hwmon2/fan1_input", "4120")
        if laptop and battery:
            b = "/sys/class/power_supply/BAT0/"
            for k, v in dict(type="Battery", present="1", status="Charging", energy_full=battery[0] * 1000, energy_full_design=battery[1] * 1000, cycle_count=cycles, voltage_now=12100000, temp=310,
                             power_now=43000000, uevent="POWER_SUPPLY_NAME=BAT0").items():
                w(b + k, str(v))
        w("/sys/class/power_supply/AC/type", "Mains")
        w("/sys/class/power_supply/AC/online", "1")
        if laptop:
            w("/sys/class/drm/card0-eDP-1/status", "connected")
            w("/sys/class/drm/card0-eDP-1/modes", "1920x1080")
            w("/sys/class/drm/card0-eDP-1/edid", edid())
        w("/sys/class/drm/card0-HDMI-A-1/status", "disconnected")
        w("/sys/firmware/efi/efivars/SecureBoot-8be4df61", b"\6\0\0\0\0")
        w("/sys/class/tpm/tpm0/tpm_version_major", "2")
        w("/sys/firmware/acpi/tables/MSDM", b"MSDM secret-key")
        w("/sys/class/net/enp0s1/device/x", "")
        w("/sys/class/net/enp0s1/type", "1")
        w("/sys/class/net/enp0s1/carrier", "1")
        w("/sys/class/net/enp0s1/speed", "1000")
        if laptop:
            w("/sys/class/net/wlp1s0/device/x", "")
            w("/sys/class/net/wlp1s0/type", "1")
            w("/sys/class/net/wlp1s0/wireless/x", "")
            w("/sys/class/bluetooth/hci0/x", "")
        if password is not None:
            w("/sys/class/firmware-attributes/thinklmi/authentication/Admin/is_enabled", str(password))
        self.smart = smart or {"smart_status": {"passed": True}, "nvme_smart_health_information_log": {"percentage_used": 9, "data_units_written": 24200000, "media_errors": 0}}

    def put(self, p, v):
        f = self.root + p
        os.makedirs(os.path.dirname(f), exist_ok=True)
        with open(f, "wb") as x:
            x.write(v if isinstance(v, bytes) else v.encode())

    def __call__(self, cmd):
        """What the tool `cmd` would say: (exit code, text)."""
        c = " ".join(cmd)
        self.calls.append(c)
        for k, v in self.tools.items():
            if k in c:
                if isinstance(v, Exception):
                    raise v
                return v
        if cmd[0] == "dmidecode" and "17" in cmd:
            m = "Handle 0x{0}\nMemory Device\n\tSize: 8 GB\n\tLocator: DIMM {0}\n\tType: DDR4\n\tSpeed: 2400 MT/s\n\tConfigured Memory Speed: 2400 MT/s\n\tPart Number: M471A1K43CB1\n"
            return 0, m.format(1) + "\n" + m.format(2) + "\nMemory Device\n\tSize: No Module Installed\n"
        if cmd[0] == "dmidecode":
            return 0, "Hardware Security\n\tAdministrator Password Status: Disabled\n" if "24" in cmd else "BIOS Information\n"
        if cmd[0] == "lsblk" and "PKNAME" in cmd:
            return 0, "sda\n"
        if cmd == ["lsblk", "-dno", "NAME"]:
            return 0, "sda\nnvme0n1\n"
        if cmd[:2] == ["nvme", "id-ctrl"]:
            return 0, '{"oacs": 23, "fna": 4}'
        if cmd[0] == "dd":          # a drive full of zeros that takes no room
            a = dict(x.split("=", 1) for x in cmd[1:])
            self.put(a["of"], b"")
            os.truncate(self.root + a["of"], int(a["count"]))
            return 0, f"{int(a['count']) // 2} bytes (128 GB, 119 GiB) copied, 60 s, 2.1 GB/s\n"
        if cmd[0] == "lsblk":
            return 0, json.dumps({"blockdevices": [{"name": "sda", "model": "Stick", "size": 16000000000, "rota": True, "tran": "usb", "serial": "1", "type": "disk", "rm": True},
                                                   {"name": "nvme0n1", "model": "Samsung MZVLB256", "size": 256060514304, "rota": False, "tran": "nvme", "serial": "S4EM0000", "type": "disk", "rm": False}]})
        if cmd[0] == "smartctl":
            return 0, json.dumps(self.smart)
        if cmd[0] == "fio":
            return 0, 'fio: note\n' + json.dumps({"jobs": [{"read": {"bw_bytes": 2100000000}}]})
        if cmd[0] == "memtester":
            return 0, "Loop 1/1:\n  Stuck Address       : ok\nDone.\n"
        if cmd[0] == "badblocks":
            return 0, " 50.00% done, 0:10 elapsed\nPass completed, 0 bad blocks found. (0/0/0 errors)\n"
        if "glmark2-es2-wayland" in cmd:
            return 0, "    GL_RENDERER:    Mesa Intel(R) UHD Graphics 620 (KBL GT2)\n[texture] duration=30.0: FPS: 900\n  glmark2 Score: 812 \n"
        if cmd[0] == "stress-ng":
            return 0, "stress-ng: metrc: [1] cpu 1000 10.0 79.0 0.1 100.0 12.6\n"
        if cmd[0] == "iw":
            return 0, "BSS 00:11:22:33:44:55(on wlp1s0)\n\tSSID: Neighbour\nBSS 00:11:22:33:44:56(on wlp1s0)\n"
        if "pw-record" in cmd:
            self.put("/run/qtars-user/mic.wav", b"RIFF" + bytes(40) + b"".join(struct.pack("<h", int(6000 * math.sin(i / 10))) for i in range(48000)))
        return 0, ""
