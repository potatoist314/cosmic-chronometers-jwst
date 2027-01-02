"""The same SDSS galaxies at polynomial order 35 (one order per 100 A) and at order 10: ages, clock, other parameters, curves.

    nice -n 5 ceridwen/.venv/bin/python results/sdss-order35-2027-01-02/compare.py

Evaluates no model. Only calibration_order differs between the two fits. Ages: posterior median of the mass weighted age,
cosmology independent bins. Clock: least-squares slope of age against the Planck 2018 age of the Universe (1 = clock).
Errors: 10,000 resamples of galaxies, each with both of its ages, seed 20270102; they hold the scatter between galaxies and
no systematic error. Fit quality at one noise floor: chi2 per pixel of both median models with the measured error and the
order-10 fit's floor in quadrature. curve_rms: rms of ln(P35/P10) about a straight line, in per cent.
Writes pairs.csv, changes.csv, clock.csv and curves.npz (ln P of both orders on a 5 A rest grid).
"""
import json
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from astropy.cosmology import Planck18

HERE = Path(__file__).resolve().parent
RESULTS = HERE.parent
REST = np.arange(3610., 7075., 5.)


def weighted(x, w, q=(.16, .5, .84)):
    i = np.argsort(x)
    c = np.cumsum(w[i])
    return np.interp(q, (c - w[i] / 2) / c[-1], x[i])


def read(folder):
    with h5py.File(folder / "ceridwen_derived_outputs.h5") as h:
        at = {p.decode(): i for i, p in enumerate(h["summary/parameter"][:])}
        lo, mid, hi = (h[f"summary/{k}"][:] for k in ("q16", "q50", "q84"))
        name = at["mass-weighted age [Gyr]"]
        out = {"order": int(h.attrs.get("calibration_order", 10)), "age": mid[name], "age_err": (hi[name] - lo[name]) / 2}
        for k in ("logzsol", "afe", "diffuse_tau_noll", "logmass", "sigma_smooth", "log_f_calib"):
            out[k] = mid[at[k]]
        out["scale"] = 1 + mid[at["calibration a_0"]]
        d = h["diagnostics"].attrs
        out |= {"phot_chi2": d["photometry_chi2"], "lnz": d["log_evidence"], "ess": d["posterior_weight_ess"]}
        edges, mass = h["sfh/lookback_time_gyr"][:], h["sfh/mass_fraction_draws"][:]
        run = np.concatenate([np.zeros((len(mass), 1)), np.cumsum(mass, 1)], 1)
        out["share_1gyr"] = np.median([np.interp(1., edges, m) for m in run])
        spec = {k: h[f"spectrum/{k}"][:] for k in ("wavelength", "mask", "observed", "uncertainty", "posterior_q50")}
        poly = h["calibration/polynomial_q50"][:]
    with h5py.File(folder / "ceridwen_result.h5") as r:
        w = np.exp(r["samples/log_weights"][:] - r["samples/log_weights"][:].max())
        for k in ("cfe", "nfe", "diffuse_delta"):
            out[k] = weighted(r[f"samples/{k}"][:].ravel(), w)[1]
        out["seconds"] = float(r["samples"].attrs["wall_time_s"])
    return out, spec, poly


def quality(s, floor):
    m = s["mask"] > 0
    e = np.hypot(s["uncertainty"], floor * np.abs(s["posterior_q50"]))[m]
    return float(np.mean(((s["observed"] - s["posterior_q50"])[m] / e) ** 2))


def slope(x, y):
    x = x - x.mean(-1, keepdims=True)
    return (x * y).sum(-1) / (x ** 2).sum(-1)


if __name__ == "__main__":
    z = pd.read_csv(RESULTS / "sdss-500-prep-2026-11-26/sample.csv").set_index("target").z
    old = {p.name.split("-", 1)[1]: p for p in RESULTS.glob("sdss-500-2026-11-26/*/fits/age15_nad/*")}
    new = {p.parent.name.split("-", 1)[1]: p.parent for p in HERE.glob("*/run/fits/age15_nad/*/ceridwen_derived_outputs.h5")}
    rows, curves = [], {"target": [], "p10": [], "p35": []}
    for t, folder in new.items():
        (a, sa, pa), (b, sb, pb) = read(old[t]), read(folder)
        floor, rest = np.exp(a["log_f_calib"]), sa["wavelength"] / (1 + z[t])
        m = (sa["mask"] > 0)
        assert np.array_equal(sa["mask"], sb["mask"]) and np.allclose(sa["observed"], sb["observed"]), t
        x, y = rest[m], np.log(pb / pa)[m]
        rows.append({"target": t, "z": z[t], "universe": Planck18.age(z[t]).value, "pixels": int(m.sum()),
                     **{k + "_10": v for k, v in a.items()}, **{k + "_35": v for k, v in b.items()},
                     "chi2_10": quality(sa, floor), "chi2_35": quality(sb, floor),
                     "curve_rms": 100 * np.std(y - np.polyval(np.polyfit(x, y, 1), x))})
        curves["target"].append(t)
        for k, p in (("p10", pa), ("p35", pb)):
            curves[k].append(np.interp(REST, rest, np.log(p / np.median(p[m])), np.nan, np.nan))
    d = pd.DataFrame(rows).sort_values("z")
    d.round(5).to_csv(HERE / "pairs.csv", index=False)
    np.savez_compressed(HERE / "curves.npz", rest=REST, **{k: np.array(v) for k, v in curves.items()})
    print("galaxies", len(d), "orders", d.order_10.value_counts().to_dict(), d.order_35.value_counts().to_dict(),
          f"seconds per fit {d.seconds_10.median():.0f} -> {d.seconds_35.median():.0f}")
    pick = np.random.default_rng(20270102).integers(0, len(d), (10000, len(d)))
    x = d.universe.to_numpy()
    rows = []
    for k in ("age", "age_err", "logzsol", "afe", "cfe", "nfe", "diffuse_tau_noll", "diffuse_delta", "logmass", "sigma_smooth", "log_f_calib", "scale", "share_1gyr", "phot_chi2", "chi2", "lnz"):
        a, b = d[k + "_10"].to_numpy(), d[k + "_35"].to_numpy()
        c = b - a
        near, far = d.z < .15, d.z >= .2
        rows.append((k, np.median(a), np.median(b), c.mean(), c[pick].mean(1).std(), c.std(ddof=1), int((c > 0).sum()), c[near].mean(), c[far].mean()))
    changes = pd.DataFrame(rows, columns=["quantity", "median_10", "median_35", "mean_change", "error", "scatter", "n_higher", "change_z<0.15", "change_z>0.2"]).round(3)
    changes.to_csv(HERE / "changes.csv", index=False)
    print(changes.to_string())
    rows = []
    for name, y in (("order 10", d.age_10), ("order 35", d.age_35), ("35 - 10", d.age_35 - d.age_10)):
        y = y.to_numpy()
        rows.append((name, len(d), slope(x, y), slope(x[pick], y[pick]).std()))
    clock = pd.DataFrame(rows, columns=["fit", "galaxies", "slope", "error"]).round(3)
    clock.to_csv(HERE / "clock.csv", index=False)
    print(clock.to_string())
    print("correlation of the age change with the change of", {k: round(float(np.corrcoef(d.age_35 - d.age_10, d[k + "_35"] - d[k + "_10"])[0, 1]), 2)
          for k in ("logzsol", "afe", "diffuse_tau_noll", "diffuse_delta", "log_f_calib")})
