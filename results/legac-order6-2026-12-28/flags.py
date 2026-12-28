"""Flags of the 60 galaxies at both orders. Writes flags.csv. All galaxies stay in the comparison.

    ceridwen/.venv/bin/python results/legac-order6-2026-12-28/flags.py

At a limit: over 20 % of the posterior lies in the outer 5 % of the prior range. Band: over 3 sigma from the median model.
"""
import json

import h5py
import numpy as np
import pandas as pd
from compare import HERE, ROOT

NAMES = {"afe": "[alpha/Fe]", "cfe": "[C/Fe]", "nfe": "[N/Fe]", "diffuse_tau_noll": "dust", "log_f_calib": "noise floor"}


def flags(folder, young, age):
    out = []
    with h5py.File(folder / "ceridwen_result.h5") as r:
        w = np.exp(r["samples/log_weights"][:] - r["samples/log_weights"][:].max())
        for k, name in NAMES.items():
            prior = json.loads(r["model/priors"].attrs[k])
            u = (r[f"samples/{k}"][:].ravel() - prior["low"]) / (prior["high"] - prior["low"])
            out += [f"{name} at its {side} limit" for side, at in (("lower", u < .05), ("upper", u > .95)) if w[at].sum() > .2 * w.sum()]
    with h5py.File(folder / "ceridwen_derived_outputs.h5") as d:
        pull = np.where(d["photometry/mask"][:] > 0, d["photometry/pull"][:], 0)
        out += [f"{d['photometry/filters'][i].decode()} band {pull[i]:+.1f} sigma" for i in np.flatnonzero(np.abs(pull) > 3)]
    return "; ".join(out + ["over 10 % of the mass formed in the last 1 Gyr"] * (young >= .1) + ["age over 12 Gyr"] * (age > 12))


d = pd.read_csv(HERE / "comparison.csv")
for n in ("10", "6"):
    d["flags_" + n] = [flags(ROOT / f, y, a) for f, y, a in zip(d["folder" + n], d["young_" + n], d["age_" + n])]
d[["target", "z", "end", "flags_10", "flags_6"]].to_csv(HERE / "flags.csv", index=False)
print(d[["target", "flags_10", "flags_6"]][(d.flags_10 != "") | (d.flags_6 != "")].to_string())
print("flagged at order 10, 6:", (d.flags_10 != "").sum(), (d.flags_6 != "").sum())
c = d.age_6 - d.age_10
ok = d.flags_6 == ""
print("age change of the unflagged, near and far:", {e: (int((ok & (d.end == e)).sum()), round(c[ok & (d.end == e)].mean(), 3)) for e in ("near", "far")})
