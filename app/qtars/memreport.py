"""The report memtest86+ saves with F1, F6 (MT86P_NN.TXT): read it, and tell whether it belongs to this machine and is fresh."""
import datetime, os, re

NAME = re.compile(r"^MT86P_(\w+)\.TXT$", re.I)


def parse(text):
    g = lambda p: (re.search(p, text, re.M) or [None, ""])[1].strip()
    if "Memtest86+" not in text[:80]:
        return None
    d = g(r"^Date: (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)")
    return {"version": g(r"^Memtest86\+ (v\S+)"), "date": d, "serial": g(r"^System Serial: (.*)$"), "board_serial": g(r"^Baseboard Serial: (.*)$"),
            "mb": int(g(r"^Memory: (\d+) MB") or 0), "passes": int(g(r"^Passes completed: (\d+)") or 0), "errors": int(g(r"^Errors: (\d+)") or 0),
            "result": g(r"^Final Result: (\w+(?: \w+)?)")}


def check(r, machine, now, hours=24, passes=1):
    """'' when it fits this machine; else the reason: unfinished, old, serial, memory. 'ask' = only the tester can tell."""
    from .checks import real
    if not r or r["result"].startswith("In") or r["passes"] < passes and not r["errors"]:
        return "unfinished"
    if r["date"]:
        age = (now - datetime.datetime.strptime(r["date"], "%Y-%m-%d %H:%M:%S")).total_seconds() / 3600
        if not -1 <= age <= hours:
            return "old"
    if r["mb"] and machine["ram_mb"] and abs(r["mb"] - machine["ram_mb"]) > max(1024, machine["ram_mb"] * 0.12):
        return "memory"
    mine = {real(machine.get("serial", "")), real(machine.get("board_serial", ""))} - {""}
    its = {real(r["serial"]), real(r["board_serial"])} - {""}
    if mine and its and not mine & its:
        return "serial"
    return "" if mine & its and r["date"] else "ask"


def find(folder, machine, now, hours=24, passes=1):
    """The newest report that fits; else the newest one with the reason it doesn't. None when there is none."""
    best = None
    try:
        names = [n for n in os.listdir(folder) if NAME.match(n)]
    except OSError:
        return None
    for n in sorted(names, key=lambda x: (os.path.getmtime(os.path.join(folder, x)), x), reverse=True):
        with open(os.path.join(folder, n), encoding="utf-8", errors="replace") as f:
            text = f.read(65536)
        r = parse(text)
        if not r:
            continue
        r.update(file=n, text=text, why=check(r, machine, now, hours, passes))
        if r["why"] == "":
            return r
        if best is None or (r["why"] == "ask" and best["why"] != "ask"):
            best = r
    return best
