"""LEGA-C input of scripts/clock_covariance.py, read from the stored fits (no new fits).

    nice -n 5 ceridwen/.venv/bin/python results/legac-systematics-2026-12-26/inputs.py

Writes galaxies.csv (495 galaxies on COSMOS2020; `clock` marks the 468 of the paper) and pairs.csv (the age of the same
galaxy under two analyses, one block of rows per effect).
"""
import glob
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from astropy.table import Table
from scipy.stats import t as student

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "results/sandro-deck-2026-12-23")]
import prior_width as prior  # noqa: E402

REVIEW = ROOT / "results/fit-review-2026-12-24"
RUNS = ("legac-dr3-cn-free-age15-2026-11-29", "legac-199-2026-12-21", "legac-bad-data-prep-2026-12-22",
        "legac-cosmos2020-prep-2026-12-24")  # later runs replace earlier ones


def mass_ages(ratios):
    mass = 10 ** -np.concatenate([np.zeros((len(ratios), 1)), np.cumsum(ratios, 1)], 1) * prior.BIN
    return mass @ prior.CENTRE / mass.sum(1)


def age_prior():
    """Density of the mass-weighted age under the fitted prior, on 0.25 Gyr cells."""
    u = np.random.default_rng(20261226).uniform(student.cdf(-10, 2), student.cdf(10, 2), (200000, 13))
    h, e = np.histogram(mass_ages(student.ppf(u, 2) * .3), np.linspace(0, 15, 61), density=True)
    return (e[1:] + e[:-1]) / 2, np.maximum(h, 1e-4)


def reweighted(path, noise_power, mean_power, age_grid):
    """Median age of one stored posterior under other priors, and with a smaller weight of the data."""
    with h5py.File(path) as h:
        lw, r, like = (h[f"samples/{k}"][:] for k in ("log_weights", "logsfr_ratios", "log_likelihoods"))
    keep = lw - lw.max() > -90
    lw, r, like = lw[keep], r[keep], like[keep]
    age, base = mass_ages(r), prior.log_prior(r, .3)
    learned = np.r_[np.full(10, .45), np.full(3, .225)]
    change = {"0.3": 0, "0.2": prior.log_prior(r, .2) - base, "0.5": prior.log_prior(r, .5) - base,
              "learned": prior.log_prior(r / learned * .3, .3) - np.log(learned / .3).sum() - base,
              "flat": -np.log(np.interp(age, *age_grid)), "half": -.5 * like, "equal": (noise_power - 1) * like,
              "constant": (mean_power - 1) * like}
    out = {}
    for name, c in change.items():
        q = lw + c
        out[name] = prior.weighted_median(age, np.exp(q - q.max()))
    return out


def stored(pattern):
    out = {}
    for p in sorted(glob.glob(str(ROOT / f"results/{pattern}/*/ceridwen_derived_outputs.h5"))):
        with h5py.File(p) as h:
            names = [n.decode() for n in h["summary/parameter"][:]]
            out[p.split("/")[-2].split("-", 1)[1]] = h["summary/q50"][:][[n.startswith("mass-weighted age") for n in names]][0]
    return pd.Series(out)


if __name__ == "__main__":
    d = pd.read_csv(ROOT / "results/legac-cosmos2020-prep-2026-12-24/ages.csv")
    d = d[d.on2020 & (~d.refit | ((d.finite20 == True) & (d.passed20 == True)))]  # noqa: E712
    look = []
    for folder, new in (("legac", False), ("legac-2020", True)):
        g = pd.read_csv(REVIEW / folder / "galaxies.csv")
        look.append(pd.DataFrame({"target": g.target.str.split("-", n=1).str[1], "refit": new, "sn": g.sn,
                                  "velocity_offset": g.velocity_offset, "log_mass": g.logmass, "alpha_fe": g.afe}))
    d = d.merge(pd.concat(look), on=["target", "refit"], how="left", validate="one_to_one")
    v = pd.read_csv(REVIEW / "verdicts.csv").query("survey == 'legac'")
    old = dict(zip(v.target.str.split("-", n=1).str[1], (v.photometry == "yes") & (v.spectrum == "yes")))
    v = pd.concat(pd.read_csv(p, sep="\t", header=None) for p in sorted((REVIEW / "legac-2020").glob("eye-*.tsv")))
    new = dict(zip(v[1].str.split("-", n=1).str[1], (v[2] == "yes") & (v[3] == "yes")))
    d["no_visible_misfit"] = [bool((new if r else old)[t]) for t, r in zip(d.target, d.refit)]
    c = Table.read(ROOT / "data/raw/legac_dr3/legac_DR3.fits", hdu=1)
    sigma = dict(zip((str(s, "ascii").strip() if isinstance(s, bytes) else str(s).strip() for s in c["SPECT_ID"]), np.asarray(c["SIGMA_STARS_PRIME"], float)))
    d["log_dispersion"] = np.log10(d.target.map(sigma))
    d["group"] = d.target.str.split("_").str[0]
    d["clock"] = d.young < .1
    d["inside_cosmos2025"], d["original_sample"] = d.refit, d.new_in_347
    cols = ["target", "z", "group", "age", "young", "clock", "sn", "velocity_offset", "log_dispersion", "log_mass", "alpha_fe",
            "no_visible_misfit", "inside_cosmos2025", "original_sample"]
    d[cols].to_csv(HERE / "galaxies.csv", index=False, float_format="%.6g")
    k = d[d.clock].set_index("target")

    paths = {}
    for run in RUNS:
        paths |= {n.split("-", 1)[1]: p for n, p in prior.fits(f"{run}/**").items()}
    power = np.minimum(1, (np.percentile(k.sn, 10) / k.sn) ** 2)
    grid = age_prior()
    w = pd.DataFrame({t: reweighted(paths[t], power[t], power.mean(), grid) for t in k.index}).T

    pairs = {"prior_width": (w["0.2"], w["0.5"]), "prior_learned": (w["0.3"], w["learned"]), "prior_flat_age": (w["0.3"], w["flat"]),
             "half_information": (w["0.3"], w["half"]), "noise_trend": (w["constant"], w["equal"])}
    a = pd.read_csv(ROOT / "results/legac-cosmos2020-prep-2026-12-24/ages.csv").set_index("target")
    both = a[a.refit & (a.finite20 == True) & (a.passed20 == True) & (a.old_young < .1)]  # noqa: E712
    pairs["photometry_catalogue"] = both.old_age, both.age20
    fixed, narrow = (stored(p) for p in ("legac-break-fixed-grid-2026-11-24/run/fits/b_age15", "legac-wide-clock/narrow?/run/fits/narrow15"))
    free = stored("legac-dr3-cn-free-age15-2026-11-29/*/run/fits/dr3_cn_free_age15")
    planck = stored("legac-dr3-2026-11-11/window-194/run/fits/dr3_cn_free_w")
    wide = pd.concat([stored(f"legac-wide-clock/{p}/run/fits/wide15") for p in ("pilot", "part*")])
    pairs |= {
        "carbon_nitrogen": (fixed, free), "blue_limit_3850": (fixed, stored("legac-break-fixed-grid-2026-11-24/run/fits/c_age15_break")),
        "blue_limit_3604": (narrow, stored("legac-wide-clock/blue?/run/fits/blue15")), "noise_floor": (fixed, narrow),
        "age_limit_10": (fixed, stored("legac-full-range-test-2026-11-24/run/fits/e_window_age10")),
        "carbon_bands_masked": (planck, stored("carbon-mask-window-2026-11-13/window-194/run/fits/dr3_mask_w")),
        "all_wavelengths": (free, wide[~wide.index.duplicated()])}
    cheng = pd.read_csv(ROOT / "results/chronometer-results/Cheng2025-matches.csv", comment="#").set_index("target").age_gyr
    pairs["alf_ages"] = k.age, cheng
    pairs["polynomial_order"] = k.age, stored("legac-order6-2026-12-28/*/run/fits/order_auto")
    rows = []
    for name, (x, y) in pairs.items():
        j = pd.concat([x.rename("before"), y.rename("after")], axis=1, join="inner").dropna()
        j = j.assign(effect=name, z=a.z.reindex(j.index), group=j.index.str.split("_").str[0]).dropna()
        if name == "polynomial_order":  # the age change jumps between redshift slices of 0.01, so slices are resampled and not slit masks
            j["group"] = (j.z / .01).astype(int)
        rows.append(j.rename_axis("target").reset_index())
        print(name, len(j))
    pd.concat(rows)[["effect", "target", "z", "group", "before", "after"]].to_csv(HERE / "pairs.csv", index=False, float_format="%.6g")
    print(len(d), int(d.clock.sum()), d[d.clock].isna().sum().to_dict(), int(k.no_visible_misfit.sum()))
