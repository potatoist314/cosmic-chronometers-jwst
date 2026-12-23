"""LEGA-C clock with the 74 bad-data refits in place of the old fits, and the age change of each refit.

    ceridwen/.venv/bin/python results/legac-bad-data-prep-2026-12-22/clock_refit.py

Writes ages.csv (old and new fit of each refitted galaxy, largest age change first), clock.csv, and
ages_546.csv (mass weighted age of every galaxy with the old and the new fits, and the samples it is in).
Clock and error: scripts/clock_report.clock, as in results/legac-199-2026-12-21/clock.py (seed 20261213, 10,000 resamples).
Paired change: each resample is drawn from the 546, and the old and the new fits are both evaluated on it.
Young fraction: posterior median of the mass fraction formed in the last 1 Gyr, as in results/legac-young-cut-2026-12-22.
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
from experiment import validate_result  # noqa: E402
from per_galaxy_diagnostics import formation_lookback_times  # noqa: E402

RUNS = [ROOT / "results/legac-dr3-cn-free-age15-2026-11-29", ROOT / "results/legac-199-2026-12-21"]


def read(path):
    with path.open() as handle:
        return list(csv.DictReader(handle))


def write(path, rows):
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def folders(run):
    return {p.parent.name.split("-", 1)[1]: p.parent for p in run.glob("**/ceridwen_derived_outputs.h5")}


def measure(folder):
    """Mass weighted age and t90 (16, 50, 84 %), young fraction, and whether every prediction is finite."""
    with h5py.File(folder / "ceridwen_derived_outputs.h5") as f:
        s = f["summary"]
        age = {p.decode(): (float(a), float(b), float(c)) for p, a, b, c in
               zip(s["parameter"][:], s["q16"][:], s["q50"][:], s["q84"][:])}["mass-weighted age [Gyr]"]
        edges, mass = f["sfh/lookback_time_gyr"][:], f["sfh/mass_fraction_draws"][:]
        finite = all(np.isfinite(f[g]["posterior_q50"][:][f[g]["mask"][:].astype(bool)]).all() for g in ("spectrum", "photometry"))
    formed = np.concatenate([np.zeros((len(mass), 1)), np.cumsum(mass, 1)], 1)
    t90 = np.quantile(formation_lookback_times(edges, mass, levels=(0.9,))[0.9], (0.16, 0.5, 0.84))
    return age, t90, float(np.median([np.interp(1.0, edges, m) for m in formed])), finite


refit = {r["target"]: r for r in read(HERE / "refit_list.csv")}
stored = {name: folder for run in RUNS for name, folder in folders(run).items()}
new_folder = folders(HERE)
rows = [r for run in RUNS for r in read(run / "ages.csv") if r["valid"] == "True"]
name = np.array([r["target"] for r in rows])
assert len(set(name)) == len(name) == 546
z = np.array([float(r["z"]) for r in rows])
universe = Planck18.age(z).value
age = {"old": np.array([float(r["age_gyr_q50"]) for r in rows])}
young = {"old": np.array([measure(stored[n])[2] for n in name])}
use = {"old": name != "M11_245325", "new": np.ones(len(name), bool)}
age["new"], young["new"] = age["old"].copy(), young["old"].copy()
table = []
for i, n in enumerate(name):
    if n not in refit:
        continue
    if n not in new_folder:
        print("no new fit:", n)
        continue
    old, new = measure(stored[n]), measure(new_folder[n])
    try:
        validate_result(new_folder[n])
        passed = new[3]
    except Exception as error:  # noqa: BLE001
        passed = False
        print(n, type(error).__name__, error)
    use["new"][i] = passed
    age["new"][i], young["new"][i] = new[0][1], new[2]
    row = {"target": n, "z": f"{z[i]:.5f}", "sn": refit[n]["sn"], "pixels_removed": refit[n]["pixels_removed"],
           "bands_removed": refit[n]["bands_removed"], "new_fit_passes": passed,
           "age_change_gyr": f"{new[0][1] - old[0][1]:+.3f}"}
    for label, m in (("old", old), ("new", new)):
        for what, values in (("age_gyr", m[0]), ("t90_gyr", m[1])):
            row.update({f"{label}_{what}_{q}": f"{v:.3f}" for q, v in zip(("q16", "q50", "q84"), values)})
        row[f"{label}_young_fraction_1gyr"] = f"{m[2]:.4f}"
    table.append(row)
if table:
    write(HERE / "ages.csv", sorted(table, key=lambda r: -abs(float(r["age_change_gyr"]))))

current = np.arange(len(name)) < sum(r["valid"] == "True" for r in read(RUNS[0] / "ages.csv"))
# As stored: the failed old fit of M11_245325 is in the clock of all 546, and out of the young cut.
every = {"old": np.ones(len(name), bool), "new": use["new"]}
cuts = {"current 347": {k: current & every[k] for k in age}, "all 546": every,
        "under 10 % of mass formed in the last 1 Gyr": {k: use[k] & (young[k] < 0.10) for k in age}}
write(HERE / "ages_546.csv", [{"target": n, "z": f"{z[i]:.5f}", "planck18_age_gyr": f"{universe[i]:.4f}", "refitted": n in refit,
                              "old_age_gyr": f"{age['old'][i]:.4f}", "new_age_gyr": f"{age['new'][i]:.4f}",
                              **{f"{v}_in_{k}": bool(keep[v][i]) for k, keep in zip(("347", "546", "young_cut"), cuts.values()) for v in age}}
                             for i, n in enumerate(name)])
rng = np.random.default_rng(SEED)
draws = {k: [] for k in cuts}
for _ in range(DRAWS):
    i = rng.integers(len(name), size=len(name))
    for k, keep in cuts.items():
        a, b = i[keep["old"][i]], i[keep["new"][i]]
        draws[k].append(slope(universe[b], age["new"][b]) - slope(universe[a], age["old"][a]))
out = []
for k, keep in cuts.items():
    s = {v: clock(z[keep[v]], age[v][keep[v]], universe[keep[v]], include_curve=False) for v in age}
    out.append({"sample": k, "n_old": int(keep["old"].sum()), "n_new": int(keep["new"].sum()),
                "refitted": int(np.isin(name[keep["new"]], list(refit)).sum()),
                "old": f"{s['old']['slope']:.3f}", "old_error": f"{s['old']['se']:.3f}",
                "new": f"{s['new']['slope']:.3f}", "new_error": f"{s['new']['se']:.3f}",
                "change": f"{s['new']['slope'] - s['old']['slope']:+.3f}", "change_error": f"{np.std(draws[k]):.3f}",
                "entered": " ".join(name[keep["new"] & ~keep["old"]]), "left": " ".join(name[keep["old"] & ~keep["new"]])})
write(HERE / "clock.csv", out)
for r in out:
    print(r)
