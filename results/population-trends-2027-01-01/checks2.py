"""Further checks: JWST mass-metallicity under other fits, redshift trends with the fibre fixed, surveys at equal sigma and z. No new fits.

    ceridwen/.venv/bin/python results/population-trends-2027-01-01/checks2.py
"""
import numpy as np
import pandas as pd
from table import R, key, read
from trends import HERE, fit

t = pd.read_csv(HERE / "sample.csv", dtype={"target": str})
j = t[t.arm == "jwst"].copy()
j["log_sfit"] = np.log10(j.sigma_fit)
b = ("z", "log_sn")


def show(name, g, y, x, c=b):
    n, s, e, r = fit(g, y, x, c)
    print(f"{name:45s} {y:4s} on {x:9s} n {n:3d} {s:+.3f} +- {e:.3f} rho {r:+.2f}")


for y in ("feh", "zh", "afe", "cfe", "nfe"):
    show("JWST main", j, y, "log_mass")
show("JWST no controls", j, "feh", "log_mass", ())
show("JWST fitted dispersion fixed", j, "feh", "log_mass", (*b, "log_sfit"))
show("JWST age, dust fixed", j, "feh", "log_mass", (*b, "age", "tau"))
show("JWST no misfit by eye", j[j.no_visible_misfit.astype(str) == "True"], "feh", "log_mass")
show("JWST z<2.5", j[j.z < 2.5], "feh", "log_mass")
show("JWST z>=2.5", j[j.z >= 2.5], "feh", "log_mass")
show("JWST age above 1.5 Gyr", j[j.age > 1.5], "feh", "log_mass")
show("JWST without the lowest mass", j[j.log_mass > 10], "feh", "log_mass")
show("JWST S/N above 14", j[j.sn > 14], "feh", "log_mass")
for p in ("_p2", "_p5"):
    show("JWST prior width" + p, j, "feh" + p, "log_mass")
for arm, pattern in {"line redshifts": "stellar?/run/fits/stellar", "R x 1.3": "resolution-p*/run/fits/R13", "prior 1 dex": "burst-p*/run/fits/wide5",
                     "single burst": "*starded*/run/fits/starded"}.items():
    got = {}
    for f in sorted((R / "jwst-fixed-clock").glob(pattern + "/*/ceridwen_result.h5")):
        k = key(f.parent.name)
        if k in set(j.target) and (f.parent / "ceridwen_derived_outputs.h5").exists():
            got[k] = f.parent
    try:
        o = pd.DataFrame([read((arm, k, f))[0] for k, f in got.items()])
    except KeyError as error:
        print(arm, "no continuity history:", error)
        continue
    g = o[["target", "feh", "zh", "afe", "sn"]].merge(j[["target", "z", "log_mass", "feh"]].rename(columns={"feh": "feh_main"}), on="target")
    g["log_sn"] = np.log10(g.sn)
    show("JWST " + arm, g, "feh", "log_mass")
    print("     same galaxies, main fit:", "%+.3f +- %.3f rho %+.2f" % fit(g.assign(f=g.feh_main), "f", "log_mass", b)[1:], "median change", round((g.feh - g.feh_main).median(), 3))
for s in ("desi",):
    show(s, t[t.arm == s], "zh", "log_mass")

print("\nRedshift trends at fixed sigma")
for s in ("desi", "sdss"):
    g = t[t.arm == s]
    for y in ("zh", "feh", "afe", "cfe", "nfe"):
        show(s, g, y, "z", ("log_sigma", "log_sn"))
        show(s + " fibre fixed", g, y, "z", ("log_sigma", "log_sn", "fibre"))
        if s == "desi":
            show(s + " fibre fixed, z>0.15", g[g.z > .15], y, "z", ("log_sigma", "log_sn", "fibre"))

print("\nSame sigma (250-300) and z (0.05-0.15), (0.15-0.30): medians and errors")
for a, c in ((.05, .15), (.15, .30)):
    for s in ("desi", "sdss", "gama"):
        g = t[(t.arm == s) & t.z.between(a, c) & t.log_sigma.between(np.log10(1.25), np.log10(1.5))]
        print(a, s, len(g), " ".join(f"{k} {g[k].median():+.3f}+-{1.253 * g[k].std() / len(g) ** .5:.3f}" for k in ("age", "afe", "feh", "zh", "cfe", "nfe")))
c = pd.read_csv(HERE / "checks.csv", dtype={"target": str})
print("\nPaired changes, check fit minus main fit: median (error)")
for arm, s in (("desi_long", "desi"), ("legac_wide", "legac"), ("legac_order10", "legac"), ("sdss_50", "sdss"), ("sdss_50_no_carbon", "sdss"), ("sdss_50_narrow", "sdss"), ("gama_no_nuv", "gama")):
    m = c[c.arm == arm].merge(t[t.arm == s], on="target", suffixes=("", "_m"))
    print(arm, len(m), " ".join(f"{k} {(m[k] - m[k + '_m']).median():+.3f}+-{1.253 * (m[k] - m[k + '_m']).std() / len(m) ** .5:.3f} r {m[k].corr(m[k + '_m'], 'spearman'):.2f};" for k in ("age", "afe", "feh", "zh", "cfe", "nfe")))
