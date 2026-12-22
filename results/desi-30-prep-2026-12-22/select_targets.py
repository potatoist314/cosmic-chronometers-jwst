"""Pick 30 DESI DR1 passive galaxies, five per 0.1 bin of redshift, matched in mass and S/N.

Five galaxies of the smallest bin (0.55-0.65) are drawn at random (seed 20261222). In every
other bin the five galaxies nearest to them are taken (one to one, least total squared distance)
in log M*, ln S/N at 4074.5-4666.1 A and ln S/N at 3520-5345 A, each divided by its standard
deviation in the 559. Writes candidates.csv and targets.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import linear_sum_assignment

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / "data/raw/desi_dr1"
WINDOWS = {"narrow": (4074.5, 4666.1), "wide": (3520.0, 5345.0)}
SEED, PER_BIN, LAST = 20261222, 5, 5

rows = pd.read_csv(ROOT / "results/desi-photometry-2026-12-22/galaxies.csv")
rows = rows[rows.sdss_set & ~rows["repeat"].astype(bool) & rows.bin.between(0, LAST)]
rows = rows[["targetid", "ra", "dec", "z", "bin", "survey", "logm", "sigma", "exposures", "nights", "exptime_s"]]
catalogue = pd.concat(pd.read_csv(path) for path in (RAW / "stellar_mass_emline").glob("rows-*.csv"))
rows = rows.merge(catalogue[["targetid", "survey", "program", "healpix"]], on=["targetid", "survey"],
                  validate="one_to_one").sort_values("targetid").reset_index(drop=True)
for name, (low, high) in WINDOWS.items():
    snr, pixel = [], []
    for row in rows.itertuples():
        data = np.load(RAW / f"spectra/{row.targetid}.npz")
        rest = data["wavelength"] / (1 + row.z)
        good = (data["ivar"] > 0) & (data["mask"] == 0) & (rest >= low) & (rest <= high)
        per_pixel = data["flux"][good] * np.sqrt(data["ivar"][good])
        snr.append(np.median(per_pixel / np.sqrt(np.gradient(rest)[good])))
        pixel.append(np.percentile(per_pixel, 95))
    rows[f"snr_{name}"], rows[f"pixel_snr95_{name}"] = snr, pixel
rows.to_csv(HERE / "candidates.csv", index=False, float_format="%.6g")

space = np.column_stack([rows.logm, np.log(rows.snr_narrow), np.log(rows.snr_wide)])
space /= space.std(axis=0)
anchors = rows[rows.bin == LAST].sample(PER_BIN, random_state=SEED).index.to_numpy()
picked = [rows.loc[anchors].assign(matched_to=rows.targetid[anchors])]
for number in range(LAST):
    pool = np.flatnonzero(rows.bin == number)
    cost = ((space[anchors][:, None] - space[pool][None]) ** 2).sum(-1)
    first, second = linear_sum_assignment(cost)
    picked.append(rows.loc[pool[second]].assign(matched_to=rows.targetid[anchors[first]].to_numpy()))
targets = pd.concat(picked).sort_values(["bin", "z"])
targets.to_csv(HERE / "targets.csv", index=False, float_format="%.6g")
print(targets.drop(columns=["ra", "dec"]).to_string())
columns = ["z", "snr_narrow", "snr_wide", "logm", "sigma"]
print(targets.groupby("bin")[columns].median().round(3), rows.groupby("bin")[columns].median().round(3), sep="\n")
