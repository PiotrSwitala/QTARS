"""One machine, from the tester's three ticks to the certificate."""
import datetime, re, threading
from . import cert, memreport
from .box import NoAnswer, Stopped
from .checks import Checks, LIMITS, ORDER, T, drives, identity, machine_says, verdict
from .store import safe
from .wipe import NOT_CHOSEN, WORDS, wipeable

OPEN = "raporty/niedokonczone.json"
NOT_ASKED = {"r": "sk", "en": "not part of the quick test", "pl": "poza testem szybkim"}


class Session:
    def __init__(self, box, store, version="1.0.0", now=datetime.datetime.now):
        self.b, self.store, self.version, self.now = box, store, version, now
        self.lock, self.thread = threading.RLock(), None
        s = store.read_json("qtars.json", {})
        self.set = s
        self.lang = s.get("language") if s.get("language") in ("pl", "en") else "pl"
        lim = s.get("limits") if isinstance(s.get("limits"), dict) else {}
        self.lim = {**LIMITS, **{k: v for k, v in lim.items() if k in LIMITS and isinstance(v, (int, float)) and not isinstance(v, bool)}}
        self.image = store.read_text("live/image.sha256")
        self.fresh()

    def fresh(self):
        self.machine = identity(self.b)
        self.says = machine_says(self.b)
        self.phase, self.results, self.running, self.progress = "before", {}, None, ""
        self.confirm = {n: {"ok": False, "note": ""} for n in (40, 41, 10)}
        self.confirmed, self.tester = "", str(self.set.get("tester", ""))
        self.mode, self.certified, self.saved, self.notes, self.when, self.error = "extended", True, None, "", "", ""
        self.memtest, self.asked = None, False
        self.queue, self.checks = [], None
        self.wipe = {"on": False, "drives": [], "picked": [], "word": ""}
        self.look_memtest()
        o = self.store.read_json(OPEN, {})
        self.unfinished = o if o.get("key") == self.key() and o.get("results") else None

    def key(self):
        return "|".join((self.machine["model"], self.machine["serial"], self.machine["uuid"]))

    # ----- before testing -----
    def look_memtest(self):
        self.memtest = memreport.find(self.store.dir, self.machine, self.now(), self.lim["memtest_hours"], self.lim["memtest_passes"])

    def memtest_ok(self):
        return bool(self.memtest and (self.memtest["why"] == "" or self.memtest["why"] == "ask" and self.asked))

    def set_wipe(self, on=None, dev=None, ok=False, word=None):
        """The option to wipe. Switching it on or off always starts from nothing ticked."""
        with self.lock:
            if self.phase != "before":
                return False
            if on is not None:
                self.wipe = {"on": bool(on), "drives": wipeable(self.b) if on else [], "picked": [], "word": ""}
            elif not self.wipe["on"]:
                return False
            if dev is not None:
                d = [x for x in self.wipe["drives"] if x["dev"] == dev]
                self.wipe["picked"] = [x for x in self.wipe["picked"] if x["dev"] != dev] + (d if ok is True else [])
            if word is not None:
                self.wipe["word"] = str(word)[:20]
            return True

    def wipe_ok(self):
        """Not asked for, or: at least one drive ticked and the word typed."""
        return not self.wipe["on"] or bool(self.wipe["picked"]) and self.wipe["word"].strip().upper() in WORDS

    def ready(self):
        return self.wipe_ok() and bool(self.tester.strip()) and all(c["ok"] for c in self.confirm.values())

    def start(self, mode, without=False):
        with self.lock:
            if self.phase != "before" or not self.ready() or mode not in ("quick", "extended") or not (without or self.memtest_ok()):
                return False
            self.mode, self.certified, self.phase = mode, not without, "testing"
            self.when = self.confirmed = self.now().isoformat(timespec="seconds")
            self.results = {n: dict(NOT_ASKED) for n, t in T.items() if mode == "quick" and not t[3]}
            if self.wipe["on"]:
                self.results.pop(18, None)          # in the quick test too, when it was asked for
            else:
                self.results[18] = dict(zip(("r", "en", "pl"), NOT_CHOSEN))
            for n, c in self.confirm.items():
                en, pl = self.says.get(n) or ("the machine doesn't say", "komputer tego nie podaje")
                self.results[n] = {"r": "cf", "en": en, "pl": pl, "note": c["note"].strip(),
                                   "bad": n == 40 and en == "password set" or n == 41 and bool(re.match(r"(enable|activ|on\b)", en, re.I))}
            for n, na in self.not_here().items():
                self.results.setdefault(n, na)
            self._remember(tester=self.tester)
            self._go()
            return True

    def resume(self):
        """The machine stopped answering during a test: that test failed; the rest goes on."""
        with self.lock:
            o = self.unfinished
            if self.phase != "before" or not o:
                return False
            self.results = {int(k): v for k, v in o["results"].items()}
            self.mode, self.certified, self.when, self.confirmed, self.tester, self.notes = (o[k] for k in ("mode", "certified", "when", "confirmed", "tester", "notes"))
            if o.get("running"):
                self.results[int(o["running"])] = {"r": "no", "en": "no answer: the machine stopped", "pl": "brak odpowiedzi: komputer się zatrzymał"}
                if int(o["running"]) == 18:
                    self.results[18] = {"r": "wa", "en": "wiping was interrupted, the drive is NOT safely wiped", "pl": "kasowanie przerwane, dysk NIE jest bezpiecznie skasowany"}
                if int(o["running"]) == 19:
                    for n in (20, 21, 23):
                        self.results[n] = {"r": "sk", "en": "the machine stopped before", "pl": "komputer zatrzymał się wcześniej"}
            # a yes given before the machine stopped doesn't count any more
            self.wipe = {"on": False, "drives": [], "picked": [], "word": ""}
            self.results.setdefault(18, {"r": "wa", "en": "not wiped: the machine stopped before it", "pl": "nie skasowano: komputer zatrzymał się wcześniej"})
            if self.certified and not self.memtest_ok():
                self.memtest = o.get("memtest")
                self.asked = True
            self.phase, self.unfinished = "testing", None
            self._go()
            return True

    def not_here(self):
        out, laptop = {}, self.machine["laptop"]
        if not laptop:
            no = {"r": "na", "en": "not a laptop", "pl": "to nie laptop"}
            out.update({11: no, 29: no, 30: no})
        if self.b.fake is None and not self.b.glob("/dev/video*"):
            out[33] = {"r": "wa", "en": "no camera found", "pl": "nie wykryto kamery"} if laptop else {"r": "na", "en": "no camera", "pl": "brak kamery"}
        return out

    # ----- the tests that run by themselves -----
    def _go(self):
        self.queue = [n for n in ORDER if n not in self.results]
        self.checks = Checks(self.b, self.lim, self._tell, self.memtest if self.certified else None, self.wipe["picked"] if self.wipe["on"] and self.wipe_ok() else ())
        self.b.stop.clear()
        self.thread = threading.Thread(target=self._work, daemon=True)
        self.thread.start()

    def _tell(self, text):
        self.progress = text

    def _work(self):
        while True:
            with self.lock:
                if self.phase != "testing" or not self.queue:
                    self.running = None
                    break
                n = self.running = self.queue.pop(0)
                self.progress = ""
            self._save_open()
            try:
                r, en, pl = self.checks.run(n)
            except Stopped:
                r, en, pl = "sk", "skipped by the tester", "pominięty przez testera"
                if n == 19:
                    with self.lock:
                        self.queue = [x for x in self.queue if x not in (20, 21, 23)]
                        for x in (20, 21, 23):
                            self.results[x] = {"r": r, "en": en, "pl": pl}
            except NoAnswer:
                r, en, pl = "no", "no answer", "brak odpowiedzi"
            except Exception as e:      # one test that breaks never takes the others with it
                self.b.keep(f"error-{n}", repr(e))
                r, en, pl = "sk", "couldn't run", "nie udało się uruchomić"
            self.b.stop.clear()
            with self.lock:
                self.results[n] = {"r": r, "en": en, "pl": pl}
        self._save_open()

    def skip(self):
        if self.running:
            self.b.stop.set()

    def stop(self):
        """Ends the tests that run by themselves; what is left counts as not done."""
        with self.lock:
            for n in self.queue:
                self.results[n] = {"r": "sk", "en": "stopped by the tester", "pl": "przerwano przez testera"}
            self.queue = []
        self.skip()

    # ----- by hand -----
    def hand(self, n, r, en, pl, note=""):
        if self.phase != "testing" or n not in T or T[n][2] != "hand" or r not in ("ok", "wa", "no", "na", "sk"):
            return False
        with self.lock:
            self.results[n] = {"r": r, "en": str(en)[:120], "pl": str(pl)[:120], **({"note": str(note)[:300]} if note else {})}
        self._save_open()
        return True

    def left(self):
        """The tests by hand still to do."""
        return [n for n, t in T.items() if t[2] == "hand" and n not in self.results]

    def finish(self):
        """To the result; what wasn't done says so."""
        with self.lock:
            if self.phase != "testing" or self.running or self.queue:
                return False
            for n in T:
                self.results.setdefault(n, {"r": "sk", "en": "left out by the tester", "pl": "pominięty przez testera"})
            self.phase = "result"
        self._save_open()
        return True

    def back(self):
        if self.phase == "result" and not self.saved:
            with self.lock:
                self.phase = "testing"
                self.results = {n: r for n, r in self.results.items() if r["en"] != "left out by the tester"}

    def wanted(self):
        return [n for n, t in T.items() if self.mode == "extended" or t[3]]

    def verdict(self):
        return verdict(self.results, self.wanted())

    # ----- saving -----
    def data(self, number=None):
        return {"number": number, "certified": self.certified, "when": self.when, "confirmed": self.confirmed, "tester": self.tester, "mode": self.mode, "machine": self.machine,
                "verdict": self.verdict(), "results": {str(k): v for k, v in sorted(self.results.items())}, "notes": self.notes, "version": self.version,
                "image": self.image, "footer": str(self.set.get("footer", ""))[:200], "language": self.lang, "limits": self.lim,
                "drives": [f"{d['name']} {d['serial']}" for d in drives(self.b)]}

    def save(self):
        with self.lock:
            if self.phase != "result" or self.saved:
                return self.saved
            self.error = ""
            try:
                with self.store:
                    y = self.now().year
                    k = self.store.next_number(y) if self.certified else 0
                    number = f"QTARS-{y}-{k:06d}" if self.certified else None
                    d = self.data(number)
                    name = f"{number or 'roboczy-' + self.now().strftime('%Y%m%d-%H%M%S')}_{safe(self.machine['serial'])}"
                    doc, zip_ = cert.pdf(d, self.lang), cert.bundle(d, self.b.raw, self.memtest["text"] if self.certified and self.memtest else "")
                    self.store.write(f"raporty/{name}.pdf", doc)
                    self.store.write(f"raporty/{name}.zip", zip_)
                    if self.certified:
                        self.store.use_number(y, k)
                        if self.memtest and self.memtest.get("file"):
                            self.store.retire(self.memtest["file"])
                    self.store.write_json(OPEN, {})
                self.saved = {"number": number, "pdf": name + ".pdf", "zip": name + ".zip", "pdf_kb": len(doc) // 1024 + 1, "zip_kb": len(zip_) // 1024 + 1}
            except Exception as e:
                self.error = str(e)[:200] or type(e).__name__
            return self.saved

    def _save_open(self):
        if not self.store.can:
            return
        with self.lock:
            m = {k: v for k, v in (self.memtest or {}).items()}
            d = {"key": self.key(), "running": self.running, "results": self.results, "mode": self.mode, "certified": self.certified, "when": self.when,
                 "confirmed": self.confirmed, "tester": self.tester, "notes": self.notes, "memtest": m}
        try:
            self.store.write_json(OPEN, d)
        except Exception:
            pass

    def _remember(self, **kw):
        self.set = {**self.store.read_json("qtars.json", {}), **kw}
        if self.store.can:
            try:
                self.store.write_json("qtars.json", self.set)
            except Exception:
                pass

    def set_lang(self, lang):
        if lang in ("pl", "en") and lang != self.lang:
            self.lang = lang
            self._remember(language=lang)

    def earlier(self):
        """This machine tested before: the newest earlier report on the stick."""
        s = self.machine["serial"]
        return next((r for r in self.store.reports() if s and (r.get("machine") or {}).get("serial") == s and r.get("when") != self.when), None)

    def state(self):
        with self.lock:
            m = self.memtest and {k: self.memtest[k] for k in ("file", "date", "mb", "passes", "errors", "why", "serial")}
            return {"lang": self.lang, "version": self.version, "phase": self.phase, "machine": self.machine, "says": {str(k): v for k, v in self.says.items()},
                    "confirm": {str(k): v for k, v in self.confirm.items()}, "tester": self.tester, "memtest": m, "memtest_ok": self.memtest_ok(), "asked": self.asked,
                    "ready": self.ready(), "wipe": {**self.wipe, "ok": self.wipe_ok()}, "mode": self.mode, "certified": self.certified, "results": {str(k): v for k, v in self.results.items()}, "running": self.running,
                    "progress": self.progress, "queue": len(self.queue), "left": self.left() if self.phase == "testing" else [], "verdict": self.verdict() if self.phase == "result" else "",
                    "saved": self.saved, "error": self.error, "can_save": self.store.can, "secure_boot": Checks(self.b).secure_boot(), "notes": self.notes, "limits": self.lim,
                    "unfinished": self.unfinished and {"running": self.unfinished.get("running"), "when": self.unfinished.get("when")}}
