"""ages.csv: per galaxy, the mass-weighted age and t90 of every retrieved fit in this folder.

    ceridwen/.venv/bin/python results/legac-199-2026-12-21/ages_table.py

Mass-weighted age: the fit's own summary (16 %, 50 %, 84 %). t90: lookback time at the galaxy's redshift by which
90 % of the final mass had formed (scripts/per_galaxy_diagnostics.formation_lookback_times), quantiles of the
stored equal-weight draws. valid: scripts/experiment.validate_result passes.
"""
import csv
import json
import sys
from pathlib import Path

import h5py
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]
from experiment import validate_result  # noqa: E402
from per_galaxy_diagnostics import formation_lookback_times  # noqa: E402

order = [t for p in sorted(HERE.glob("part-*/experiment.json")) for t in json.loads(p.read_text())["targets"]]
folders = {f.name.split("-", 1)[1]: f for f in HERE.glob("*/run/fits/dr3_cn_free_age15/*") if f.is_dir()}
rows = []
for target in order:
    folder = folders.get(target)
    row = {"target": target, "object_id": "", "part": "", "valid": False, "failure": "no fit"}
    if folder is not None:
        row.update(object_id=folder.name.split("-", 1)[0], part=folder.relative_to(HERE).parts[0], failure="")
        try:
            validate_result(folder)
            row["valid"] = True
        except Exception as error:  # noqa: BLE001
            row["failure"] = f"{type(error).__name__}: {error}"[:120]
        if (folder / "ceridwen_derived_outputs.h5").is_file():
            with h5py.File(folder / "ceridwen_derived_outputs.h5") as d:
                s = d["summary"]
                age = {p.decode(): (float(a), float(b), float(c)) for p, a, b, c in
                       zip(s["parameter"][:], s["q16"][:], s["q50"][:], s["q84"][:])}["mass-weighted age [Gyr]"]
                edges = np.asarray(d["sfh/lookback_time_gyr"], dtype=float)
                fracs = np.asarray(d["sfh/mass_fraction_draws"], dtype=float)
                row["z"] = f"{float(d.attrs['redshift']):.5f}"
            t90 = np.quantile(formation_lookback_times(edges, fracs, levels=(0.9,))[0.9], (0.16, 0.5, 0.84))
            for name, values in (("age_gyr", age), ("t90_gyr", t90)):
                for q, value in zip(("q16", "q50", "q84"), values):
                    row[f"{name}_{q}"] = f"{value:.4f}"
    rows.append(row)
fields = ["target", "object_id", "part", "valid", "failure", "z"] + [
    f"{n}_{q}" for n in ("age_gyr", "t90_gyr") for q in ("q16", "q50", "q84")]
with (HERE / "ages.csv").open("w", newline="") as handle:
    writer = csv.DictWriter(handle, fieldnames=fields)
    writer.writeheader()
    writer.writerows(rows)
print(f"{sum(r['valid'] for r in rows)} valid of {len(rows)}; {sum(r['failure'] == 'no fit' for r in rows)} without a fit")
