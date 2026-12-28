"""The 468 LEGA-C clock galaxies at order 6 (one order per 100 A) against the same galaxies at order 10. Evaluates no model.

    nice -n 5 ceridwen/.venv/bin/python results/legac-order6-2026-12-28/compare.py

Values: posterior medians of the summary table (C and N: weighted samples). change = order 6 - order 10. The sample is the
clock of results/legac-cosmos2020-prep-2026-12-24, chosen at order 10. Clock: slope of the mass weighted age against the
Planck 2018 age of the Universe. Unweighted: least squares, error from resampling galaxies (as clock_2020.py). Weighted:
scatter() and gls() of scripts/clock_covariance.py (as results/legac-systematics-2026-12-26). Change of the clock: both
orders on the same resamples, error the largest of resampling galaxies, slit masks and redshift slices of 0.01, because the
age change differs from slice to slice (the last lines printed). Fit quality at one noise floor: chi2 of
the median model of each fit with the measured error and the order-10 fit's floor added in quadrature.
Writes comparison.csv (galaxies), summary.csv (mean change and its trend), clock.csv and residuals.csv.
"""
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "external/sedpy_jax")]
from clock_covariance import draws, gls, line, scatter  # noqa: E402
from experiment import validate_result  # noqa: E402

PARAMETERS = {"age": "mass-weighted age [Gyr]", "feh": "logzsol", "afe": "afe", "cfe": "cfe", "nfe": "nfe",
              "floor": "log_f_calib", "sigma": "sigma_smooth", "tau": "diffuse_tau_noll", "logmass": "logmass"}


def weighted(x, w):
    i = np.argsort(x)
    c = np.cumsum(w[i])
    return np.interp([.5, .16, .84], (c - w[i] / 2) / c[-1], x[i])


def read(folder):
    with h5py.File(folder / "ceridwen_derived_outputs.h5") as h:
        s = {k: h[f"summary/{k}"][:] for k in ("q16", "q50", "q84")}
        at = {p.decode(): i for i, p in enumerate(h["summary/parameter"][:])}
        out = {"order": int(h.attrs["calibration_order"]), "photometry": h.attrs["photometry_source"], "seed": int(h.attrs["random_seed"])}
        with h5py.File(folder / "ceridwen_result.h5") as r:  # C and N are not in the summary table
            w = np.exp(r["samples/log_weights"][:] - r["samples/log_weights"][:].max())
            free = {k: weighted(r[f"samples/{k}"][:].ravel(), w) for k in ("cfe", "nfe")}
        for k, p in PARAMETERS.items():
            v = free[k] if k in free else [s[q][at[p]] for q in ("q50", "q16", "q84")]
            v = [100 * np.exp(x) for x in v] if k == "floor" else v  # per cent
            out |= {k: v[0], k + "_err": (v[2] - v[1]) / 2, k + "_lo": v[1], k + "_hi": v[2]}
        edges, mass = h["sfh/lookback_time_gyr"][:], h["sfh/mass_fraction_draws"][:]
        out["young"] = np.median([np.interp(1.0, edges, m) for m in np.concatenate([np.zeros((len(mass), 1)), np.cumsum(mass, 1)], 1)])
        out["scale"] = 1 + s["q50"][at["calibration a_0"]]  # flux scale of the spectrum against the photometry
        d = h["diagnostics"].attrs
        out |= {"lnz": d["log_evidence"], "ess": d["posterior_weight_ess"], "phot_chi2": d["photometry_chi2"], "phot_n": d["photometry_ndof"]}
        spec = {k: h[f"spectrum/{k}"][:] for k in ("wavelength", "mask", "observed", "uncertainty", "posterior_q50")}
        phot = {k: h[f"photometry/{k}"][:] for k in ("mask", "observed", "uncertainty", "posterior_q50")}
        poly = h["calibration/polynomial_q50"][:]
    return out, spec, phot, poly


def chi2(spec, floor):
    m = spec["mask"].astype(bool)
    r, e = (spec["observed"] - spec["posterior_q50"])[m], np.hypot(spec["uncertainty"], floor * np.abs(spec["posterior_q50"]))[m]
    return float(np.sum((r / e) ** 2)), int(m.sum())


def stack(d):
    """Mean over the galaxies of a redshift third of the median (data - model) / model [per cent] in 4 A rest-frame bins."""
    edge = np.arange(4075, 4667, 4.0)
    out = {"rest": edge + 2}
    for third, g in d.groupby("third"):
        for n in ("10", "6"):
            rows = []
            for t in g.itertuples():
                s = read(ROOT / getattr(t, "folder" + n))[1]
                m = s["mask"] > 0
                w, r = s["wavelength"][m] / (1 + t.z), 100 * (s["observed"] / s["posterior_q50"] - 1)[m]
                rows.append([np.median(r[(w >= a) & (w < a + 4)]) if ((w >= a) & (w < a + 4)).sum() > 3 else np.nan for a in edge])
            rows = np.array(rows)
            number = np.isfinite(rows).sum(0)
            mean, se = np.nanmean(rows, 0), np.nanstd(rows, 0) / np.sqrt(np.maximum(number, 1))
            out |= {f"{third}_{n}": np.where(number < 10, np.nan, mean), f"{third}_{n}_se": np.where(number < 10, np.nan, se)}
    return pd.DataFrame(out)


def table():
    new = {p.parent.name.split("-", 1)[1]: p.parent for run in ("pilot", "rest", "others") for p in (HERE / run).glob("run/fits/**/ceridwen_derived_outputs.h5")}
    rows = []
    for t in pd.read_csv(HERE / "targets.csv").itertuples():
        a, sa, pa, qa = read(ROOT / t.folder)
        b, sb, pb, qb = read(new[t.target])
        validate_result(new[t.target])
        for x, y in ((sa, sb), (pa, pb)):
            assert (x["mask"] == y["mask"]).all() and np.allclose(x["observed"][x["mask"] > 0], y["observed"][y["mask"] > 0], rtol=1e-6), t.target
            assert np.allclose(x["uncertainty"][x["mask"] > 0], y["uncertainty"][y["mask"] > 0], rtol=1e-6), t.target
        assert a["order"] == 10 and b["order"] == 6 and a["seed"] == b["seed"] and a["photometry"] == b["photometry"] == "cosmos2020_classic", t.target
        assert all(np.isfinite(x["posterior_q50"][x["mask"] > 0]).all() for x in (sa, sb, pa, pb)), t.target
        f = a["floor"] / 100
        row = {"target": t.target, "z": t.z, "universe": t.universe, "end": t.end, "folder10": t.folder, "folder6": str(new[t.target].relative_to(ROOT))}
        row |= {k + n: v for n, x in (("_10", a), ("_6", b)) for k, v in x.items() if k not in ("photometry", "seed", "order")}
        m = sa["mask"] > 0
        ratio = qb[m] / qa[m]
        row |= {"spec_chi2_10": chi2(sa, f)[0], "spec_chi2_6": chi2(sb, f)[0], "pixels": chi2(sa, f)[1],
                "polynomial_rms_pct": 100 * np.std(ratio / ratio.mean())}
        rows.append(row)
    return pd.DataFrame(rows)


def weighted_slope(x, y, group):
    """Value and error of the weighted clock, the slit-mask variance over the single-galaxy variance, and the line at the mean x."""
    s2, tau2, cov = scatter(x, y, group)
    value, variance = gls(x, y, cov)
    weight = np.linalg.solve(cov, np.ones(len(x)))
    return value, variance ** .5, tau2 / s2, weight @ (y - value * (x - x.mean())) / weight.sum()


def clock(d, name, n=1000):
    """Both orders and the paired change, unweighted and weighted."""
    x, group = d.universe.to_numpy(), d.target.str.split("_").str[0].to_numpy()
    ages = [d.age_10.to_numpy(), d.age_6.to_numpy()]
    rng = np.random.default_rng(20261213)
    slices = np.floor(d.z / .01).astype(int).to_numpy()
    ways = {"galaxies": draws(len(d), rng, 10000), "masks": draws(len(d), rng, 10000, group), "slices": draws(len(d), rng, 10000, slices)}
    b = {k: [line(x, y, weights=w) for y in ages] for k, w in ways.items()}
    rows = [dict(sample=name, n=len(d), fit="unweighted", order_10=line(x, ages[0]), error_10=b["galaxies"][0].std(), order_6=line(x, ages[1]),
                 error_6=b["galaxies"][1].std(), **{f"change_error_{k}": (v[1] - v[0]).std() for k, v in b.items()})]
    fits = [weighted_slope(x, y, group) for y in ages]
    change = {}
    for k, by in (("galaxies", np.arange(len(d))), ("masks", group), ("slices", slices)):
        members, out = [np.flatnonzero(by == g) for g in np.unique(by)], []
        for _ in range(n):
            pick = rng.integers(0, len(members), len(members))
            i = np.concatenate([members[p] for p in pick])
            label = np.concatenate([np.full(len(members[p]), q) for q, p in enumerate(pick)]) if k == "masks" else group[i]
            same = label[:, None] == label
            out.append([gls(x[i], y[i], np.eye(len(i)) + f[2] * same)[0] for y, f in zip(ages, fits)])
        change[k] = np.diff(out, axis=1).std()
    rows.append(dict(sample=name, n=len(d), fit="weighted", order_10=fits[0][0], error_10=fits[0][1], order_6=fits[1][0], error_6=fits[1][1],
                     universe_mean=x.mean(), age_there_10=fits[0][3], age_there_6=fits[1][3],
                     **{f"change_error_{k}": v for k, v in change.items()}))
    return rows


if __name__ == "__main__":
    d = table()
    d["third"] = pd.qcut(d.z, 3, labels=["near", "middle", "far"]).astype(str)
    d.to_csv(HERE / "comparison.csv", index=False)
    stack(d).round(3).to_csv(HERE / "residuals.csv", index=False)
    x, group = d.universe.to_numpy(), d.target.str.split("_").str[0]
    rng = np.random.default_rng(20261213)
    ways = [draws(len(d), rng, 10000), draws(len(d), rng, 10000, group), draws(len(d), rng, 10000, np.floor(d.z / .01).astype(int))]
    out = []
    for k in (*PARAMETERS, "young", "scale", "lnz", "spec_chi2", "phot_chi2"):
        c = (d[k + "_6"] - d[k + "_10"]).to_numpy()
        thirds = {f"{t}{e}": v for t, g in d.assign(c=c).groupby("third") for e, v in (("", g.c.mean()), ("_se", g.c.std() / len(g) ** .5))}
        out.append(dict(quantity=k, mean=c.mean(), mean_se=max((w @ c / w.sum(1)).std() for w in ways), median=np.median(c), up=(c > 0).sum(), sd=c.std(ddof=1),
                        per_gyr=line(x, c), per_gyr_se=max(line(x, c, weights=w).std() for w in ways), **thirds))
    t = pd.DataFrame(out).set_index("quantity")
    t.round(4).to_csv(HERE / "summary.csv")
    print(t.round(3).to_string())
    odd = (d.scale_6 < .5) | (d.scale_6 > 2) | (d.scale_10 < .5) | (d.scale_10 > 2)
    print("flux scale below 0.5 or above 2:", d.loc[odd, ["target", "z", "scale_10", "scale_6", "phot_chi2_10", "phot_chi2_6", "age_10", "age_6"]].round(2).to_string())
    print("over 10 % of the mass in the last Gyr at order 6:", d.loc[d.young_6 >= .1, ["target", "z", "young_10", "young_6", "age_10", "age_6"]].round(3).to_string())
    c = pd.DataFrame(clock(d, "all") + clock(d[~odd].reset_index(drop=True), "without the wrong flux scales")
                     + clock(d[d.young_6 < .1].reset_index(drop=True), "young cut also at order 6"))
    c["change"] = c.order_6 - c.order_10
    c["change_error"] = c[["change_error_galaxies", "change_error_masks", "change_error_slices"]].max(axis=1)
    c.round(4).to_csv(HERE / "clock.csv", index=False)
    print(c.round(3).to_string())
    z, a = d.lnz_6 - d.lnz_10, d.age_6 - d.age_10
    print("ln Z prefers order 6 by over 5:", int((z > 5).sum()), "order 10:", int((z < -5).sum()), "sum", round(z.sum(), 1))
    print("age change in own sigma: median %.2f, over 1 sigma %d; older than the Universe %d -> %d" % (
        (a / d.age_err_10).median(), (a.abs() > d.age_err_10).sum(), (d.age_10 > d.universe).sum(), (d.age_6 > d.universe).sum()))
    k = np.floor(d.z / .01).astype(int)
    print(d.assign(c=a).groupby(k).c.agg(["size", "mean", "sem"]).query("size > 7").round(2).T.to_string())
    x, slices = d.universe.to_numpy(), draws(len(d), np.random.default_rng(20261213), 10000, k)
    print("error of the clock itself from resampling slices: order 10 %.3f, order 6 %.3f" % tuple(line(x, d[c].to_numpy(), weights=slices).std() for c in ("age_10", "age_6")))
