"""The 60 LEGA-C fits at order 6 (the automatic order) against the same galaxies at order 10. Evaluates no model.

    ceridwen/.venv/bin/python results/legac-order6-2026-12-28/compare.py

Values: posterior medians of the summary table (C and N: weighted samples). change = order 6 - order 10. Clock effect: change of the least-squares
slope of age against Planck age of the universe over the same galaxies, bootstrap over galaxies within each end (10,000,
seed 20261213). Fit quality at one noise floor: chi2 of the median model of each fit with the measured error and the
order-10 fit's floor added in quadrature. Writes comparison.csv (galaxies), summary.csv (both ends) and
residuals.csv (mean spectrum residual of each end).
"""
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "scripts"), str(ROOT / "external/sedpy_jax")]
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
    """Mean over the galaxies of an end of the median (data - model) / model [per cent] in 4 A rest-frame bins."""
    edge = np.arange(4075, 4667, 4.0)
    out = {"rest": edge + 2}
    for end in ("near", "far"):
        for n in ("10", "6"):
            rows = []
            for t in d[d.end == end].itertuples():
                s = read(ROOT / getattr(t, "folder" + n))[1]
                m = s["mask"] > 0
                w, r = s["wavelength"][m] / (1 + t.z), 100 * (s["observed"] / s["posterior_q50"] - 1)[m]
                rows.append([np.median(r[(w >= a) & (w < a + 4)]) if ((w >= a) & (w < a + 4)).sum() > 3 else np.nan for a in edge])
            rows = np.array(rows)
            few = np.isfinite(rows).sum(0) < 10
            mean, se = np.nanmean(rows, 0), np.nanstd(rows, 0) / np.sqrt(np.maximum(np.isfinite(rows).sum(0), 1))
            out |= {f"{end}_{n}": np.where(few, np.nan, mean), f"{end}_{n}_se": np.where(few, np.nan, se)}
    return pd.DataFrame(out)


def table():
    new = {p.parent.name.split("-", 1)[1]: p.parent for run in ("pilot", "rest") for p in (HERE / run).glob("run/fits/**/ceridwen_derived_outputs.h5")}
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


if __name__ == "__main__":
    d = table()
    d.to_csv(HERE / "comparison.csv", index=False)
    stack(d).round(3).to_csv(HERE / "residuals.csv", index=False)
    near, far = (d[d.end == e].reset_index(drop=True) for e in ("near", "far"))
    pick = np.random.default_rng(20261213)
    i, j = pick.integers(0, len(near), (10000, len(near))), pick.integers(0, len(far), (10000, len(far)))
    out = []
    for k in (*PARAMETERS, "young", "lnz", "spec_chi2", "phot_chi2"):
        a, b = ((x[k + "_6"] - x[k + "_10"]).to_numpy() for x in (near, far))
        out.append((k, a.mean(), a[i].mean(1).std(), np.median(a), (a > 0).sum(), a.std(ddof=1), b.mean(), b[j].mean(1).std(), np.median(b), (b > 0).sum(), b.std(ddof=1),
                    b.mean() - a.mean(), (b[j].mean(1) - a[i].mean(1)).std()))
    t = pd.DataFrame(out, columns=["quantity", "near", "near_se", "near_median", "near_up", "near_sd", "far", "far_se", "far_median", "far_up", "far_sd", "far_minus_near", "error"]).set_index("quantity")
    t.round(4).to_csv(HERE / "summary.csv")
    print(t.round(3).to_string())
    x = np.concatenate([near.universe.to_numpy()[i], far.universe.to_numpy()[j]], 1)
    xc = x - x.mean(1, keepdims=True)
    slope = {}
    for n in ("_10", "_6"):
        y = np.concatenate([near["age" + n].to_numpy()[i], far["age" + n].to_numpy()[j]], 1)
        slope[n] = (np.polyfit(np.r_[near.universe, far.universe], np.r_[near["age" + n], far["age" + n]], 1)[0], (xc * y).sum(1) / (xc ** 2).sum(1))
        print("slope of the 60, order", n[1:], "%.3f +- %.3f" % (slope[n][0], slope[n][1].std()))
    print("change of the slope %+.3f +- %.3f" % (slope["_6"][0] - slope["_10"][0], (slope["_6"][1] - slope["_10"][1]).std()))
    print("mean age change of all 60 %+.3f; in own sigma, median %.2f, |shift|>1 sigma: %d" % (
        (d.age_6 - d.age_10).mean(), ((d.age_6 - d.age_10) / d.age_err_10).median(), ((d.age_6 - d.age_10).abs() > d.age_err_10).sum()))
    print("young cut (over 10 % in the last Gyr) at order 6:", d.target[d.young_6 >= .1].tolist(), "ess min", d.ess_6.min())
    kept = d[d.young_6 < .1]
    print("slopes without it %.3f %.3f" % tuple(np.polyfit(kept.universe, kept[c], 1)[0] for c in ("age_10", "age_6")))
    full = pd.read_csv(ROOT / "results/legac-cosmos2020-prep-2026-12-24/ages.csv")
    full = full[(full.young < .1) & full.on2020]
    print("error of the same slope change with all %d clock galaxies: %.3f" % (len(full), (d.age_6 - d.age_10).std() / len(full) ** .5 / full.universe.std()))
    print("older than the Planck universe: order 10, order 6", {e: (int((x.age_10 > x.universe).sum()), int((x.age_6 > x.universe).sum())) for e, x in d.groupby("end")})
    z = d.lnz_6 - d.lnz_10
    print("ln Z prefers order 6 by over 5:", int((z > 5).sum()), "order 10 by over 5:", int((z < -5).sum()))
