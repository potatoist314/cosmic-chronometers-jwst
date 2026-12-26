"""The full DESI DR1 passive sample with clean SDSS photometry: 559 galaxies, S/N >= 19.1 per rest-frame A.

Same rules and columns as results/desi-30-prep-2026-12-22/select_targets.py, without the limit z < 0.65.
Writes candidates.csv.
"""
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
RAW = ROOT / "data/raw/desi_dr1"
WINDOWS = {"narrow": (4074.5, 4666.1), "wide": (3520.0, 5345.0)}

rows = pd.read_csv(ROOT / "results/desi-photometry-2026-12-22/galaxies.csv")
rows = rows[rows.sdss_set & ~rows["repeat"].astype(bool)]
rows = rows[["targetid", "ra", "dec", "z", "bin", "survey", "logm", "sigma", "exposures", "nights", "exptime_s"]]
catalogue = pd.concat(pd.read_csv(path) for path in (RAW / "stellar_mass_emline").glob("rows-*.csv"))
rows = rows.merge(catalogue[["targetid", "survey", "program", "healpix"]], on=["targetid", "survey"],
                  validate="one_to_one").sort_values("targetid").reset_index(drop=True)
for name, (low, high) in WINDOWS.items():
    snr = []
    for row in rows.itertuples():
        data = np.load(RAW / f"spectra/{row.targetid}.npz")
        rest = data["wavelength"] / (1 + row.z)
        good = (data["ivar"] > 0) & (data["mask"] == 0) & (rest >= low) & (rest <= high)
        snr.append(np.median(data["flux"][good] * np.sqrt(data["ivar"][good]) / np.sqrt(np.gradient(rest)[good])))
    rows[f"snr_{name}"] = snr
pilot = pd.read_csv(ROOT / "results/desi-30-prep-2026-12-22/targets.csv").targetid
rows["pilot"] = rows.targetid.isin(pilot)
rows.to_csv(HERE / "candidates.csv", index=False, float_format="%.6g")
print(len(rows), rows.pilot.sum(), (rows.z > 0.65).sum())
print(rows.groupby("bin")[["z", "snr_narrow", "snr_wide", "logm", "sigma"]].median().round(3))
