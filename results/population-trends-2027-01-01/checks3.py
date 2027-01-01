"""Last checks: another dispersion for DESI, dispersion and mass together, residual agreement after smooth parts are removed. No new fits.

    ceridwen/.venv/bin/python results/population-trends-2027-01-01/checks3.py
"""
import numpy as np
import pandas as pd
from trends import HERE, R, fit

t = pd.read_csv(HERE / "sample.csv", dtype={"target": str})
d = t[t.arm == "desi"].copy()
i = pd.read_csv(R / "desi-full-2026-12-26/inputs.csv", dtype={"targetid": str}).set_index("targetid")
d["log_ffs"] = np.log10(d.target.map(i.sigma_fastspecfit).where(lambda x: x > 50))
b = ("z", "log_sn")
Y = ("zh", "afe", "cfe", "nfe", "feh", "age")
for y in Y:
    print(y, "FastSpecFit sigma %d %+.2f +- %.2f rho %+.2f" % fit(d, y, "log_ffs", b), "| sigma at fixed mass %d %+.2f +- %.2f rho %+.2f" % fit(d, y, "log_sigma", (*b, "log_mass")),
          "| mass at fixed sigma %d %+.2f +- %.2f rho %+.2f" % fit(d, y, "log_mass", (*b, "log_sigma")))
print("C at fixed alpha and Z %d %+.2f +- %.2f rho %+.2f" % fit(d, "cfe", "log_sigma", (*b, "afe", "feh")), "| alpha at fixed C %d %+.2f +- %.2f rho %+.2f" % fit(d, "afe", "log_sigma", (*b, "cfe", "feh")))
print("edge of prior: share of galaxies within 0.03 dex", {k: float(((d[k] - lo < .03) | (hi - d[k] < .03)).mean().round(3)) for k, lo, hi in (("afe", -.2, .6), ("cfe", -.3, .5), ("nfe", -.3, 1.))})
r = pd.read_csv(HERE / "residuals.csv").set_index("rest")
for lo, hi in ((4075, 4666), (4000, 5345)):
    q = r.loc[lo:hi, ["desi", "sdss", "gama", "legac"]].dropna(axis=1, how="all")
    h = q - q.rolling(41, center=True, min_periods=10).median()
    print(lo, hi, "\n", q.corr().round(2).to_string(), "\n after a 200 A running median\n", h.corr().round(2).to_string())
    print(" one-bin shifts as a null: desi-legac at shifts of 50 to 200 A", round(float(np.nanmax([abs(q["desi"].corr(q["legac"].shift(k))) for k in range(10, 41)])), 2))
j = t[t.arm == "jwst"].copy()
s = [fit(j.drop(k), "feh", "log_mass", b, 10)[1] for k in j.index]
print("JWST leave one out", round(min(s), 3), round(max(s), 3))
