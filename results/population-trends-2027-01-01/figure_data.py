"""Numbers behind the three figures. No new fits.   ceridwen/.venv/bin/python results/population-trends-2027-01-01/figure_data.py"""
import numpy as np
import pandas as pd
from trends import HERE, fit

t = pd.read_csv(HERE / "sample.csv", dtype={"target": str})
d = t[t.arm == "desi"].copy()
d["sigma"] = 10 ** d.log_dispersion
rows = []
for name, lo, hi in (("z 0.05-0.15", .05, .15), ("z 0.15-0.35", .15, .35), ("z 0.35-0.76", .35, .76)):
    g = d[d.z.between(lo, hi, inclusive="left")].sort_values("sigma")
    for b in np.array_split(np.arange(len(g)), 6):
        s = g.iloc[b]
        r = {"slice": name, "n": len(s), "sigma": s.sigma.median(), "z": s.z.median()}
        for k in ("zh", "afe", "cfe", "nfe", "feh", "age"):
            r |= {k: s[k].median(), k + "_err": 1.2533 * s[k].std() / len(s) ** .5}
        rows.append(r)
b = pd.DataFrame(rows)
b.to_csv(HERE / "fig1_desi_bins.csv", index=False, float_format="%.4g")
d[["target", "z", "sigma", "zh", "zh_err", "afe", "afe_err", "cfe", "cfe_err", "nfe", "nfe_err"]].to_csv(HERE / "fig1_desi_galaxies.csv", index=False, float_format="%.5g")
print(b.round(3).to_string())
j = t[t.arm == "jwst"].copy()
j[["target", "z", "log_mass", "feh", "feh_err", "afe", "afe_err", "age", "sn"]].to_csv(HERE / "fig2_jwst.csv", index=False, float_format="%.5g")
j = j.sort_values("log_mass")
for s in np.array_split(np.arange(len(j)), 4):
    g = j.iloc[s]
    print(len(g), g.log_mass.median().round(2), g.feh.median().round(3), (1.2533 * g.feh.std() / len(g) ** .5).round(3), g.afe.median().round(3))
