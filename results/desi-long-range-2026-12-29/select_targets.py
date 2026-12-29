"""Choose 30 near and 30 far galaxies of the 543 DESI fits for the refit over 3604-7079 A rest. No age is read.

    ceridwen/.venv/bin/python results/desi-long-range-2026-12-29/select_targets.py

A galaxy is eligible when its redshift is in one of the two groups and at least 95 % of its pixels in 3604-7079 A and in the
last 100 A (6979-7079 A) are usable: VALID in the processed file, ERROR > 0, outside the O2 A band mask.
Writes eligible.csv and targets.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from astropy.io import fits

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOW, HIGH, SEED, EACH = 3604.0, 7079.3, 20261229, 30
GROUPS = {"near": (.05, .10), "far": (.30, .38)}

fitted = pd.read_csv(ROOT / "results/desi-full-2026-12-26/ages.csv", usecols=["targetid"]).targetid
about = pd.read_csv(ROOT / "results/desi-full-2026-12-26/candidates.csv")
about = about[about.targetid.isin(fitted)][["targetid", "z", "sigma", "logm", "snr_wide", "pilot"]].sort_values("targetid")
rows = []
for g in about.itertuples():
    d = fits.getdata(ROOT / f"data/processed/desi_dr1/{g.targetid}.fits", "SPECTRUM")
    wave = np.asarray(d["WAVE"], float)
    rest = wave / (1 + g.z)
    good = np.asarray(d["VALID"], bool) & (d["ERROR"] > 0) & ~((wave > 7592.09) & (wave < 7662.11))
    inside, end = (rest >= LOW) & (rest <= HIGH), (rest >= HIGH - 100) & (rest <= HIGH)
    full = rest.min() <= LOW and rest.max() >= HIGH
    rows.append((full, good[inside].mean(), good[end].mean() if end.any() else 0.))
about[["covers", "usable", "usable_end"]] = rows
about["group"] = ""
for name, (low, high) in GROUPS.items():
    about.loc[(about.z >= low) & (about.z < high) & about.covers & (about.usable >= .95) & (about.usable_end >= .95), "group"] = name
about.to_csv(HERE / "eligible.csv", index=False)
rng = np.random.default_rng(SEED)
chosen = pd.concat([about[about.group == name].iloc[np.sort(rng.choice((about.group == name).sum(), EACH, replace=False))] for name in GROUPS])
chosen.to_csv(HERE / "targets.csv", index=False)
print("cover 7079 A:", about.covers.sum())
for name, (low, high) in GROUPS.items():
    zone = about[(about.z >= low) & (about.z < high)]
    print(name, "in range", len(zone), "cover", zone.covers.sum(), "eligible", (about.group == name).sum(), "usable min/median", round(zone.usable.min(), 3), round(zone.usable.median(), 3))
print(chosen.groupby("group")[["z", "sigma", "logm", "snr_wide"]].median())
