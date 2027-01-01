"""Do the dispersion trends survive? Same line as trends.py under other cuts, controls, priors and fit settings. No new fits.

    ceridwen/.venv/bin/python results/population-trends-2027-01-01/checks.py
Writes checks_trends.csv and covariance.csv (correlations at fixed sigma and z, with and without the posterior errors).
"""
import numpy as np
import pandas as pd
from trends import HERE, fit, residual

t = pd.read_csv(HERE / "sample.csv", dtype={"target": str})
c = pd.read_csv(HERE / "checks.csv", dtype={"target": str})
about = t[["arm", "target", "log_sigma", "log_mass", "fibre", "young", "no_visible_misfit"]]
Y = ["age", "afe", "feh", "zh", "cfe", "nfe"]
S = {s: t[t.arm == s] for s in ("desi", "sdss", "gama", "legac", "jwst")}
d = S["desi"]
base = ("z", "log_sn")
rows = []


def add(survey, case, g, x="log_sigma", controls=base, tag=""):
    for y in Y:
        if y in controls:
            continue
        rows.append((survey, case, y, *fit(g, y + tag, x, controls)))


add("desi", "main", d)
add("desi", "fibre fixed", d, controls=(*base, "fibre"))
add("desi", "age fixed", d, controls=(*base, "age"))
add("desi", "no young stars", d[d.young < .02])
add("desi", "no misfit by eye", d[d.no_visible_misfit.astype(str) == "True"])
for a, b in ((.05, .1), (.1, .2), (.2, .4), (.4, .8)):
    add("desi", f"z {a}-{b}", d[(d.z >= a) & (d.z < b)])
add("desi", "S/N above median", d[d.sn > d.sn.median()])
add("desi", "S/N below median", d[d.sn <= d.sn.median()])
add("desi", "sigma above 250", d[d.log_sigma >= np.log10(1.25)])
add("desi", "sigma below 250", d[d.log_sigma < np.log10(1.25)])
add("desi", "prior width 0.2", d, tag="_p2")
add("desi", "prior width 0.5", d, tag="_p5")
add("desi", "stellar mass", d, x="log_mass")
long = c[c.arm == "desi_long"].drop(columns="arm").merge(d[["target", "log_sigma", "fibre"]], on="target")
long["log_sn"] = np.log10(long.sn)
add("desi", "60 galaxies, long range, order 35", long)
add("desi", "the same 60, main fit", d[d.target.isin(long.target)])
for s in ("sdss", "gama"):
    add(s, "main", S[s])
    add(s, "S/N above median", S[s][S[s].sn > S[s].sn.median()])
    add(s, "prior width 0.2", S[s], tag="_p2")
    add(s, "prior width 0.5", S[s], tag="_p5")
add("sdss", "fibre fixed", S["sdss"], controls=(*base, "fibre"))
l = S["legac"]
add("legac", "main (4075-4666 A, order 6)", l)
for arm in ("legac_order10", "legac_wide", "legac_mock_cn"):
    g = c[c.arm == arm].drop(columns="arm").merge(l[["target", "log_sigma"]], on="target")
    g["log_sn"] = np.log10(g.sn)
    add("legac", arm, g)
    if arm == "legac_wide":
        add("legac", "wide, reaches Mg b", g[g.rest_last > 5200])
        add("legac", "main fit, galaxies of wide", l[l.target.isin(g.target)])
add("jwst", "mass", S["jwst"], x="log_mass")
add("jwst", "mass, age fixed", S["jwst"], x="log_mass", controls=(*base, "age"))
o = pd.DataFrame(rows, columns=["survey", "case", "y", "n", "slope", "error", "rho"])
o.to_csv(HERE / "checks_trends.csv", index=False, float_format="%.4g")
o["text"] = [f"{a:+.2f}±{b:.2f} ({r:+.2f})" for a, b, r in zip(o.slope, o.error, o.rho)]
p = o.pivot_table(index=["survey", "case", "n"], columns="y", values="text", aggfunc="first", sort=False)[Y]
print(p.to_string())

# Correlation between fitted quantities at fixed sigma, z and S/N; the mean posterior covariance is then taken off.
draws = np.load(HERE / "main.npz")
names = list(draws["names"])
index = pd.read_csv(HERE / "main.csv", usecols=["arm", "target"], dtype=str)
k = ["age", "afe", "feh", "cfe", "nfe", "tau"]
post = np.stack([np.cov(x.T) for x in draws["draws"][:, :, [names.index(i) for i in k]]])
out = []
for s in ("desi", "sdss", "gama", "legac"):
    i = (index.arm == s).to_numpy()
    g = t[i]
    r = np.column_stack([residual(g[q].to_numpy(), [g.log_sigma, g.z, g.log_sn]) for q in k])
    obs, err = np.cov(r.T), post[i].mean(0)
    rng = np.random.default_rng(1)
    bs = []
    for _ in range(500):
        j = rng.integers(0, len(r), len(r))
        bs.append(np.cov(r[j].T) - post[i][j].mean(0))
    true = obs - err
    for a in range(len(k)):
        out.append((s, k[a], k[a], obs[a, a] ** .5, err[a, a] ** .5, np.sign(true[a, a]) * abs(true[a, a]) ** .5, np.std([np.sign(b[a, a]) * abs(b[a, a]) ** .5 for b in bs])))
        for b in range(a):
            f = lambda m: m[a, b] / np.sqrt(max(m[a, a], 1e-9) * max(m[b, b], 1e-9))  # noqa: E731
            out.append((s, k[a], k[b], f(obs), f(err), f(true), np.std([f(x) for x in bs])))
v = pd.DataFrame(out, columns=["survey", "a", "b", "observed", "errors_alone", "intrinsic", "intrinsic_error"])
v.to_csv(HERE / "covariance.csv", index=False, float_format="%.4g")
v["text"] = [f"{a:+.2f} | {b:+.2f} | {c:+.2f}±{e:.2f}" for a, b, c, e in zip(v.observed, v.errors_alone, v.intrinsic, v.intrinsic_error)]
print("observed | errors alone | intrinsic (diagonal: scatter)")
print(v.pivot_table(index=["a", "b"], columns="survey", values="text", aggfunc="first", sort=False).to_string())
