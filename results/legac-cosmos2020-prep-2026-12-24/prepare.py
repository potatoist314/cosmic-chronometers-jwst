"""Refits of the LEGA-C galaxies on COSMOS2025 with COSMOS2020 Classic photometry; every other setting as in the main fits.

Writes targets.csv, fluxes.csv (both catalogues, same bands) and part-N/experiment.json.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import cosmos_photometry as C

PARTS = 6
tables = C.read_matches("dr3")
ages = pd.read_csv(ROOT / "results/legac-bad-data-prep-2026-12-22/ages_546.csv")
ages["spect_id"] = ages.target.str.split("-").str[-1]
ages["catalogue"] = np.where(ages.spect_id.isin(list(tables["cosmos2025"])), "cosmos2025", "cosmos2020_classic")
clean = np.array([s in tables["classic"] and int(tables["classic"][s]["FlagCOMBINED"]) == 0 for s in ages.spect_id])
refit = ages[(ages.catalogue == "cosmos2025") & clean].sort_values("z")
refit[["target", "spect_id", "z", "new_age_gyr", "new_in_young_cut"]].to_csv(OUT / "targets.csv", index=False)

rows = []
for g in refit.itertuples():
    old, new = (C.fit_photometry(p, g.spect_id, "dr3").set_index("band") for p in ("cosmos2020_classic", "cosmos2025"))
    rows += [(g.spect_id, g.z, b, old.wavelength_angstrom[b], old.total_flux_ujy[b], new.total_flux_ujy[b])
             for b in old.index.intersection(new.index)]
pd.DataFrame(rows, columns=["spect_id", "z", "band", "wavelength", "cosmos2020", "cosmos2025"]).to_csv(OUT / "fluxes.csv", index=False)

base = json.loads((ROOT / "results/legac-bad-data-prep-2026-12-22/part-1/experiment.json").read_text())
base["settings"]["photometry"] = "cosmos2020_classic"
base["arms"] = {"cosmos2020": base["arms"]["dr3_cn_free_age15"]}
for i in range(PARTS):
    folder = OUT / f"part-{i + 1}"
    folder.mkdir(exist_ok=True)
    (folder / "experiment.json").write_text(json.dumps(base | {"targets": refit.spect_id.tolist()[i::PARTS]}, indent=2) + "\n")
print(len(ages), "galaxies;", len(refit), "to refit;", (ages.catalogue != "cosmos2025").sum() + len(refit), "on COSMOS2020")
