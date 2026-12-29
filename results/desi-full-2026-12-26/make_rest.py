"""Put every galaxy of the 17 parts without a finished fit into new parts NAME-01, NAME-02, ... (2026-12-28).

    ceridwen/.venv/bin/python results/desi-full-2026-12-26/make_rest.py NAME

The parts stopped early (RUNS.md). Order: the pilot's 30 and z > 0.3 together, then 0.15 to 0.3, then below 0.15.
A part has at most 40 galaxies: about 75 minutes on one rental. Settings as in part-2.
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
NAME = sys.argv[1]
SIZE = 40
assert not list(HERE.glob(f"{NAME}-*"))
about = pd.read_csv(HERE / "candidates.csv", dtype={"targetid": str}).set_index("targetid")
plan = {i: json.loads((HERE / f"part-{i}/experiment.json").read_text()) for i in range(1, 18)}
done = {p.parent.name.split("-")[0] for p in HERE.glob("*/run/fits/*/*/ceridwen_derived_outputs.h5") if (p.parent / "ceridwen_result.h5").exists()}
left = about.loc[[t for p in plan.values() for t in p["targets"] if t not in done]].copy()
left["group"] = 2
left.loc[left.z > .15, "group"] = 1
left.loc[left.pilot.astype(bool) | (left.z > .3), "group"] = 0
left = left.sample(frac=1, random_state=20261228).sort_values("group", kind="stable")
common = {k: v for k, v in plan[2].items() if k != "targets"}
assert all({k: v for k, v in p.items() if k != "targets"} == common for p in plan.values())
for n, start in enumerate(range(0, len(left), SIZE), 1):
    part = left.iloc[start:start + SIZE]
    folder = HERE / f"{NAME}-{n:02d}"
    folder.mkdir()
    (folder / "experiment.json").write_text(json.dumps({"targets": list(part.index), **common}, indent=2) + "\n")
    print(folder.name, len(part), f"z {part.z.min():.2f} to {part.z.max():.2f}, pilot {int(part.pilot.sum())}")
print(len(done), "done,", len(left), "left")
