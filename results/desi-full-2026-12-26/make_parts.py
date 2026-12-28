"""Write part-N/experiment.json: every galaxy still to fit, with the settings of the pilot (experiment-3.json).

part-1 holds the first ten (test of quality and cost). The others are split over parts 2 to 16, each over all
redshifts. part-17 is the pilot's 30 galaxies again, because their fits have order 10. HELD lists the galaxies that
wait for a decision; they are in no part.
"""
import json
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
PARTS = 15
FIRST_NUMBERS = [6, 60, 150, 230, 300, 360, 430, 535, 542, 547, 549]
rows = pd.read_csv(HERE / "inputs.csv")
pilot = pd.read_csv(HERE.parent / "desi-30-prep-2026-12-22/targets.csv").targetid
HELD = rows[(rows.over_8_sigma > 0)].targetid  # a pixel beyond 8 sigma: cosmic ray left in the coadd
todo = rows[~rows.targetid.isin(pilot) & ~rows.targetid.isin(HELD)].sort_values("z")
first = todo[todo.number.isin(FIRST_NUMBERS)]
rest = todo[~todo.number.isin(FIRST_NUMBERS)]
base = json.loads((HERE.parent / "desi-30-prep-2026-12-22/experiment-3.json").read_text())
base["settings"]["calibration_order"] = "auto"
groups = [first] + [rest.iloc[i::PARTS] for i in range(PARTS)] + [rows[rows.targetid.isin(pilot)].sort_values("z")]
for number, group in enumerate(groups, 1):
    folder = HERE / f"part-{number}"
    folder.mkdir(exist_ok=True)
    (folder / "experiment.json").write_text(json.dumps(base | {"targets": [str(t) for t in group.targetid]}, indent=2) + "\n")
print("held", len(HELD), "first", len(first), "rest", len(rest), [len(g) for g in groups])
print(first[["number", "targetid", "z", "sn", "sigma"]].to_string())
