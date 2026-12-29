"""Write the experiment files: the settings of the 543 fits with another range and the Na D mask of the SDSS fits.

    ceridwen/.venv/bin/python results/desi-long-range-2026-12-29/make_parts.py PARTS

proof: the first two near and the first far galaxy of targets.csv. long-1 ... long-PARTS: the other 57, near and far mixed.
both: five more galaxies, outside the 60, that the SDSS sample (../sdss-500-2026-11-26) also has, matched by SDSS objID.
"""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
base = json.loads((HERE.parent / "desi-full-2026-12-26/solo-01/experiment.json").read_text())
arm = base["arms"].pop("desi_cn_free_age15_wide")
arm["settings"] |= {"rest_range": [3604.0, 7079.3], "masked_absorption_features": ["NaD"]}
base["arms"]["desi_cn_free_age15_long"] = arm
t = pd.read_csv(HERE / "targets.csv", dtype={"targetid": str})
near, far = (list(t[t.group == g].targetid) for g in ("near", "far"))
proof = near[:2] + far[:1]
rest = [x for pair in zip(near[2:], far[1:]) for x in pair] + far[29:]
count = int(sys.argv[1])
both = ["2843229397450780", "39628273805693811", "2842634645143553", "39633140934773050", "39628346086133254"]
for name, ids in {"proof": proof, "both": both, **{f"long-{i + 1}": rest[i::count] for i in range(count)}}.items():
    (HERE / name).mkdir(exist_ok=True)
    if not (HERE / name / "experiment.json").exists():
        (HERE / name / "experiment.json").write_text(json.dumps({**base, "targets": ids}, indent=2) + "\n")
    print(name, len(ids))
