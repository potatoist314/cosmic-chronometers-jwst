"""Draws index.html, the coverage diagrams, from coverage.json.

    python3 page.py

Every count comes from coverage.json. Only SUGGESTED, the fits proposed but not decided, is written by hand.
"""
import json
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = json.loads((HERE / "coverage.json").read_text())
SETS, MAIN, TOTALS, ROWS = DATA["sets"], DATA["main"], DATA["totals"], DATA["rows"]
SURVEYS = ["LEGA-C", "SDSS", "GAMA", "DESI", "JWST"]
COLUMNS = [("free", "Bins that need no cosmology"), ("planck", "Planck or other bins"), ("burst", "One burst")]
AXIS = (3500, 7100)
COMMON = "[4074.5, 4666.1]"  # the range that four of the five surveys share
NA_D = 5890  # Å; a range that ends below it never reaches Na D

# Suggested, not decided: (group, survey, range) -> [(number, what it is)]
SUGGESTED = {
    ("real", "DESI", "[3604.0, 7079.3]"): [("5", "with the SDSS settings")],
    ("real", "SDSS", "[3604.0, 7079.3]"): [("?", "no u band")],
    ("real", "LEGA-C", COMMON): [("40", "equal noise"), ("20", "redshift of the absorption lines")],
    ("simulated", "LEGA-C", COMMON): [("72", "main settings")],
}


def whole(x):
    return str(int(x + 0.5))


def span(lo, hi):
    return f"{whole(lo)}–<wbr>{whole(hi)}"


def words(tag):
    for a, b in (("C, N ", "C and N "), ("H0 = ", "H₀\u00a0=\u00a0"), ("Na D", "Na\u00a0D"), (" Gyr", "\u00a0Gyr"), ("1 dex", "1\u00a0dex")):
        tag = tag.replace(a, b)
    return tag


def bar(lo, hi, reach=None):
    at = lambda x: 100 * (x - AXIS[0]) / (AXIS[1] - AXIS[0])
    thin = f'<i class="reach" style="left:{at(hi):.1f}%;width:{at(reach) - at(hi):.1f}%"></i>' if reach else ""
    return f'<span class="track" aria-hidden="true">{thin}<i style="left:{at(lo):.1f}%;width:{at(hi) - at(lo):.1f}%"></i></span>'


def box(kind, number, tag="", share=1.0, sets=(), part=0):
    """One box with its tag. `part` is the number set up, where many of them never ran. `sets` are the places in coverage.json of the sets it draws, for the check at the end."""
    drawn = f' data-sets="{" ".join(map(str, sets))}"' if sets else ""
    fill = f' style="--f:{100 * min(share, 1):.1f}%"' if sets else ""
    number = f"<span>{number}<em> of {part}</em></span>" if part else number
    label = f'<span class="tag">{escape(tag)}</span>' if tag else ""
    return f'<li class="{kind}{" part" if part else ""}"{drawn}><span class="box"{fill}>{number}</span>{label}</li>'


# ---- 1. Main fit of each survey

def floor(m):
    low = m["priors"]["log_f_calib"].split("np.log(")[1].split(")")[0]
    return f"{100 * float(low):g} %"


def order_cell(m):
    used = m["order"][0][0]
    rule, n = max(m["rule"], key=lambda r: r[1])
    mostly = "" if n >= 0.95 * m["galaxies"] else "mostly "
    text = f"{used}<small>rule gives {mostly}{rule}</small>"
    return f'<span class="warn">{text}</span>' if used != rule else text


def sodium(m):
    return "masked" if "NaD" in m["settings"]["masked_absorption_features"] else "outside" if m["rest_median"][1] < NA_D else "fitted"


def few(lo, hi, form="{}"):
    return form.format(lo) if lo == hi else f"{form.format(lo)}–<wbr>{form.format(hi)}"


SETTINGS = [
    ("Galaxies", lambda m: f'<ul class="sets">{box("main", m["galaxies"], sets=("main",))}</ul>'),
    ("Redshift", lambda m: few(*m["z"], "{:.2f}")),
    ("Fitted rest range, Å", lambda m: f'{span(*m["settings"]["rest_range"])}{bar(*m["settings"]["rest_range"])}'),
    ("Polynomial order<small>rule: range / 100 Å</small>", order_cell),
    ("Oldest bin ends at", lambda m: f'{m["settings"]["sfh_grid_age"]:g} Gyr'),
    ("Noise floor from", floor),
    ("Sampler steps", lambda m: few(m["steps"][0], m["steps"][-1])),
    ("Photo&shy;metric bands", lambda m: few(*m["bands"])),
    ("Na D", sodium),
    ("Bad-data mask", lambda m: "on" if m["settings"].get("mask_bad_data") else "off"),
]


def settings_grid():
    row = lambda head, cells: '<div role="row">' + head + "".join(cells) + "</div>"
    out = [row('<div role="columnheader">Survey</div>', [f'<div role="columnheader">{name}</div>' for name, _ in SETTINGS])]
    for s in SURVEYS:
        out.append(row(f'<div role="rowheader">{s}</div>', [f'<div role="cell">{cell(MAIN[s])}</div>' for _, cell in SETTINGS]))
    return '<div class="settings" role="table" aria-label="Main fit of each survey">' + "".join(out) + "</div>"


def shared():
    """The settings line under the grid, each part checked against all five main fits."""
    same = lambda get: len({json.dumps(get(MAIN[s])) for s in SURVEYS}) == 1
    get = lambda key: lambda m: m["settings"][key]
    assert all(same(get(k)) for k in ("sfh_nbins", "abundance_response", "emission_lines", "emission_line_marginalisation"))
    assert same(lambda m: {k: v for k, v in m["priors"].items() if k != "log_f_calib"}) and same(lambda m: m["live"])
    m = MAIN[SURVEYS[0]]
    assert m["settings"]["abundance_response"] and m["settings"]["emission_line_marginalisation"]
    return (f'The same in all five: {m["settings"]["sfh_nbins"]} age bins, C and N free, calcium lines masked, emission-line fluxes free, '
            f'the same priors on history, metals and dust, {m["live"][0]} live points.')


# ---- 2 and 3. One grid of sets

def tag_of(i, cell):
    """What a set changes. The bins of a Planck or other set are always named, and so are free C and N beside fixed C and N."""
    s, tag = SETS[i], SETS[i]["tag"]
    if s["column"] in ("planck", "other"):
        if not tag and any(SETS[j]["tag"] == "C, N fixed" and SETS[j]["column"] == s["column"] for j in cell):
            tag = "C, N free"
        if s["column"] == "planck":
            tag = ", ".join(filter(None, ["Planck", tag]))
        elif "H0" not in tag and "bins to" not in tag:  # a simulated set: its bins are those of the real set of the same run
            folder = lambda x: {run.split(":")[0] for run in x["runs"]}
            real = next(r for r in SETS if r["group"] == "real" and r["column"] == "other" and r["range"] == s["range"] and folder(r) & folder(s))
            tag = ", ".join(filter(None, [tag.replace("C, N free", ""), next(t for t in real["tag"].split(", ") if t.startswith("bins to"))]))
    return words(tag)


def draw(i, cell):
    s = SETS[i]
    simulated = s["group"] == "simulated"
    kind, tag = s["kind"], tag_of(i, cell)
    if simulated and kind == "test" and (s["column"] in ("planck", "other") or "C, N fixed" in s["tag"]):
        kind = "old"  # the settings that are grey for real galaxies
    if kind == "main":
        tag = ", ".join(filter(None, ["Main fit", tag]))
    number = s["spectra"] if simulated else s["galaxies"]
    share = 1 if simulated else number / MAIN[s["survey"]]["galaxies"]
    return box(kind, number, tag, share, (i,), number + s["unfinished"] if s["unfinished"] > 1 else 0)


def by_size(i):
    s = SETS[i]
    return s["kind"] != "main", -s["galaxies"] - s["unfinished"] / 1000, s["tag"]


def note(members, rule):
    """Amber words when the polynomial order is not the one the range asks for."""
    low, mid, high = rule
    off = {o for i in members for o in SETS[i]["order"] if o != mid and "order" not in SETS[i]["tag"]}
    if not off:
        return ""
    used = " and ".join(map(str, sorted(off)))
    if any(SETS[i]["kind"] == "main" and SETS[i]["order"] == [mid] for i in members):
        return f'<span class="warn">order {used} except the main fit</span>'
    return f'<span class="warn">order {used}, rule gives {low if low == high else f"{low} to {high}"}</span>'


def grid_row(head, cells):
    tds = "".join(f'<td data-label="{name}">{cells[key]}</td>' if cells[key] else "<td></td>" for key, name in COLUMNS)
    return f'<tr><th scope="row">{head}</th>{tds}</tr>'


def range_row(group, survey, key, name=""):
    members = [i for i, s in enumerate(SETS) if (s["group"], s["survey"], s["range"]) == (group, survey, key)]
    row = ROWS.get(f"{group}|{survey}|{key}")
    if key == "whole":
        title = "Whole spectrum"
        extra = f'<small>{span(row["low"], row["high"])} Å, {whole(row["max"])} at most</small>{bar(row["low"], row["high"], row["max"])}'
    else:
        title, extra = f"{span(*json.loads(key))} Å", bar(*json.loads(key))
    head = (f'<b>{name}</b><span>{title}</span>' if name else f"<b>{title}</b>") + extra + (note(members, row["rule"]) if members else "")
    cells = {}
    for column, _ in COLUMNS:
        cell = sorted((i for i in members if (SETS[i]["column"] if SETS[i]["column"] != "other" else "planck") == column), key=by_size)
        items = [draw(i, cell) for i in cell]
        if column == "free":
            items += [box("idea", n, tag) for n, tag in SUGGESTED.get((group, survey, key), [])]
        if not items and column != "planck":
            items = ['<li class="none"><span class="box">not run</span></li>']
        cells[column] = f'<ul class="sets">{"".join(items)}</ul>' if items else ""
    return grid_row(head, cells)


def ranges(group, survey):
    """Ranges of a survey: the main fit's first, then by how far their width is from it."""
    found = {s["range"] for s in SETS if s["group"] == group and s["survey"] == survey}
    target = json.dumps(MAIN[survey]["settings"]["rest_range"])
    width = lambda k: (lambda r: r[1] - r[0])(json.loads(k) if k != "whole" else (ROWS[f"{group}|{survey}|whole"]["low"], ROWS[f"{group}|{survey}|whole"]["high"]))
    return sorted(found, key=lambda k: abs(width(k) - width(target)))


def table(rows, label):
    axis = f'<span class="axis"><span>{AXIS[0]}</span><span>{AXIS[1]} Å</span></span>'
    heads = "".join(f'<th scope="col">{name}</th>' for _, name in COLUMNS)
    return f'<table class="grid" aria-label="{label}"><thead><tr><th scope="col">Fitted rest wavelength{axis}</th>{heads}</tr></thead><tbody>{"".join(rows)}</tbody></table>'


def real_blocks():
    out = []
    for letter, s in zip("ABCDE", SURVEYS):
        keys = ranges("real", s)
        if COMMON not in keys:
            keys.append(COMMON)
        out.append(f'<h3>{letter}. {s}: {TOTALS[s]["fits"]:,} fits of {TOTALS[s]["galaxies"]:,} galaxies</h3>'
                   + ('<p>The rows below the first were run before the choice of COSMOS2020. They mix the two catalogues: of the 347 galaxies, 184 have COSMOS2025 photometry and 163 have COSMOS2020.</p>' if s == "LEGA-C" else "")
                   + table([range_row("real", s, k) for k in keys], f"Fits of real {s} galaxies"))
    return "".join(out)


def older_simulated():
    """LEGA-C DR2 in two boxes. Its sets share spectra, so these boxes count fits."""
    members = [i for i, s in enumerate(SETS) if s["group"] == "simulated" and s["survey"] == "LEGA-C DR2"]
    assert all(SETS[i]["column"] == "planck" for i in members)
    fixed = [i for i in members if "C, N fixed" in SETS[i]["tag"]]
    items = [box("old", sum(SETS[i]["fits"] for i in part), f"fits, Planck, C and N {state}", 1, part)
             for state, part in (("fixed", fixed), ("free", [i for i in members if i not in fixed]))]
    return grid_row("<b>LEGA-C DR2, older</b><span>Several ranges</span>", {"free": "", "planck": f'<ul class="sets">{"".join(items)}</ul>', "burst": ""})


def simulated_block():
    rows = []
    for s in SURVEYS:
        for k in ranges("simulated", s) or [json.dumps(MAIN[s]["settings"]["rest_range"])]:
            rows.append(range_row("simulated", s, k, s))
    return table(rows + [older_simulated()], "Fits of simulated galaxies")


# ---- Page

fits = {g: sum(s["fits"] for s in SETS if s["group"] == g) for g in ("real", "simulated", "older", "software")}
software = fits["software"] + sum(DATA["no_manifest"].values())
assert fits["real"] == sum(t["fits"] for t in TOTALS.values())
assert fits["real"] + fits["simulated"] + fits["older"] + software == DATA["stored"]
assert {s["survey"] for s in SETS if s["group"] == "older"} == {"LEGA-C DR2", "MaNGA", "VANDELS"}

TITLE = f'Ceridwen fits: {len(SURVEYS)} surveys, {fits["real"]:,} fits of real galaxies, {fits["simulated"]:,} of simulated ones'
partial = next(s for s in SETS if s["group"] == "real" and s["unfinished"] > 1 and s["galaxies"] and s["survey"] == "JWST")


def example(kind, tag):
    """A legend box: the real set of this kind that fills closest to half a box."""
    s = min((s for s in SETS if s["group"] == "real" and s["kind"] == kind),
            key=lambda s: abs(s["galaxies"] / MAIN[s["survey"]]["galaxies"] - 0.5))
    return box(kind, s["galaxies"], tag, s["galaxies"] / MAIN[s["survey"]]["galaxies"], ("legend",))


CSS = """
:root { color-scheme: dark; --card: #191919; --page: #141414; --ink: #efefef; --soft: #a5a5a1; --rule: #363535;
  --green: #73c364; --lilac: #7462b4; --lilac-low: #39344d; --grey: #6b6b68; --grey-low: #343433; --blue: #79a9eb; --amber: #e0a63e; }
* { box-sizing: border-box; }
body { margin: 0; padding: 24px; background: var(--page); color: var(--ink);
  font: 14px/1.4 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; font-variant-numeric: tabular-nums; -webkit-text-size-adjust: 100%; }
main { max-width: 1240px; margin: 0 auto; padding: 24px 26px 26px; background: var(--card); border: 1px solid var(--rule); border-radius: 14px; }
h1 { margin: 0 0 6px; font-size: 20px; line-height: 1.3; text-wrap: balance; }
h2 { margin: 44px 0 10px; font-size: 18px; line-height: 1.3; }
h3 { margin: 26px 0 8px; font-size: 15px; line-height: 1.35; }
h2 + h3 { margin-top: 0; }
p { margin: 0; color: var(--soft); max-width: 130ch; text-wrap: pretty; }
small { display: block; font-size: 12px; font-weight: 400; color: var(--soft); }
.warn, .warn small { color: var(--amber); }
ul { list-style: none; margin: 0; padding: 0; }

.sets { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(205px, 100%), 1fr)); gap: 7px 14px; }
li { display: flex; align-items: center; gap: 8px; min-width: 0; }
li.main { grid-column: 1 / -1; }
.tag { font-size: 13px; line-height: 1.25; color: #cfcfcb; }
.main .tag { font-size: 14px; font-weight: 650; color: var(--ink); }
.box { flex: none; display: grid; place-items: center; width: 62px; height: 28px; border-radius: 5px;
  font-size: 13px; line-height: 1; white-space: nowrap; color: #fff;
  background: linear-gradient(90deg, var(--full) var(--f), var(--low) var(--f)); }
.main .box { height: 34px; font-size: 15px; font-weight: 650; background: var(--green); color: #121212; }
.test { --full: var(--lilac); --low: var(--lilac-low); }
.old { --full: var(--grey); --low: var(--grey-low); }
.part em { font-style: normal; color: #f0b94f; }
.part .box { box-shadow: 0 0 0 1.5px var(--amber); }
.idea .box { border: 2px dashed var(--blue); color: var(--blue); background: none; }
.none .box { border: 1px dashed #5c5c59; color: #92928e; background: none; font-size: 12px; }

.legend { display: flex; flex-wrap: wrap; gap: 8px 22px; margin-top: 14px; }
.legend .tag, .legend .main .tag { font-size: 13px; font-weight: 400; color: var(--soft); }
.legend .main .box { height: 28px; font-size: 13px; }

.track { position: relative; display: block; height: 5px; margin: 6px 0 4px; border-radius: 2px; background: #2f2f2e; }
.track i { position: absolute; top: 0; height: 5px; border-radius: 2px; background: #d6d6d1; }
.track i.reach { top: 2px; height: 1px; background: #a5a5a1; }
.axis { display: flex; justify-content: space-between; font-size: 12px; }

.settings { display: grid; gap: 1px; background: var(--rule); border: 1px solid var(--rule); margin-bottom: 10px;
  grid-template-columns: 78px 86px 98px minmax(140px, 1.4fr) minmax(146px, 1fr) repeat(6, minmax(70px, .7fr)); }
.settings [role=row] { display: contents; }
.settings [role=row] > div { background: var(--card); padding: 9px 11px; display: flex; flex-direction: column; justify-content: center; min-width: 0; }
.settings [role=columnheader] { color: var(--soft); font-size: 13px; line-height: 1.3; }
.settings [role=rowheader] { font-weight: 650; white-space: nowrap; }
.settings .sets { display: block; }

.grid { width: 100%; border-collapse: collapse; table-layout: fixed; }
.grid th, .grid td { border: 1px solid var(--rule); padding: 11px 12px; text-align: left; vertical-align: top; }
.grid thead th { padding: 8px 12px; color: var(--soft); font-weight: 400; font-size: 13px; }
.grid thead th:nth-child(1) { width: 206px; }
.grid thead th:nth-child(3) { width: 250px; }
.grid thead th:nth-child(4) { width: 190px; }
.grid tbody th { font-weight: 400; }
.grid tbody th b { display: block; font-weight: 650; }
.grid tbody th .warn { display: block; font-size: 13px; line-height: 1.3; }
.last { margin-top: 26px; }

@media (max-width: 1040px) {
  body { padding: 0; }
  main { border: 0; border-radius: 0; padding: 18px 14px 28px; }
  .legend { display: grid; gap: 7px; }
  .settings { grid-template-columns: 76px repeat(5, minmax(0, 1fr)); grid-template-rows: repeat(11, auto); grid-auto-flow: column; }
  .settings [role=row] > div { padding: 7px 4px 7px 5px; font-size: 12.5px; line-height: 1.3; }
  .settings [role=row] > [role=columnheader] { font-size: 12px; }
  .settings small { font-size: 11px; line-height: 1.25; }
  .settings .main .box { width: 100%; max-width: 62px; height: 26px; font-size: 13px; }
  .grid, .grid tbody, .grid tr, .grid td, .grid tbody th { display: block; }
  .grid thead, .grid thead th:first-child { display: block; width: auto; }
  .grid thead th { display: none; border: 0; padding: 0; }
  .grid { border: 1px solid var(--rule); border-bottom: 0; }
  .grid thead tr { padding: 8px 12px 6px; }
  .grid tr { border-bottom: 1px solid var(--rule); padding: 11px 12px 13px; }
  .grid tbody th, .grid td { border: 0; padding: 0; }
  .grid td { margin-top: 11px; }
  .grid td:empty { display: none; }
  .grid td::before { content: attr(data-label); display: block; margin-bottom: 5px; font-size: 13px; color: var(--soft); }
  .grid td:has(.none) { display: flex; align-items: center; gap: 10px; }
  .grid td:has(.none)::before { margin: 0; }
  .grid td:has(.none) .sets { display: block; }
}
"""

HTML = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{TITLE}</title>
<style>{CSS}</style>
</head>
<body>
<main>
<h1>{TITLE}</h1>
<p>Each box is one set of fits. Its number counts galaxies, its fill is their share of the survey’s main sample, and the words beside it name the change. With no words, the row and column are the change. Filled means fitted, not that the fit is good.</p>
<ul class="legend">
{box("main", MAIN["LEGA-C"]["galaxies"], "main fit", sets=("legend",))}
{example("test", "test of a change")}
{example("old", "since ruled out: Planck bins, C and N fixed, LEGA‑C runs not on COSMOS2020 alone")}
{box("test", partial["galaxies"], "the rest set up, never run", partial["galaxies"] / MAIN["JWST"]["galaxies"], ("legend",), partial["galaxies"] + partial["unfinished"])}
{box("idea", 5, "suggested, not decided")}
</ul>

<h2>Main fit of each survey</h2>
{settings_grid()}
<p>{shared()}</p>

<h2>Real galaxies</h2>
{real_blocks()}

<h2>Simulated galaxies: {fits["simulated"]:,} fits</h2>
<p style="margin-bottom:10px">Here the number counts simulated spectra, and every box is full.</p>
{simulated_block()}

<p class="last">Not drawn: {fits["older"]:,} fits of older samples (LEGA-C DR2, MaNGA, VANDELS) and {software:,} software and early tests.
{fits["real"]:,} + {fits["simulated"]:,} + {fits["older"]:,} + {software:,} = {DATA["stored"]:,} stored fits.</p>
</main>
</body>
</html>
"""

drawn = [int(i) for part in HTML.split('data-sets="')[1:] for i in part.split('"')[0].split() if i.isdigit()]
assert sorted(drawn) == [i for i, s in enumerate(SETS) if s["group"] in ("real", "simulated")], "a set is missing or drawn twice"
(HERE / "index.html").write_text(HTML)
print(f"index.html: {len(drawn)} sets drawn once each, {sum(SETS[i]['fits'] for i in drawn):,} fits of {DATA['stored']:,} stored")
