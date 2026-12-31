"""QTARS Certified: one PDF, black on white. The same page is the preview on the screen."""
import html, io, json, zipfile
from .checks import GROUPS, T

RES = {"ok": ("PASS", "PASS"), "wa": ("ATTENTION", "UWAGA"), "no": ("FAIL", "FAIL"), "na": ("N/A", "N/D"), "cf": ("CONFIRMED BY TESTER", "POTWIERDZONE PRZEZ TESTERA"),
       "sk": ("NOT DONE", "NIE WYKONANO")}
VER = {"PASS": ("PASS: the machine works", "PASS — maszyna sprawna"), "REMARKS": ("PASS, with remarks", "PASS z uwagami"), "FAIL": ("FAIL", "FAIL")}
CSS = """@page{size:A4;margin:16mm 15mm 18mm;@bottom-right{content:counter(page) "/" counter(pages);font:9pt Inter,"DejaVu Sans",sans-serif}}
*{box-sizing:border-box}body{margin:0;font:10pt/1.4 Inter,"DejaVu Sans",sans-serif;color:#111;background:#fff}h1{font-size:23pt;margin:0;letter-spacing:-.02em}h2{font-size:13pt;margin:7mm 0 2mm;break-after:avoid}
header{display:flex;justify-content:space-between;align-items:flex-end;border-bottom:.7mm solid #111;padding-bottom:3mm;margin-bottom:4mm}table{width:100%;border-collapse:collapse}
td{padding:1.4mm 2mm 1.4mm 0;border-bottom:.2mm solid #bbb;vertical-align:top}tr{break-inside:avoid}.v{border:.7mm solid #111;padding:3.5mm 5mm;margin:5mm 0}.v b{font-size:17pt;display:block}
.c{border:.3mm dashed #555;padding:3mm 5mm;margin:5mm 0}.k td:last-child{text-align:right;font-weight:600}.n{width:8mm;color:#555}.r{text-align:right;font-weight:700;font-size:8pt;white-space:nowrap;width:44mm}
small,.f{color:#444;font-size:8.5pt}.f{margin-top:6mm;border-top:.2mm solid #bbb;padding-top:2.5mm}.p{break-before:page}
@media screen{body{padding:24px 30px}}"""


def page(d, lang):
    """The certificate, or the draft report when the deep memory test was left out."""
    i = 1 if lang == "pl" else 0
    q = lambda en, pl: pl if i else en
    e = lambda s: html.escape(str(s))
    val = lambda n: e(d["results"].get(str(n), {}).get("pl" if i else "en", "—"))
    row = lambda k, v: f"<tr><td>{e(k)}</td><td>{e(v)}</td></tr>"
    name = lambda n: T[n][1] if i else T[n][0]
    m, cert = d["machine"], d["certified"]
    res = lambda n: d["results"].get(str(n), {"r": "sk", "en": "", "pl": ""})
    noted = [n for n in T if res(n).get("note")]
    key = [(q("Battery", "Bateria"), 7), (q("Drive", "Dysk"), 14), (q("Memory", "Pamięć RAM"), 13), (q("Highest temperature", "Temperatura maksymalna"), 20)]
    if res(18)["r"] != "sk":
        key.insert(2, (q("Drive wiped", "Kasowanie dysku"), 18))
    look = d["results"].get("44", {}).get("pl" if i else "en", "—")
    out = [f"<!doctype html><html lang={lang}><meta charset=utf-8><title>{e(d['number'] or 'QTARS')}</title><style>{CSS}</style><header><h1>",
           q("QTARS: draft report", "QTARS: raport roboczy") if not cert else q("QTARS: test report", "QTARS: raport z testu") if d["verdict"] == "FAIL" else "QTARS Certified", f"</h1><b>{e(d['number'] or '')}</b></header>"]
    if not cert:
        out.append(f"<p><b>{q('The deep memory test was left out: this machine is not certified.', 'Deep memory test pominięty — maszyna niecertyfikowana.')}</b></p>")
    out += ["<table class=k>", row(q("Machine", "Urządzenie"), m["model"] or "—"), row(q("Serial number", "Numer seryjny"), m["serial"] or "—"), row("UUID", m["uuid"] or "—"),
            row(q("Tested", "Data testu"), d["when"].replace("T", " ")[:16] + " · " + (q("extended", "rozszerzony") if d["mode"] == "extended" else q("quick", "szybki"))),
            row("Tester", d["tester"]), "</table>", f"<div class=v><b>{e(VER[d['verdict']][i])}</b>{q('Looks', 'Ocena kosmetyczna')}: {e(look)}</div><table class=k>"]
    out += [f"<tr><td>{a}</td><td>{val(n)}</td></tr>" for a, n in key]
    worth = [n for r in ("no", "wa", "cf") for n in T if res(n)["r"] == r and (r != "cf" or res(n).get("bad"))]
    if worth:
        out.append("</table><h2>" + q("Worth knowing", "Warto wiedzieć") + "</h2><table class=k>" + "".join(f"<tr><td>{e(name(n))}</td><td>{val(n)}</td></tr>" for n in worth))
    out.append(f"</table><div class=c><b>{q('Confirmed by the tester, not measured', 'Potwierdzone przez testera, nie zmierzone')}</b><br>")
    out.append("<br>".join(f"{e(name(n))}: {val(n)}" + (f" ({e(res(n)['note'])})" if res(n).get("note") else "") for n in (40, 41, 10)))
    out.append(f"<br><small>{e(d['tester'])}, {e(d['confirmed'].replace('T', ' ')[:16])}</small></div>")
    foot = q("Tested with QTARS {}, 44 checkpoints; results below. Issued by the tester; it can't be checked online.",
             "Test wykonany narzędziem QTARS {} — 44 punkty kontrolne; wyniki poniżej. Dokument wystawia tester; nie można go sprawdzić online.").format(d["version"])
    out.append(f"<p class=f>{e(foot)}<br>{q('Image SHA-256', 'SHA-256 obrazu')}: {e(d['image'] or '—')}{'<br>' + e(d['footer']) if d.get('footer') else ''}</p>")
    out.append(f"<div class=p></div><header><h1>{q('All 44 results', 'Wszystkie 44 wyniki')}</h1><b>{e(d['number'] or '')}</b></header>")
    for en, pl, a, z in GROUPS:
        out.append(f"<h2>{pl if i else en}</h2><table>")
        for n in range(a, z + 1):
            out.append(f"<tr><td class=n>{n}</td><td>{e(name(n))}<br><small>{e(res(n).get('pl' if i else 'en', ''))}</small></td><td class=r>{RES[res(n)['r']][i]}</td></tr>")
        out.append("</table>")
    if noted or d.get("notes"):
        out.append(f"<h2>{q('Tester’s notes', 'Notatki testera')}</h2>" + "".join(f"<p>{e(name(n))}: {e(res(n)['note'])}</p>" for n in noted) + (f"<p>{e(d['notes'])}</p>" if d.get("notes") else ""))
    return "".join(out)


def pdf(d, lang):
    from weasyprint import HTML
    return HTML(string=page(d, lang)).write_pdf()


def bundle(d, raw, memtest_text):
    """Everything the tools said, for a complaint later. The Windows key and the neighbours' networks are never in it."""
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("qtars.json", json.dumps(d, ensure_ascii=False, indent=1))
        for k, v in sorted(raw.items()):
            z.writestr(f"raw/{k.replace('/', '_')}.txt", v)
        if memtest_text:
            z.writestr("raw/memtest86.txt", memtest_text)
    return f.getvalue()
