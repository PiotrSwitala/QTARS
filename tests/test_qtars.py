"""python3 -m unittest discover tests      (Linux; the PDF test needs weasyprint)"""
import datetime, json, os, re, shutil, sys, tempfile, threading, time, unittest, urllib.error, urllib.request, zipfile, io
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "app"), HERE]
from machine import Machine, memtest
from qtars import cert, checks, memreport, wipe
from qtars.box import Box, NoAnswer, Stopped
from qtars.server import make
from qtars.session import Session
from qtars.store import Store

NOW = datetime.datetime(2026, 12, 29, 12, 0, 0)


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)

    def machine(self, **kw):
        m = Machine(tempfile.mkdtemp(dir=self.dir), **kw)
        return m, Box(m.root, m)

    def stick(self, **reports):
        d = tempfile.mkdtemp(dir=self.dir)
        for n, t in reports.items():
            with open(os.path.join(d, n + ".TXT"), "w") as f:
                f.write(t)
        return Store(d, mounted=False)

    def session(self, reports=None, now=NOW, store=None, **kw):
        m, b = self.machine(**kw)
        s = Session(b, store or self.stick(**({"MT86P_01": memtest()} if reports is None else reports)), "1.0.0", lambda: now)
        s.lim["cpu_minutes"] = 0
        return s

    def begin(self, s, mode="extended", without=False):
        s.tester = "Tester"
        for c in s.confirm.values():
            c["ok"] = True
        self.assertTrue(s.start(mode, without))
        s.thread.join(20)
        self.assertFalse(s.thread.is_alive())

    def by_hand(self, s):
        for n in s.left():
            self.assertTrue(s.hand(n, "ok", "fine", "dobrze"))


class Rules(Base):
    def one(self, n, limits=None, **kw):
        return checks.Checks(self.machine(**kw)[1], limits).run(n)

    def test_healthy_laptop(self):
        c = checks.Checks(self.machine()[1])
        want = {1: ("ok", "LENOVO ThinkPad T480 (20L5CTO1WW)"), 2: ("ok", "Intel Core i5-8350U, 4 cores, 8 threads, 3.6 GHz"), 3: ("ok", "2 × 8 GB DDR4, 2400 MT/s"), 4: ("ok", "Samsung MZVLB256, NVMe, 256 GB"),
                5: ("ok", "AUO B140HAN03, 1920 × 1080"), 6: ("ok", "N24ET70W (05/12/2023), UEFI, Secure Boot off"), 7: ("ok", "89% of new"), 8: ("ok", "212"), 9: ("ok", "12.1 V, 31 °C"), 14: ("ok", "healthy"),
                15: ("ok", "9% worn, 12.4 TB written"), 16: ("ok", "2.1 GB/s"), 17: ("ok", "bad blocks: 0"), 22: ("ok", "Mesa Intel, score 812"), 27: ("ok", "1920 × 1080, 60 Hz"), 36: ("ok", "networks seen: 2"),
                37: ("ok", "found"), 38: ("ok", "1000 Mb/s"), 42: ("ok", "2.0"), 43: ("ok", "present")}
        for n, w in want.items():
            self.assertEqual(c.run(n)[:2], w, checks.T[n][0])

    def test_battery_limits(self):
        for full, want in ((80, "ok"), (79, "wa"), (69, "wa"), (50, "wa"), (49, "no")):
            self.assertEqual(self.one(7, battery=(full * 100, 10000))[0], want, full)
        self.assertIn("clearly worn", self.one(7, battery=(6900, 10000))[1])
        self.assertEqual(self.one(7, battery=None)[0], "wa")            # a laptop without its battery
        self.assertEqual(self.one(7, laptop=False)[0], "na")

    def test_drive_limits(self):
        attr = lambda i, v: {"smart_status": {"passed": True}, "ata_smart_attributes": {"table": [{"id": i, "raw": {"value": v}}]}}
        self.assertEqual(self.one(14, smart=attr(5, 0))[0], "ok")
        self.assertEqual(self.one(14, smart=attr(5, 1))[0], "no")
        self.assertEqual(self.one(14, smart=attr(197, 3))[0], "no")
        self.assertEqual(self.one(14, smart={"smart_status": {"passed": False}})[0], "no")
        self.assertEqual(self.one(14, smart={"x": 1})[0], "sk")
        w = lambda v: {"smart_status": {"passed": True}, "nvme_smart_health_information_log": {"percentage_used": v}}
        self.assertEqual((self.one(14, smart=w(90))[0], self.one(14, smart=w(91))[0], self.one(15, smart=w(91))[0]), ("ok", "no", "no"))

    def test_heat_and_slowdown(self):
        c = checks.Checks(self.machine()[1])
        for top, want in ((79, "ok"), (80, "wa"), (90, "wa"), (91, "no")):
            c.load = {"samples": [(i, top - 5 + (i == 9) * 5, 3000, 0) for i in range(60)]}
            self.assertEqual(c.t20()[0], want, top)
        self.assertEqual(c.t23()[0], "wa")
        for end, want in ((2100, "ok"), (2050, "wa")):
            c.load = {"samples": [(i, 70, 3000 if i < 30 else end, 4000) for i in range(100)]}
            self.assertEqual(c.t21()[0], want, end)

    def test_tools_that_fail(self):
        self.assertEqual(self.one(12, tools={"memtester": (1, "")})[0], "sk")
        self.assertEqual(self.one(12, tools={"memtester": (4, "FAILURE")})[0], "no")
        self.assertEqual(self.one(17, tools={"badblocks": (0, "Pass completed, 7 bad blocks found.")})[:2], ("no", "bad blocks: 7"))
        self.assertEqual(self.one(19, {"cpu_minutes": 0}, tools={"stress-ng": (2, "")})[0], "no")
        self.assertEqual(self.one(22, tools={"glmark2": (0, "GL_RENDERER: llvmpipe (LLVM 19)")})[0], "sk")
        self.assertEqual(self.one(4, tools={"NAME,MODEL": (0, '{"blockdevices": []}')})[0], "wa")

    def test_never_the_stick_and_never_writes(self):
        m, b = self.machine()
        c = checks.Checks(b, {"cpu_minutes": 0})
        for n in checks.ORDER:
            c.run(n)
        for x in m.calls:
            self.assertNotIn("/dev/sda", x.replace("PKNAME /dev/sda1", ""))
            self.assertIsNone(re.search(r"badblocks.* -(w|n)\b|--rw=(?!read\b)|nvme format|hdparm|dd ", x), x)
        self.assertTrue(all("--readonly" in x for x in m.calls if x.startswith("fio")))

    def test_secrets_stay_out(self):
        m, b = self.machine()
        for n in (36, 43):
            checks.Checks(b).run(n)
        self.assertNotRegex(json.dumps(b.raw), "Neighbour|00:11:22|secret-key")

    def test_bios_password(self):
        self.assertIs(checks.bios_password(self.machine(password=1)[1]), True)
        self.assertIs(checks.bios_password(self.machine(password=0)[1]), False)
        self.assertIs(checks.bios_password(self.machine(tools={"-t 24": (0, "")})[1]), None)


class MemoryReport(Base):
    M = {"serial": "SAMPLE123", "board_serial": "", "ram_mb": 15820}

    def why(self, m=None, **kw):
        return memreport.check(memreport.parse(memtest(**kw)), m or self.M, NOW)

    def test_fits(self):
        self.assertEqual(self.why(), "")
        self.assertEqual(self.why(errors=3, passes=0), "")          # errors count at once

    def test_refused(self):
        self.assertEqual(self.why(serial="OTHER"), "serial")
        self.assertEqual(self.why(mb=7800), "memory")
        self.assertEqual(self.why(date="2026-12-27 10:00:00"), "old")
        self.assertEqual(self.why(passes=0), "unfinished")
        self.assertEqual(self.why(result="In progress (running for 00:10:00)"), "unfinished")
        self.assertIsNone(memreport.parse("something else"))

    def test_no_serial_asks(self):
        self.assertEqual(self.why({**self.M, "serial": ""}, serial="Default string"), "ask")

    def test_newest_that_fits(self):
        s = self.stick(MT86P_01=memtest(serial="OTHER"), MT86P_02=memtest(), MT86P_03=memtest(serial="THIRD"))
        self.assertEqual(memreport.find(s.dir, self.M, NOW)["file"], "MT86P_02.TXT")


class Flow(Base):
    def test_locked_until_all_is_there(self):
        s = self.session(reports={})
        self.assertFalse(s.start("extended"))
        s.tester = "T"
        for c in s.confirm.values():
            c["ok"] = True
        self.assertFalse(s.start("extended"))                       # no memory report
        self.assertFalse(s.start("sideways", True))
        self.assertTrue(s.start("quick", True))
        s.thread.join(20)

    def test_certificate(self):
        s = self.session()
        self.begin(s)
        self.assertFalse(any(r["r"] == "no" for r in s.results.values()), s.results)
        self.by_hand(s)
        self.assertTrue(s.finish())
        self.assertEqual(sorted(s.results), list(range(1, 45)))
        self.assertEqual(s.verdict(), "REMARKS")                    # 21: the made-up load is too short to tell
        s.results[21] = {"r": "ok", "en": "4%", "pl": "4%"}
        self.assertEqual(s.verdict(), "PASS")
        self.assertEqual(s.save()["number"], "QTARS-2026-000001", s.error)
        names = sorted(os.listdir(s.store.path("raporty")))
        self.assertIn("QTARS-2026-000001_SAMPLE123.pdf", names)
        with open(s.store.path("raporty", "QTARS-2026-000001_SAMPLE123.pdf"), "rb") as f:
            self.assertEqual(f.read(4), b"%PDF")
        with zipfile.ZipFile(s.store.path("raporty", "QTARS-2026-000001_SAMPLE123.zip")) as z:
            self.assertIn("raw/memtest86.txt", z.namelist())
            self.assertEqual(json.loads(z.read("qtars.json"))["number"], "QTARS-2026-000001")
        # the used report can't certify the next machine, and the numbers go on
        self.assertFalse(os.path.exists(s.store.path("MT86P_01.TXT")))
        self.assertEqual(len(os.listdir(s.store.path("raporty", "processed"))), 1)
        n = self.session(store=s.store)
        self.assertIsNone(n.memtest)
        self.assertEqual(n.store.next_number(2026), 2)
        self.assertEqual(n.store.next_number(2027), 1)
        self.assertEqual(n.store.reports()[0]["machine"]["serial"], "SAMPLE123")
        self.assertEqual(s.save(), s.saved)                         # pressing Save twice makes one certificate

    def test_without_memtest_is_a_draft(self):
        s = self.session(reports={})
        self.begin(s, "quick", True)
        self.by_hand(s)
        s.finish()
        self.assertIsNone(s.save()["number"], s.error)
        self.assertTrue(s.saved["pdf"].startswith("roboczy-"))
        self.assertIn("maszyna niecertyfikowana", cert.page(s.data(), "pl"))
        self.assertNotIn("QTARS Certified", cert.page(s.data(), "pl"))

    def test_left_out_tests_are_in_the_reports_language(self):
        s = self.session(reports={})
        self.begin(s, "quick", True)
        s.finish()
        pl, en = cert.page(s.data(), "pl"), cert.page(s.data(), "en")
        self.assertIn("Ocena kosmetyczna: pominięty przez testera", pl)
        self.assertIn("Looks: left out by the tester", en)
        for n, r in s.results.items():
            if r["en"] != r["pl"]:
                self.assertNotIn(cert.html.escape(r["en"]) + "<", pl, n)

    def test_memtest_errors_fail(self):
        s = self.session(reports={"MT86P_01": memtest(errors=5)})
        self.begin(s, "quick")
        self.by_hand(s)
        s.finish()
        self.assertEqual((s.results[13]["r"], s.verdict()), ("no", "FAIL"))
        for lang in ("pl", "en"):
            self.assertNotIn("QTARS Certified", cert.page(s.data("QTARS-2026-000001"), lang))       # a machine that failed is not certified
        self.assertIn("Warto wiedzieć", cert.page(s.data(), "pl"))

    def test_bios_password_is_a_remark(self):
        s = self.session(password=1)
        self.begin(s, "quick")
        self.by_hand(s)
        s.finish()
        self.assertEqual((s.results[40]["r"], s.results[40]["en"], s.verdict()), ("cf", "password set", "REMARKS"))

    def test_desktop(self):
        s = self.session(laptop=False)
        self.begin(s)
        for n in (5, 7, 8, 9, 11, 29, 30, 36, 37):
            self.assertEqual(s.results[n]["r"], "na", checks.T[n][0])

    def test_without_a_graphics_driver_nothing_is_blamed(self):
        s = self.session()
        s.b.glob = (lambda g: lambda p: [] if "/class/drm/" in p else g(p))(s.b.glob)
        self.begin(s)
        self.assertEqual([s.results[n]["r"] for n in (5, 27)], ["sk", "sk"])

    def test_no_answer_and_broken_test(self):
        s = self.session(tools={"smartctl": NoAnswer("smartctl"), "fio": ZeroDivisionError()})
        self.begin(s)
        self.assertEqual((s.results[14]["r"], s.results[14]["en"], s.results[16]["r"], s.results[17]["r"]), ("no", "no answer", "sk", "ok"))

    def test_goes_on_after_a_freeze(self):
        s = self.session()
        self.begin(s, "extended")
        o = s.store.read_json("raporty/niedokonczone.json", {})
        for n in ("19", "20", "21", "23", "17"):
            o["results"].pop(n)
        o["running"] = 19
        s.store.write_json("raporty/niedokonczone.json", o)
        n = self.session(store=s.store)
        self.assertTrue(n.unfinished)
        self.assertTrue(n.resume())
        n.thread.join(20)
        self.assertEqual((n.results[19]["r"], n.results[20]["r"], n.results[17]["r"], n.results[7]["r"]), ("no", "sk", "ok", "ok"))
        self.assertIsNone(self.session(store=s.store, serial="OTHER").unfinished)

    def test_hand_answers_are_checked(self):
        s = self.session()
        self.begin(s, "quick")
        self.assertFalse(s.hand(7, "ok", "", ""))
        self.assertFalse(s.hand(28, "great", "", ""))
        self.assertFalse(s.hand(99, "ok", "", ""))

    def test_settings_with_rubbish(self):
        st = self.stick()
        with open(st.path("qtars.json"), "w") as f:
            f.write('{"language": "xx", "limits": {"battery_fail": "lots", "temp_fail": 95, "other": 1}}')
        s = self.session(store=st)
        self.assertEqual((s.lang, s.lim["battery_fail"], s.lim["temp_fail"], "other" in s.lim), ("pl", 50, 95, False))
        with open(st.path("qtars.json"), "w") as f:
            f.write("{broken")
        self.assertEqual(self.session(store=st).lang, "pl")


class Wipe(Base):
    WRITES = re.compile(r"^(dd|nvme format)\b")

    def writes(self, s):
        return [c for c in s.b.fake.calls if self.WRITES.match(c)]

    def choose(self, s, word="WIPE", ok=True):
        s.set_wipe(on=True)
        if ok:
            s.set_wipe(dev="/dev/nvme0n1", ok=True)
        s.set_wipe(word=word)

    def test_off_unless_asked(self):
        s = self.session()
        self.begin(s)
        self.assertEqual((s.results[18]["r"], s.results[18]["en"], self.writes(s)), ("sk", "not chosen", []))
        self.assertNotIn("Drive wiped", cert.page(s.data(), "en"))

    def test_needs_a_drive_and_the_word(self):
        for word, ok in (("", True), ("yes", True), ("WIPE", False)):
            s = self.session()
            s.tester = "T"
            for c in s.confirm.values():
                c["ok"] = True
            self.choose(s, word, ok)
            self.assertFalse(s.start("extended"), (word, ok))
            self.assertEqual(self.writes(s), [])
            s.set_wipe(on=False)
            self.assertTrue(s.ready())
            s.set_wipe(on=True)
            self.assertEqual((s.wipe["picked"], s.wipe["word"]), ([], ""))         # off and on again starts from nothing

    def test_only_a_listed_drive_can_be_ticked(self):
        s = self.session()
        self.assertFalse(s.set_wipe(dev="/dev/nvme0n1", ok=True))                   # not switched on
        s.set_wipe(on=True)
        for dev in ("/dev/sda", "/dev/sdz", "", 5, None):
            s.set_wipe(dev=dev, ok=True)
        s.set_wipe(dev="/dev/nvme0n1", ok="yes")
        self.assertEqual(s.wipe["picked"], [])

    def test_wipes_last_and_says_so(self):
        for mode in ("quick", "extended"):
            s = self.session()
            self.choose(s, " kasuj ")
            self.begin(s, mode)
            self.assertEqual(s.results[18]["r"], "ok", s.results[18])
            self.assertIn("S4EM0000", s.results[18]["en"])
            self.assertIn("erased by the drive itself", s.results[18]["en"])
            w = self.writes(s)
            self.assertEqual((len(w), all("/dev/nvme0n1" in x for x in w)), (2, True), w)
            tests = [i for i, c in enumerate(s.b.fake.calls) if re.match("smartctl|fio|badblocks|stress-ng|memtester", c)]
            self.assertGreater(s.b.fake.calls.index(w[0]), max(tests))
            self.assertFalse(s.set_wipe(on=True))                                   # too late to change
            self.assertIn("Drive wiped", cert.page(s.data(), "en"))

    def test_without_its_own_erase(self):
        s = self.session(tools={"nvme id-ctrl": (0, '{"oacs": 0}')})
        self.choose(s)
        self.begin(s)
        self.assertEqual((s.results[18]["r"], len(self.writes(s))), ("ok", 1))
        self.assertIn("spare area", s.results[18]["en"])
        s = self.session()
        s.b.fake.put("/sys/class/block/nvme0n1/x", "")
        s.b.fake.put("/sys/class/block/nvme0n2/x", "")                             # its own erase could take the other one too
        self.choose(s)
        self.begin(s)
        self.assertFalse(any(c.startswith("nvme format") for c in s.b.fake.calls))

    def test_refuses_when_not_sure(self):
        m, b = self.machine()
        d = wipe.wipeable(b)
        self.assertEqual([x["dev"] for x in d], ["/dev/nvme0n1"])
        for k, v in (("serial", "OTHER"), ("bytes", 5), ("name", "Other"), ("dev", "/dev/nvme1n1")):
            self.assertEqual(wipe.wipe(b, [{**d[0], k: v}], print)[0], "wa", k)
        for p, v in (("/proc/mounts", "/dev/sda1 /run/live/medium vfat ro 0 0\n/dev/nvme0n1p2 /x ext4 rw 0 0"), ("/proc/swaps", "Filename\n/dev/nvme0n1p3 partition 1 0 -2"), ("/sys/class/block/nvme0n1/nvme0n1p1/holders/dm-0", "")):
            m, b = self.machine()
            m.put(p, v)
            self.assertIn("in use", wipe.wipe(b, d, print)[1], p)
            self.assertFalse([c for c in m.calls if self.WRITES.match(c)])
        m, b = self.machine()
        m.put("/proc/mounts", "")                                                  # which drive is the stick? not known
        self.assertEqual((wipe.wipeable(b), wipe.wipe(b, d, print)[0]), ([], "wa"))
        self.assertFalse([c for c in m.calls if self.WRITES.match(c)])

    def test_failed_stopped_or_silent(self):
        for tool, r, text in (((1, "Input/output error"), "no", "couldn't be wiped"), (NoAnswer("dd"), "no", "stopped answering"), (Stopped(), "wa", "NOT safely wiped")):
            s = self.session(tools={"dd if=": tool})
            self.choose(s)
            self.begin(s)
            self.assertEqual(s.results[18]["r"], r)
            self.assertIn(text, s.results[18]["en"])

    def test_never_goes_on_after_a_restart(self):
        for running, text in ((17, "not wiped"), (18, "NOT safely wiped")):
            s = self.session()
            self.choose(s)
            self.begin(s)
            o = s.store.read_json("raporty/niedokonczone.json", {})
            o["results"].pop("18")
            o["running"] = running
            s.store.write_json("raporty/niedokonczone.json", o)
            n = self.session(store=s.store)
            self.choose(n)
            self.assertTrue(n.resume())
            n.thread.join(20)
            self.assertEqual((n.results[18]["r"], self.writes(n)), ("wa", []))
            self.assertIn(text, n.results[18]["en"])

    def test_real_commands_on_a_file(self):
        p = os.path.join(self.dir, "drive")
        size = (9 << 20) + 512                                                     # not a round number, so the tail counts too
        with open(p, "wb") as f:
            f.write(os.urandom(size))
        d, b = {"dev": p, "name": "Drive", "serial": "", "bytes": size, "kind": "HDD"}, Box()
        self.assertFalse(wipe.is_empty(b, d))
        self.assertTrue(wipe.overwrite(b, d, print))
        self.assertTrue(wipe.is_empty(b, d))
        self.assertEqual(os.path.getsize(p), size)
        for at in (0, size - 1):
            with open(p, "r+b") as f:
                f.seek(at)
                f.write(b"x")
            self.assertFalse(wipe.is_empty(b, d), at)
            wipe.overwrite(b, d, print)
        gone = {**d, "dev": os.path.join(self.dir, "gone")}
        self.assertFalse(wipe.overwrite(b, gone, print))
        self.assertFalse(os.path.exists(gone["dev"]))


class Page(Base):
    def test_certificate_text_is_safe_and_whole(self):
        st = self.stick(MT86P_01=memtest())
        st.write_json("qtars.json", {"footer": "<b>shop</b>"})
        s = self.session(store=st)
        s.confirm[40]["note"] = "<script>x</script>"
        self.begin(s)
        self.by_hand(s)
        s.finish()
        for lang in ("pl", "en"):
            p = cert.page(s.data("QTARS-2026-000009"), lang)
            self.assertNotIn("<script", p)
            self.assertIn("&lt;b&gt;shop", p)
            for n, t in checks.T.items():
                self.assertIn(cert.html.escape(t[1 if lang == "pl" else 0]), p)
            self.assertTrue("Potwierdzone przez testera" in p if lang == "pl" else "Confirmed by the tester" in p)

    def test_every_result_has_both_languages(self):
        s = self.session()
        self.begin(s)
        for n, r in s.results.items():
            self.assertTrue(r["en"] and r["pl"], n)
        self.assertEqual(len(checks.T), 44)
        self.assertEqual([n for g in checks.GROUPS for n in range(g[2], g[3] + 1)], list(range(1, 45)))
        self.assertEqual(sorted(checks.ORDER), [n for n, t in checks.T.items() if t[2] == "auto"])


class Real(unittest.TestCase):
    """With real programs."""

    def test_time_limit_stop_and_missing(self):
        b = Box()
        t = time.time()
        with self.assertRaises(NoAnswer):
            b.run(["sh", "-c", "sleep 30 & sleep 30"], limit=0.5)
        self.assertLess(time.time() - t, 5)
        threading.Timer(0.3, b.stop.set).start()
        with self.assertRaises(Stopped):
            b.run(["sleep", "30"], limit=60)
        b.stop.clear()
        self.assertEqual(b.run(["no-such-tool"])[0], 127)
        got = []
        self.assertEqual(b.run(["printf", "a\\nb\\rc"], each=got.append), (0, "a\nb\rc"))
        self.assertEqual(got, ["a", "b", "c"])
        t = time.time()
        b.run(["sh", "-c", "echo enough; sleep 30"], each=lambda x: x == "enough")
        self.assertLess(time.time() - t, 5)


class Server(Base):
    def setUp(self):
        super().setUp()
        self.s = self.session()
        self.h = make(self.s, 0)
        threading.Thread(target=self.h.serve_forever, daemon=True).start()
        self.addCleanup(self.h.server_close)
        self.addCleanup(self.h.shutdown)
        self.u = f"http://127.0.0.1:{self.h.server_port}"

    def ask(self, p, data=None, **head):
        r = urllib.request.Request(self.u + p, data=None if data is None else json.dumps(data).encode(), headers={"Content-Type": "application/json", **head})
        try:
            with urllib.request.urlopen(r, timeout=20) as x:
                return x.status, x.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_pages(self):
        for p in ("/", "/app.js", "/style.css", "/mark.svg", "/api/base", "/api/state", "/api/inputs", "/api/reports", "/api/certificate.html"):
            self.assertEqual(self.ask(p)[0], 200, p)
        for p in ("/../main.py", "/%2e%2e/main.py", "/nothing", "/api/camera.jpg"):
            self.assertEqual(self.ask(p)[0], 404, p)

    def test_only_this_machine(self):
        self.assertEqual(self.ask("/api/state", Host="evil.example")[0], 403)
        self.assertEqual(self.ask("/api/off", {}, **{"Content-Type": "text/plain"})[0], 403)

    def test_rubbish(self):
        for d in ({"n": "x"}, {"n": None}, [], {"n": 40, "ok": 1}):
            self.assertIn(self.ask("/api/confirm", d)[0], (200, 400))
        self.assertEqual(json.loads(self.ask("/api/nope", {})[1]), {"ok": False})


if __name__ == "__main__":
    unittest.main()
