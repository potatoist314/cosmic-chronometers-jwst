"""SDSS, GAMA, JWST and DESI input of scripts/clock_covariance.py, read from the stored fits (no new fits).

    nice -n 5 ceridwen/.venv/bin/python results/survey-systematics-2026-12-26/inputs.py sdss gama jwst desi

Writes <survey>/galaxies.csv (the accepted sample) and <survey>/pairs.csv (the age of the same galaxy under two analyses, one
block of rows per effect), with the definitions of results/legac-systematics-2026-12-26/inputs.py. Ages are the stored
posterior medians. DESI is the full run at polynomial order 18 (results/desi-full-2026-12-26, one row per galaxy in ages.csv). Then, per survey:

    nice -n 5 ceridwen/.venv/bin/python scripts/clock_covariance.py results/survey-systematics-2026-12-26/desi/survey.json

The one definition that differs from LEGA-C is the signal-to-noise trend. The signal-to-noise ratio is that of the fitted pixels,
and the comparison is with the same weights shuffled between the galaxies. LEGA-C gives no change with this definition either
(+0.02 +- 0.04).
"""
import glob
import sys
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from astropy.table import Table
from scipy.cluster.hierarchy import fcluster, linkage
from scipy.interpolate import PchipInterpolator
from scipy.stats import t as student

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "results/sandro-deck-2026-12-23")]
from prior_width import log_prior, weighted_median  # noqa: E402

REVIEW = ROOT / "results/fit-review-2026-12-24"


def mass_ages(ratios, edges):
    mass = 10 ** -np.concatenate([np.zeros((len(ratios), 1)), np.cumsum(ratios, 1)], 1) * np.diff(edges)
    return mass @ ((edges[1:] + edges[:-1]) / 2) / mass.sum(1)


def age_prior(edges):
    """Density of the mass-weighted age under the fitted prior, on 60 cells."""
    u = np.random.default_rng(20261226).uniform(student.cdf(-10, 2), student.cdf(10, 2), (200000, len(edges) - 2))
    h, e = np.histogram(mass_ages(student.ppf(u, 2) * .3, edges), np.linspace(0, edges[-1], 61), density=True)
    return (e[1:] + e[:-1]) / 2, np.maximum(h, 1e-4)


def reweighted(path, power, powers, grid):
    """Median age of one stored posterior under other priors, and with a smaller weight of the data.

    `equal` has the weight of this galaxy at the common signal-to-noise. `shuffled` is the mean over the weights `powers` of the
    whole sample: every galaxy then loses the same information on average, without a trend in redshift."""
    with h5py.File(path) as h:
        lw, r, like = (h[f"samples/{k}"][:] for k in ("log_weights", "logsfr_ratios", "log_likelihoods"))
        edges = h["model/sfh_times_yr"][:] / 1e9
    keep = lw - lw.max() > -90
    lw, r, like = lw[keep], r[keep], like[keep]
    age, base = mass_ages(r, edges), log_prior(r, .3)
    change = {"0.3": 0, "0.2": log_prior(r, .2) - base, "0.5": log_prior(r, .5) - base, "flat": -np.log(np.interp(age, *grid)),
              "half": -.5 * like, "equal": (power - 1) * like}
    out = {}
    for name, c in change.items():
        q = lw + c
        q = np.exp(q - q.max())
        out[name], out["ess " + name] = weighted_median(age, q), q.sum() ** 2 / (q ** 2).sum()
    nodes = np.geomspace(powers.min(), 1, 13)
    medians = [weighted_median(age, np.exp(q - q.max())) for q in (lw + (n - 1) * like for n in nodes)]
    out["shuffled"] = PchipInterpolator(np.log(nodes), medians)(np.log(powers)).mean()
    return out


def paths(*patterns):
    """Fit folders by the last part of the galaxy name; later patterns replace earlier ones."""
    found = [p for pattern in patterns for p in sorted(glob.glob(str(ROOT / f"results/{pattern}/*/ceridwen_derived_outputs.h5")))]
    return {key(p.split("/")[-2]): Path(p).parent for p in found}


def key(folder):
    """0441-51868-0579 of an SDSS folder, the number of a GAMA or DESI folder, Archive-1302 of a JWST folder."""
    parts = folder.split("-")
    return "-".join(parts[1:]) if len(parts) > 3 else "-".join(parts[-2:]) if parts[-2] in ("Archive", "DeepDive") else parts[-1]


def pixel_sn(folder):
    """Median signal-to-noise ratio of the fitted pixels, which sets the weight of the spectrum in the fit."""
    with h5py.File(folder / "ceridwen_result.h5") as h:
        o = h["obs/spectrum"]
        used = o["mask"][:].astype(bool)
        return np.median(o["flux"][:][used] / o["uncertainty"][:][used])


def stored(*patterns):
    return median_ages(paths(*patterns))


def median_ages(folders):
    out = {}
    for name, p in folders.items():
        with h5py.File(p / "ceridwen_derived_outputs.h5") as h:
            names = [n.decode() for n in h["summary/parameter"][:]]
            out[name] = h["summary/q50"][:][[n.startswith("mass-weighted age") for n in names]][0]
    return pd.Series(out)


def sample(folder, table=None):
    """Accepted sample of a survey: the reviewed fits, their ages and the result by eye."""
    g = pd.read_csv(table or REVIEW / folder / "galaxies.csv")
    g["target"] = g.target.map(key)
    g = g.set_index("target")
    folders = {t: ROOT / f for t, f in g.folder.items()}
    out = pd.DataFrame({"z": g.z, "age": median_ages(folders), "young": g["share_1gyr"], "sn": pd.Series({t: pixel_sn(f) for t, f in folders.items()}),
                        "velocity_offset": g.velocity_offset,
                        "log_dispersion": np.log10(g.sigma_catalogue)})
    v = pd.read_csv(REVIEW / "verdicts.csv").query("survey == @folder")
    if len(v):
        out["no_visible_misfit"] = pd.Series(((v.photometry == "yes") & (v.spectrum == "yes")).values, v.target.map(key))
    return out, folders


def sdss():
    g, folders = sample("sdss")
    g["group"] = g.index.str.split("-").str[0]
    s = "sdss-noise-clock/"
    masked = stored("sdss-mask-nad-2026-11-24/run/fits/age15_nad")
    pairs = {
        "carbon_bands_masked": (masked, stored("sdss-carbon-mask-15gyr-2026-11-25/part-*/run/fits/age15_nad_carbon")),
        "photometry_catalogue": (masked, g.age),
        "sodium_masked": (stored("sdss-wide-fixed-age-2026-11-24/run/fits/age15"), masked),
        "sfh_bins": (g.age, stored("sdss-fine-old-bins-2026-11-27/run/fits/age15_nad_old8")),
        "same_wavelengths": (g.age, stored(s + "paired_cells/run/fits/paired")),
        "spectrum_correction": (g.age, stored(s + "full-correct*/run/fits/corrected_wide")),
        "narrow_range": (stored("sdss-wide-range-2026-11-24/run/fits/planck18"), stored("sdss-50-2026-11-24/run/fits/sdss")),
        "blue_part": (g.age, stored(s + "legac?/run/fits/highz")),
        "single_burst": (g.age, stored(s + "dedreal*/run/fits/delayed", s + "remaining_real/run/fits/delayed"))}
    c = pd.read_csv(ROOT / "results/chronometer-results/SDSS-literature.csv").set_index("target")
    for name in ("ELODIE", "MILES"):
        pairs[f"firefly_{name.lower()}"] = g.age, c[f"{name}_age_gyr"].where(c[f"{name}_age_gyr"] > 0)
    return g, folders, pairs


def gama():
    g, folders = sample("gama")
    c = pd.read_csv(ROOT / "data/raw/gama_hunt2026/targets.csv", dtype={"CATAID": str}).set_index("CATAID")
    g["group"] = c.sdss_plate.reindex(g.index).astype(int)
    s = "gama-hunt-clock/"
    pairs = {
        "photometry_catalogue": (g.age, stored(s + "swap*/run/fits/sdssphot")),
        "nuv_left_out": (g.age, stored(s + "nouv*/run/fits/nouv")),
        "nuv_catalogue": (g.age, stored(s + "galex/run/fits/galex")),
        "same_wavelengths": (g.age, stored(s + "paired_cells/run-t4/fits/paired")),
        "single_burst": (g.age, stored(s + "dedreal*/run/fits/delayed")),
        "magphys": (g.age, (10 ** (c.agem_percentile50 - 9)).where(c.agem_percentile50 > 0))}
    return g, folders, pairs


def jwst():
    g, folders = sample("jwst")
    c = pd.read_csv(ROOT / "data/processed/jwst_ito2026/summary.csv").set_index("target").loc[g.index]
    g["field"] = fcluster(linkage(c[["ra", "dec"]], "single"), 1.5, "distance")  # 7 survey fields, too few to resample as groups
    mass = {}
    for s in ("Archive", "DeepDive"):
        t = Table.read(ROOT / f"data/raw/jwst_ito2026/{s}_SEPphot/{s}_QG.fits")
        mass |= {f"{s}-{i}": m for i, m in zip(t["id"], np.asarray(t["stellar_mass_bg"], float))}
    g["log_mass"] = g.index.map(mass)
    g = g.drop(columns="log_dispersion")
    s = "jwst-fixed-clock/"
    stars = stored(s + "stellar?/run/fits/stellar")
    gas = stars.copy()
    gas.update(stored(s + "gas18/run/fits/gas18"))
    dust = gas.copy()
    dust.update(stored(s + "dust6/run/fits/dust25"))
    long = stored(s + "edge-check-16/run/fits/base_1500_a", s + "edge-check-a/run/fits/base_1500_a")
    pairs = {
        "line_redshifts": (g.age, gas), "line_redshifts_gas_tied": (g.age, stars),
        "resolution": (g.age, stored(s + "resolution-p*/run/fits/R13")), "dust_limit": (gas, dust),
        "sampler_effort": (stars.where(~stars.index.isin(stored(s + "gas18/run/fits/gas18").index), gas), long),
        "sfh_bins": (long, stored(s + "edge-check-16/run/fits/recent_1500_a", s + "edge-check-a/run/fits/recent_1500_a")),
        "prior_1dex": (g.age, stored(s + "burst-p*/run/fits/wide5")),
        "single_burst": (gas, stored(s + "*starded*/run/fits/starded"))}
    return g, folders, pairs


def desi():
    run = ROOT / "results/desi-full-2026-12-26"
    g, folders = sample("desi-full", run / "ages.csv")
    t, eye, sky = (pd.read_csv(run / f, dtype={"targetid": str}).set_index("targetid").loc[g.index] for f in ("ages.csv", "eye.csv", "candidates.csv"))
    g["no_visible_misfit"] = (eye.photometry == "yes") & (eye.spectrum == "yes")
    g["log_mass"], g["log_fibre"], g["log_sn"] = t.logm, np.log10(t.aperture_scale), np.log10(t.snr_wide)
    g["not_young"], g["nearest"] = g.young < .1, g.z < .15
    g["group"] = sky.healpix.astype(int)
    long = stored(*(f"desi-long-range-2026-12-29/{part}/run/fits/desi_cn_free_age15_long" for part in ("proof", "long-*")))
    pairs = {"polynomial_order": (stored("desi-30-prep-2026-12-22/run-*/fits/desi_cn_free_age15_wide"), g.age), "long_range": (g.age, long)}
    return g, folders, pairs


if __name__ == "__main__":
    for name in sys.argv[1:]:
        g, folders, pairs = globals()[name]()
        with h5py.File(next(iter(folders.values())) / "ceridwen_result.h5") as h:
            grid = age_prior(h["model/sfh_times_yr"][:] / 1e9)
        power = np.minimum(1, (np.percentile(g.sn, 10) / g.sn) ** 2)
        w = pd.DataFrame({t: reweighted(folders[t] / "ceridwen_result.h5", power[t], power.to_numpy(), grid) for t in g.index}).T
        pairs = {"prior_width": (w["0.2"], w["0.5"]), "prior_flat_age": (w["0.3"], w["flat"]), "half_information": (w["0.3"], w["half"]),
                 "noise_trend": (w["shuffled"], w["equal"])} | pairs
        rows = []
        for effect, (x, y) in pairs.items():
            j = pd.concat([x.rename("before"), y.rename("after")], axis=1, join="inner").dropna()
            j = j.assign(effect=effect, z=g.z.reindex(j.index), **({"group": g.group.reindex(j.index)} if "group" in g else {}))
            rows.append(j.rename_axis("target").reset_index())
            print(name, effect, len(j))
        (HERE / name).mkdir(exist_ok=True)
        pd.concat(rows).to_csv(HERE / name / "pairs.csv", index=False, float_format="%.6g")
        g.rename_axis("target").to_csv(HERE / name / "galaxies.csv", float_format="%.6g")
        print(name, len(g), "missing", g.isna().sum()[lambda s: s > 0].to_dict(),
              "smallest effective sample size", w.filter(like="ess ").min().round(0).to_dict(), "median age", w["0.3"].median().round(2), g.age.median())
