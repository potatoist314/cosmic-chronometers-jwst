"""clock.csv: mass weighted clock (cosmology independent bins) of the LEGA-C samples, with paired differences.

    ceridwen/.venv/bin/python results/legac-199-2026-12-21/clock.py

Each value and error: scripts/clock_report.clock, as in the paper (seed 20261213, 10,000 galaxy resamples).
Difference: every resample is drawn from the full sample and each cut is applied inside it.
"""
import csv
import sys
from pathlib import Path

import numpy as np
from astropy.cosmology import Planck18

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "external/sedpy_jax")]
from clock_report import DRAWS, SEED, clock, slope  # noqa: E402

PREP = ROOT / "results/legac-550-prep-2026-12-21"


def read(path):
    with path.open() as handle:
        return list(csv.DictReader(handle))


old = [r for r in read(ROOT / "results/legac-dr3-cn-free-age15-2026-11-29/ages.csv") if r["valid"] == "True"]
new = [r for r in read(HERE / "ages.csv") if r["valid"] == "True"]
rows = old + new
name = np.array([r["target"] for r in rows])
assert len(set(name)) == len(name)
z = np.array([float(r["z"]) for r in rows])
age = np.array([float(r["age_gyr_q50"]) for r in rows])
universe = Planck18.age(z).value
strong = {r["SPECT_ID"] for r in read(PREP / "labels.csv") if r["label"] == "clearly strong line"}
mask2 = {r["SPECT_ID"] for r in read(PREP / "mask2.csv")}
every = np.ones(len(rows), bool)
cuts = {
    "current": np.arange(len(rows)) < len(old),
    "all": every,
    "all without clearly strong lines": ~np.isin(name, list(strong)),
    "all without mask 2": ~np.isin(name, list(mask2)),
}
rng = np.random.default_rng(SEED)
draws = {k: [] for k in cuts}
for _ in range(DRAWS):
    i = rng.integers(len(rows), size=len(rows))
    for k, keep in cuts.items():
        j = i[keep[i]]
        draws[k].append(slope(universe[j], age[j]))
full = slope(universe, age)
out = []
for k, keep in cuts.items():
    s = clock(z[keep], age[keep], universe[keep], include_curve=False)
    d = np.array(draws[k]) - np.array(draws["all"])
    out.append({"sample": k, "n": int(keep.sum()), "removed_from_all": int((~keep).sum()),
                "clock": f"{s['slope']:.3f}", "error": f"{s['se']:.3f}",
                "minus_all": f"{s['slope'] - full:+.3f}", "minus_all_error": f"{d.std():.3f}"})
with (HERE / "clock.csv").open("w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=list(out[0]))
    writer.writeheader()
    writer.writerows(out)
for r in out:
    print(r)
