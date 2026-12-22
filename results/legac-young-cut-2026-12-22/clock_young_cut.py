"""LEGA-C clock (mass weighted, cosmology independent bins) without galaxies that formed many stars in the last 1 Gyr.

    ceridwen/.venv/bin/python results/legac-young-cut-2026-12-22/clock_young_cut.py

Young fraction: posterior median of the mass fraction formed in the last 1 Gyr before observation.
Clock, error and paired differences as in results/legac-199-2026-12-21/clock.py (same seed and resamples).
M11_245325 is left out: its fit failed (one bad pixel, NaN predictions).
"""
import csv
import sys
from pathlib import Path

import h5py
import numpy as np
from astropy.cosmology import Planck18

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "external/sedpy_jax")]
from clock_report import DRAWS, SEED, clock, slope  # noqa: E402

RUNS = [ROOT / "results/legac-dr3-cn-free-age15-2026-11-29", ROOT / "results/legac-199-2026-12-21"]
FAILED = {"M11_245325"}
young = {}
for run in RUNS:
    for path in run.glob("**/ceridwen_derived_outputs.h5"):
        with h5py.File(path) as f:
            edges, mass = f["sfh/lookback_time_gyr"][:], f["sfh/mass_fraction_draws"][:]
        formed = np.concatenate([np.zeros((len(mass), 1)), np.cumsum(mass, 1)], 1)
        young[path.parent.name.split("-", 1)[1]] = np.median([np.interp(1.0, edges, m) for m in formed])
rows = []
for run in RUNS:
    with (run / "ages.csv").open() as handle:
        rows += [r for r in csv.DictReader(handle) if r["valid"] == "True" and r["target"] not in FAILED]
name = np.array([r["target"] for r in rows])
assert len(set(name)) == len(name)
z = np.array([float(r["z"]) for r in rows])
age = np.array([float(r["age_gyr_q50"]) for r in rows])
fraction = np.array([young[n] for n in name])
universe = Planck18.age(z).value
cuts = {"no cut": np.ones(len(rows), bool), **{f"young fraction < {t:.0%}": fraction < t for t in (0.20, 0.10, 0.05)}}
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
    d = np.array(draws[k]) - np.array(draws["no cut"])
    out.append({"sample": k, "n": int(keep.sum()), "removed": int((~keep).sum()), "clock": f"{s['slope']:.3f}",
                "error": f"{s['se']:.3f}", "minus_no_cut": f"{s['slope'] - full:+.3f}",
                "minus_no_cut_error": f"{d.std():.3f}", "median_age_gyr": f"{np.median(age[keep]):.2f}",
                "scatter_gyr": f"{np.std(age[keep] - np.polyval(np.polyfit(universe[keep], age[keep], 1), universe[keep])):.2f}"})
for path, table in ((HERE / "clock.csv", out),
                    (HERE / "young.csv", [{"target": n, "z": f"{a:.5f}", "age_gyr": f"{b:.3f}", "young_fraction_1gyr": f"{c:.4f}"}
                                          for n, a, b, c in zip(name, z, age, fraction)])):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(table[0]))
        writer.writeheader()
        writer.writerows(table)
for r in out:
    print(r)
q = np.quantile(z, [0, 1 / 3, 2 / 3, 1])
third = np.clip(np.searchsorted(q, z, side="right") - 1, 0, 2)
for t in (0.20, 0.10, 0.05):
    print(t, "removed per redshift third", [int(((fraction >= t) & (third == b)).sum()) for b in range(3)], q.round(3))
