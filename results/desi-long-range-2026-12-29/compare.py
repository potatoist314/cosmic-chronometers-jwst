"""The same DESI galaxies fitted over 3520-5345 A (short) and 3604-7079 A rest (long): ages, clock slope, other parameters.

    ceridwen/.venv/bin/python results/desi-long-range-2026-12-29/compare.py

Reads review/long/galaxies.csv and review/both/galaxies.csv (scripts/review_fits.py), ../desi-full-2026-12-26/ages.csv and, for
SDSS, ../fit-review-2026-12-24/sdss/galaxies.csv. Ages: posterior median of the mass weighted age, cosmology independent bins.
Slope: least squares of age against the Planck18 age of the Universe. Errors: 10,000 resamples of galaxies, near and far
separately, each galaxy with both of its ages, seed 20261229. Writes pairs.csv, changes.csv and slopes.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent
NAMES = ["age", "age_q16", "age_q84", "logzsol", "logzsol_q16", "logzsol_q84", "afe", "cfe", "nfe", "diffuse_tau_noll", "diffuse_delta", "dust_ratio", "logmass",
         "sigma_smooth", "log_f_calib", "spec_chi2", "phot_chi2", "share_1gyr", "share_2gyr", "share_oldest", "pixels"]
number = lambda t: t.astype(str).str.split("-").str[0].astype("int64")  # noqa: E731

short = pd.read_csv(RESULTS / "desi-full-2026-12-26/ages.csv")
targets = pd.read_csv(HERE / "targets.csv")[["targetid", "group"]]
rng = np.random.default_rng(20261229)


def pairs(name):
    long = pd.read_csv(HERE / f"review/{name}/galaxies.csv")
    long["targetid"] = number(long.target)
    d = short[["targetid", "z", "universe", "sigma", "snr_wide", *NAMES]].merge(long[["targetid", *NAMES]], on="targetid", suffixes=("_short", "_long"), validate="1:1")
    for s in ("short", "long"):
        d[f"error_{s}"] = (d[f"age_q84_{s}"] - d[f"age_q16_{s}"]) / 2
    return d


def slope(x, y):
    x = x - x.mean(-1, keepdims=True)
    return (x * y).sum(-1) / (x ** 2).sum(-1)


d = pairs("long").merge(targets, on="targetid", validate="1:1").sort_values("z")
d.round(4).to_csv(HERE / "pairs.csv", index=False)
print("galaxies", d.group.value_counts().to_dict())
draw = {g: rng.integers(0, (d.group == g).sum(), (10000, (d.group == g).sum())) for g in ("near", "far")}
rows = []
for g in ("near", "far"):
    s = d[d.group == g]
    for n in ("age", "error", *[k for k in NAMES if not k.startswith(("age", "logzsol_", "pixels"))]):
        a, b = s[f"{n}_short"].to_numpy(), s[f"{n}_long"].to_numpy()
        rows.append((g, n, len(s), np.median(a), np.median(b), (b - a).mean(), (b - a)[draw[g]].mean(1).std(), np.median(b - a), (b - a).std(ddof=1), int((b > a).sum())))
changes = pd.DataFrame(rows, columns=["group", "quantity", "n", "median_short", "median_long", "mean_change", "error", "median_change", "scatter", "n_higher"]).round(3)
changes.to_csv(HERE / "changes.csv", index=False)
print(changes.to_string())
near, far = d[d.group == "near"], d[d.group == "far"]
join = lambda k: (np.r_[near[k], far[k]], np.c_[near[k].to_numpy()[draw["near"]], far[k].to_numpy()[draw["far"]]])  # noqa: E731
(x, xb), rows, held = join("universe"), [], {}
for s in ("short", "long"):
    y, yb = join(f"age_{s}")
    held[s] = slope(x, y), slope(xb, yb)
    rows.append((s, held[s][0], held[s][1].std()))
rows.append(("long - short", held["long"][0] - held["short"][0], (held["long"][1] - held["short"][1]).std()))
slopes = pd.DataFrame(rows, columns=["range", "slope", "error"]).round(3)
slopes.to_csv(HERE / "slopes.csv", index=False)
print(slopes.to_string())

sdss = pd.read_csv(RESULTS / "fit-review-2026-12-24/sdss/galaxies.csv")
for low, high in ((.05, .10), (.27, .38)):
    ours = d[(d.z >= low) & (d.z < high) & d.sigma.between(250, 300)]
    theirs = sdss[(sdss.z >= low) & (sdss.z < high) & sdss.sigma_catalogue.between(250, 300)]
    print(f"dispersion 250-300 km/s, z {low}-{high}: DESI {len(ours)}, short {ours.age_short.median():.1f}, long {ours.age_long.median():.1f} Gyr; "
          f"SDSS {len(theirs)}, {theirs.age.median():.1f} Gyr (z {theirs.z.median():.2f})")

both = pairs("both")
sample = pd.read_csv(RESULTS / "sdss-500-prep-2026-11-26/sample.csv")[["target", "objid"]]
sky = pd.read_csv(RESULTS.parent / "data/raw/desi_dr1/photometry/sdss.csv")[["targetid", "objID"]]
sdss["plate"] = sdss.target.str.split("-", n=1).str[1]
keep = ["age", "age_q16", "age_q84", "logzsol", "afe", "cfe", "nfe", "diffuse_tau_noll", "logmass", "sigma_catalogue", "sn"]
both = both.merge(sky, on="targetid").merge(sample, left_on="objID", right_on="objid").merge(sdss[["plate", *keep]].add_suffix("_sdss"), left_on="target", right_on="plate_sdss")
both.round(4).to_csv(HERE / "both.csv", index=False)
print(both[["targetid", "z", "sigma", "sigma_catalogue_sdss", "age_short", "age_long", "age_sdss", "logzsol_long", "logzsol_sdss", "afe_long", "afe_sdss", "diffuse_tau_noll_long", "diffuse_tau_noll_sdss"]].round(2).to_string())
