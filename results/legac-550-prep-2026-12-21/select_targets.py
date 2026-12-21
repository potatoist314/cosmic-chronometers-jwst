"""Targets added to the LEGA-C DR3 passive sample when the 3 sigma [O II]/[O III] rule is dropped.

Runs the selection cells of results/dr3-more-galaxies-2026-11-16/analysis.ipynb unchanged.
Writes targets.json, targets.csv, mask2.csv, selection-counts.csv and experiment.json.
"""
import json
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")
OUT = Path(__file__).resolve().parent
ROOT = OUT.parents[1]
FITTED = ROOT / "results/legac-dr3-cn-free-age15-2026-11-29"
cells = json.loads((ROOT / "results/dr3-more-galaxies-2026-11-16/analysis.ipynb").read_text())["cells"]
source = lambda i: "".join(cells[i]["source"])
n = {}
exec(source(2), n)
exec(source(4), n)
exec(source(6).split("S[['rest_min'")[0], n)  # rest_span only; the rest writes the stored files
P, low, high = n["P"], *n["WINDOW"]
one_per_object = lambda d: d.sort_values(["SN", "SPECT_ID"], ascending=[False, True]).drop_duplicates("OBJECT")

S = P[n["quality"] & n["nuvrj"] & n["oii_ew"]].copy()
counts = [("quality, NUVrJ passive, [O II] EW < 5 A or unmeasured", len(S))]
S = S[S.fittable]
counts.append(("fittable photometry", len(S)))
S[["rest_min", "rest_max"]] = [n["rest_span"](f, z) for f, z in zip(S.Filename, S.Z)]
S = S[(S.rest_min <= low) & (S.rest_max >= high)]
counts.append(("covers 4074.5-4666.1 A", len(S)))
current = one_per_object(S[n["no_line"][S.index]])
wide = one_per_object(S)
added = wide[~wide.OBJECT.isin(current.OBJECT)].sort_values("Z")
counts += [("one spectrum per OBJECT", len(wide)), ("current sample", len(current)), ("added", len(added))]

fitted = json.loads((FITTED / "targets.json").read_text())
assert set(fitted["pilot"] + fitted["rest"]) == set(current.SPECT_ID) - {"M102_214235"}
assert added.SIGMA_STARS_PRIME.min() >= 100  # alf C/N response

columns = ["SPECT_ID", "OBJECT", "Z", "SN", "SIGMA_STARS_PRIME", "SIGMA_STARS_PRIME_ERR", "photometry",
           "OII_3727_EW", "OII_3727_EW_ERR", "OIII_5007_EW", "OIII_5007_EW_ERR", "rest_min", "rest_max", "Filename"]
added[columns].to_csv(OUT / "targets.csv", index=False)
(OUT / "targets.json").write_text(json.dumps({"targets": [
    {"spect_id": r.SPECT_ID, "object_id": int(r.OBJECT)} for r in added.itertuples()]}, indent=1) + "\n")
pd.DataFrame(counts, columns=["cut", "spectra"]).to_csv(OUT / "selection-counts.csv", index=False)
mask2 = pd.concat([d[d.SPECT_ID.str.startswith("M2_")].assign(sample=name)
                   for name, d in (("current", current), ("added", added))])
mask2[["SPECT_ID", "sample", "Z", "SN"]].to_csv(OUT / "mask2.csv", index=False)
config = {
    "targets": added.SPECT_ID.tolist(), "seed": 20260832,
    "settings": {"data_source": "legac_dr3", "sigma_err_fraction": 0.0388, "sampler": {"num_inner_steps": 65}},
    "priors": {},
    "arms": {"dr3_cn_free_age15": {"settings": {
        "abundance_response": "data/raw/alf/cda32111c721efe586945d7dfcb9f605a9f6a105",
        "rest_range": [low, high], "sfh_grid_age": 15.0}}}}
(OUT / "experiment.json").write_text(json.dumps(config, indent=2) + "\n")
print(*counts, mask2["sample"].value_counts().to_dict(), sep="\n")
