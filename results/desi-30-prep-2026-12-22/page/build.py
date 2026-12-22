"""Self-contained pages of the DESI fits and input spectra.

python3 build.py fits --flags flags.csv --panels DIR --out fits.html      DIR: <targetid>_{a,b,c,d}.webp, stacked.webp and sdss_ages.webp
python3 build.py spectra --targets targets.csv --images DIR --out spectra.html      DIR: <targetid>.webp
"""
import argparse, base64, csv, html, re
from pathlib import Path
from PIL import Image

HERE = Path(__file__).resolve().parent
KINDS = ["failed fit", "poor spectrum fit", "poor photometry fit", "age at grid end", "two peaks", "young stars",
         "low [Fe/H]", "odd [alpha/Fe]", "high dust", "dispersion off",
         "abundance or dust amount at prior edge", "other parameter at prior edge", "stars older than the Universe"]
AB = r"(\[Fe/H\]|\[alpha/Fe\]|\[C/Fe\]|\[N/Fe\]|tau_V)"
RULES = [(AB + r": \d+% of posterior", 10), (r".+: \d+% of posterior", 11), ("all predicted fluxes NaN", 0),
         (r"chi2/N .*error floor", 1), (r"chi2/N .*worst band", 2), (r"\d+% of mass in the", 3), (r"\d+% of mass \(16", 12), ("two separate peaks", 4),
         (r"\d+% of mass formed", 5), (r"\[Fe/H\] ", 6), (r"\[alpha/Fe\] ", 7), ("tau_V ", 8), (r"\d+ against", 9)]
PANELS = {"a": ("Spectrum", "Spectrum and pull"), "b": ("Photometry", "Photometry and pull"),
          "c": ("Corner", "Corner of the posteriors"), "d": ("SFH", "Star formation history")}
GROUPS = {"stacked": "Mean residual by redshift group", "sdss_ages": "Ages beside SDSS"}  # figures above the galaxies


def sym(t):
    t = t.replace("chi2/N nan", "chi2/N NaN").replace("chi2", "χ²").replace("alpha", "α").replace(" sigma", "σ")
    t = re.sub(r">=\s*", "≥\u00a0", t); t = re.sub(r"([<>])\s*", "\\1\u00a0", t)
    t = re.sub(r"(?<![\w.])-(?=\d)", "−", t); t = re.sub(r"(?<=\d)-(?=\d)", "–", t)
    t = re.sub(r"(?<=\d) (?=Gyr|km/s)", "\u00a0", t)
    return html.escape(t).replace("tau_V", "τ<sub>V</sub>").replace("_", "_<wbr>")


def cap(t): return t[0].upper() + t[1:]


def panel(path, cls, alt, extra="", lazy=True):
    w, h = Image.open(path).size
    return (f'<button class="panel {cls}" {extra} aria-label="Enlarge {alt[0].lower() + alt[1:]}"><img width="{w}" height="{h}"{" loading=lazy" if lazy else ""} decoding="async" '
            f'alt="{alt}" src="data:image/webp;base64,{base64.b64encode(path.read_bytes()).decode()}"></button>')


def oddities(r):
    """Kinds of oddity of one galaxy, and their list with measured values and threshold."""
    parts = lambda name: [t.strip() for t in r[name].split(";") if t.strip()]
    kinds = parts("what_is_odd"); got = {k: [] for k in kinds}
    limit = dict(t.split(": ", 1) for t in parts("threshold"))
    for v in parts("measured_value"):
        got[KINDS[next(i for p, i in RULES if re.match(p, v))]].append(v)
    if not all(got.values()): raise SystemExit(f"{r['targetid']}: an oddity has no measured value")
    out = ""
    for k, vs in got.items():
        out += f'<dt data-k="{KINDS.index(k)}">{sym(cap(k))}</dt>' + "".join(f"<dd>{sym(v)}</dd>" for v in vs)
        t = re.sub(r" \([^()]*\)$", "", limit[k])  # the source stays in flags.csv
        if re.search(r"\d", t): out += f"<dd>Threshold: {sym(t)}</dd>"
    return kinds, f"<dl>{out}</dl>" if out else ""


def fit_galaxy(r, folder):
    gid = r["targetid"]; kinds, dl = oddities(r)
    P = {x: panel(folder / f"{gid}_{x}.webp", "p" + x, f"{long}, {gid}", f'value="{x}"') for x, (_, long) in PANELS.items()}
    keys = ["any"] + [str(KINDS.index(k)) for k in kinds] if kinds else ["none"]
    return keys, (f'<div class="left"><div class="label"><h3>{gid}</h3><p><i>z</i> = {r["z"]}</p>{dl}</div>{P["b"]}{P["d"]}</div>'
                  f'<div class="right">{P["a"]}{P["c"]}</div>')


def spectrum_galaxy(r, folder):
    gid = r["targetid"]
    return [], f'<div class="label"><h3>{gid}</h3><p><i>z</i> = {r["z"]}</p></div>' + panel(folder / f"{gid}.webp", "pa", f"Spectrum, {gid}", 'value="a"')


ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="page", required=True)
for name, table, folder in (("fits", "--flags", "--panels"), ("spectra", "--targets", "--images")):
    s = sub.add_parser(name)
    s.add_argument(table, dest="table", type=Path, required=True); s.add_argument(folder, dest="folder", type=Path, required=True)
    s.add_argument("--out", type=Path, required=True)
a = ap.parse_args(); fits = a.page == "fits"
title = "DESI fits" if fits else "DESI input spectra"

recs = list(csv.DictReader(a.table.open(encoding="utf-8")))  # csv keeps targetid as text
for r in recs:
    if not re.fullmatch(r"\d{16,17}", r["targetid"]): raise SystemExit(f"targetid is not an integer of 16 or 17 digits: {r['targetid']}")
    r["group"] = int(r["redshift_group" if fits else "bin"]); r["num"] = float(r["z"]); r["z"] = f'{r["num"]:.4f}'
if not recs or len({r["targetid"] for r in recs}) != len(recs): raise SystemExit("no galaxies, or a targetid twice")
recs.sort(key=lambda r: (r["group"], r["num"]))
want = [f'{r["targetid"]}{x}.webp' for r in recs for x in (["_" + p for p in PANELS] if fits else [""])] + ([f"{x}.webp" for x in GROUPS] if fits else [])
missing = [f for f in want if not (a.folder / f).is_file()]
if missing: raise SystemExit(f"{len(missing)} images missing in {a.folder}:\n" + "\n".join(missing))

count = dict.fromkeys(["any", *map(str, range(len(KINDS))), "none"], 0); body = []; jumps = []
for x, name in GROUPS.items() if fits else ():
    body.append(f'<section class="stacked"><h2>{name}</h2>' + panel(a.folder / f"{x}.webp", "", name, f'id="{x}"', lazy=False) + "</section>\n")
for s, group in enumerate(sorted({r["group"] for r in recs})):
    mine = [r for r in recs if r["group"] == group]
    ends = list(dict.fromkeys(f'{r["num"]:.2f}' for r in (mine[0], mine[-1]))); span = "–".join(ends)
    jumps.append(f'<button value="{s}" aria-label="Go to z = {span}">' + "–".join(f"<span>{e}</span>" for e in ends).replace("</span>–", "–</span>") + "</button>")
    body.append(f'<section class="sample"><h2 data-name="z = {span}"><i>z</i> = {span}<span>{len(mine)} {"galaxy" if len(mine) == 1 else "galaxies"}</span></h2>')
    for r in mine:
        keys, inner = (fit_galaxy if fits else spectrum_galaxy)(r, a.folder)
        for k in keys: count[k] += 1
        body.append(f'<article class="galaxy" id="{r["targetid"]}" data-z="{r["z"]}" data-s="{s}" data-k="{" ".join(keys)}">{inner}</article>\n')
    body.append("</section>\n")

names = {"any": "Any oddity", "none": "No oddity", **{str(i): cap(k).replace("alpha", "α") for i, k in enumerate(KINDS)}}
kind = (f'<select id="kind" aria-label="Kind of oddity"><option value="">All ({len(recs)})</option>'
        + "".join(f'<option value="{k}">{html.escape(names[k])} ({n})</option>' for k, n in count.items() if n) + "</select>") if fits else ""
tabs = ('<div class="tabs">' + "".join(f'<button value="{x}" aria-label="{l}">{s}</button>' for x, (s, l) in PANELS.items()) + "</div>") if fits else ""
page = f'''<!doctype html>
<html lang="en-GB"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{title}</title><link rel="icon" href="data:,"><style>
{(HERE / "page.css").read_text()}</style></head><body class="{a.page}">
<h1 class="sr">{title}</h1>
<nav class="plate" aria-label="Galaxies"><div class="controls">{kind}
<div class="find"><input id="find" type="text" role="combobox" aria-label="Find a galaxy by ID or z" aria-controls="list" aria-expanded="false" aria-autocomplete="list" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" enterkeyhint="go"><ul id="list" role="listbox" aria-label="Galaxies" hidden></ul></div></div>
<div class="strip"><i aria-hidden="true">z</i><div class="groups">{"".join(jumps)}</div><div class="lines" aria-hidden="true"><svg></svg><output hidden></output></div></div></nav>
<main>{"".join(body)}</main>
<dialog aria-labelledby="who"><div class="bar"><p id="who">&nbsp;<span><i>z</i> = </span></p>{tabs}
<div class="acts"><div class="step"><button id="prev">Previous</button><button id="next">Next</button></div><button id="close">Close</button></div></div><div class="stage" tabindex="-1"><img alt="" draggable="false"></div></dialog>
<script>
{(HERE / "page.js").read_text()}</script></body></html>
'''
a.out.write_text(page, encoding="utf-8")
print(f"{a.out}: {len(recs)} galaxies, {a.out.stat().st_size / 1e6:.1f} MB")
