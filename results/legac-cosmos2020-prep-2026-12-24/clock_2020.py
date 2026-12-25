"""LEGA-C clock with COSMOS2020 photometry for every galaxy that has it, and the paired change of the 234 refits.

    MPLBACKEND=Agg ceridwen/.venv/bin/python results/legac-cosmos2020-prep-2026-12-24/clock_2020.py < /dev/null

Age: posterior median of the mass weighted age (summary table of each fit). Young cut: under 10 % of the mass formed in
the last 1 Gyr. Errors: bootstrap over galaxies, 10,000 resamples, seed 20261213. Writes ages.csv and clock.csv.
"""
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "external/sedpy_jax")]
from experiment import validate_result  # noqa: E402

RUNS = [ROOT / "results/legac-dr3-cn-free-age15-2026-11-29", ROOT / "results/legac-199-2026-12-21",
        ROOT / "results/legac-bad-data-prep-2026-12-22"]


def folders(run):
    return {p.parent.name.split("-", 1)[1]: p.parent for p in run.glob("**/ceridwen_derived_outputs.h5")}


def measure(folder):
    """Age, share of the mass formed in the last 1 Gyr, photometry source, every prediction finite."""
    with h5py.File(folder / "ceridwen_derived_outputs.h5") as f:
        s = f["summary"]
        age = dict(zip([p.decode() for p in s["parameter"][:]], s["q50"][:]))["mass-weighted age [Gyr]"]
        edges, mass = f["sfh/lookback_time_gyr"][:], f["sfh/mass_fraction_draws"][:]
        finite = all(np.isfinite(f[g]["posterior_q50"][:][f[g]["mask"][:].astype(bool)]).all() for g in ("spectrum", "photometry"))
        source = str(f.attrs["photometry_source"])
    formed = np.concatenate([np.zeros((len(mass), 1)), np.cumsum(mass, 1)], 1)
    return float(age), float(np.median([np.interp(1.0, edges, m) for m in formed])), source, finite


stored = {}
for run in RUNS:
    stored |= folders(run)
new = folders(HERE)
d = pd.read_csv(RUNS[2] / "ages_546.csv").rename(columns=dict(planck18_age_gyr="universe"))
old = pd.DataFrame([measure(stored[t]) for t in d.target], columns=["old_age", "old_young", "old_source", "old_finite"])
d = pd.concat([d[["target", "z", "universe", "new_in_347", "new_in_young_cut"]], old], axis=1)
rows = {}
for t, folder in new.items():
    try:
        validate_result(folder)
        passed = True
    except Exception as error:  # noqa: BLE001
        passed = False
        print(t, type(error).__name__, error)
    rows[t] = (*measure(folder), passed)
d["refit"] = d.target.isin(rows)
for i, c in enumerate(("age20", "young20", "source20", "finite20", "passed20")):
    d[c] = [rows[t][i] if t in rows else None for t in d.target]
native = d.old_source.str.contains("2020")
d["on2020"] = native | d.refit
d["age"] = np.where(d.refit, d.age20, d.old_age).astype(float)
d["young"] = np.where(d.refit, d.young20, d.old_young).astype(float)
ok20 = d.on2020 & (d.young < .1) & (~d.refit | ((d.finite20 == True) & (d.passed20 == True)))  # noqa: E712
before = d.new_in_young_cut.astype(bool)
d.to_csv(HERE / "ages.csv", index=False)
print("refits", int(d.refit.sum()), "sources", d.source20.dropna().value_counts().to_dict(), "old cut check", int(((d.old_young < .1) != before).sum()))


def slopes(g, *columns, n=10000):
    """Slope and bootstrap error of each column, and of last minus first, on the same resamples."""
    x = g.universe.to_numpy()
    pick = np.random.default_rng(20261213).integers(0, len(g), (n, len(g)))
    tb = x[pick] - x[pick].mean(1, keepdims=True)
    y = [g[c].to_numpy(float) for c in columns]
    b = [(tb * v[pick]).sum(1) / (tb ** 2).sum(1) for v in y]
    out = [(np.polyfit(x, v, 1)[0], s.std()) for v, s in zip(y, b)]
    return out + ([(out[-1][0] - out[0][0], (b[-1] - b[0]).std())] if len(y) > 1 else [])


first = d.new_in_347.astype(bool)
out = []
for name, keep in {"all on COSMOS2020": ok20, "native COSMOS2020": ok20 & native, "refitted, COSMOS2020": ok20 & d.refit,
                   "all on COSMOS2020, first 347": ok20 & first, "all on COSMOS2020, added": ok20 & ~first,
                   "native, first 347": ok20 & native & first, "refitted, first 347": ok20 & d.refit & first,
                   "native, added": ok20 & native & ~first, "refitted, added": ok20 & d.refit & ~first}.items():
    out.append((name, int(keep.sum()), "age", *slopes(d[keep], "age")[0]))
for name, keep in {"paired, clock galaxies": d.refit & before, "paired, cut in both": d.refit & before & ok20,
                   "paired, first 347": d.refit & before & first, "paired, added": d.refit & before & ~first,
                   "paired, all refits": d.refit}.items():
    for label, s in zip(("COSMOS2025", "COSMOS2020", "D"), slopes(d[keep], "old_age", "age")):
        out.append((name, int(keep.sum()), label, *s))
s25 = before & d.old_source.str.contains("2025")
out.append(("all COSMOS2025", int(s25.sum()), "old", *slopes(d[s25], "old_age")[0]))
out.append(("same 466, mixed catalogues", int((before & d.on2020).sum()), "old", *slopes(d[before & d.on2020], "old_age")[0]))
t = pd.DataFrame(out, columns=["sample", "n", "photometry", "slope", "error"]).round(3)
t.to_csv(HERE / "clock.csv", index=False)
print(t.to_string())
c = (d.age - d.old_age)[d.refit]
print("age change median, 16, 84:", np.percentile(c, [50, 16, 84]).round(2), "in/out of cut", int((d.refit & before & ~ok20).sum()), int((d.refit & ~before & ok20).sum()))
