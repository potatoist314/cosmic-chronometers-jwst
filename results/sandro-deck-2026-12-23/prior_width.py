"""Clock value at other widths of the star formation history prior, from stored fits (reweighted, no refit).

Each sample's weight is multiplied by the ratio of the new Student-t prior (2 degrees of freedom) to the fitted one
(0.3 dex) over the 13 log SFR ratios; the galaxy's age is the weighted median of the mass-weighted age. Errors: 4000
bootstrap resamples of the galaxies, seed 20261213. `ess_min` below about 100 (0.15 and 0.6 dex) is too few to use.

Usage, in the project root: ceridwen/.venv/bin/python results/sandro-deck-2026-12-23/prior_width.py > results/sandro-deck-2026-12-23/prior_width.csv
"""
import glob
from multiprocessing import Pool

import h5py
import numpy as np
import pandas as pd
from astropy.cosmology import Planck18
from scipy.stats import t as student

WIDTHS = [.15, .2, .25, .3, .35, .4, .45, .5, .6]
EDGES = np.array([0, .03, *np.geomspace(.1, .85 * 15, 12), 15.])  # Gyr
BIN, CENTRE = np.diff(EDGES), (EDGES[1:] + EDGES[:-1]) / 2


def log_prior(r, s):  # truncated at 3 dex, as in the fits
    return (student.logpdf(r / s, 2) - np.log(s) - np.log(student.cdf(3 / s, 2) - student.cdf(-3 / s, 2))).sum(1)


def weighted_median(x, w):
    o = np.argsort(x)
    c = np.cumsum(w[o])
    return np.interp(.5, c / c[-1], x[o])


def ages(path):
    with h5py.File(path) as h:
        w, r = h["samples/log_weights"][:], h["samples/logsfr_ratios"][:]
    w = np.exp(w - w.max())
    w /= w.sum()
    keep = w > 1e-14
    w, r = w[keep], r[keep]
    mass = 10 ** -np.concatenate([np.zeros((len(r), 1)), np.cumsum(r, 1)], 1) * BIN
    age = mass @ CENTRE / mass.sum(1)
    base, out = log_prior(r, .3), []
    for s in WIDTHS:
        q = w * np.exp(log_prior(r, s) - base)
        out.append((weighted_median(age, q), q.sum() ** 2 / (q ** 2).sum()))
    return out


def clock(survey, z, paths, samples):
    with Pool(8) as pool:
        x = np.array(pool.map(ages, paths))
    cosmic, rng = Planck18.age(np.asarray(z, float)).value, np.random.default_rng(20261213)
    for name, keep in samples.items():
        keep = np.asarray(keep, bool)
        t, n = cosmic[keep], keep.sum()
        pick = rng.integers(0, n, (4000, n))
        tb = t[pick] - t[pick].mean(1, keepdims=True)
        for i, s in enumerate(WIDTHS):
            y, ess = x[keep][:, i, 0], x[keep][:, i, 1]
            error = ((tb * y[pick]).sum(1) / (tb ** 2).sum(1)).std()
            print(f"{survey},{name},{n},{s},{np.polyfit(t, y, 1)[0]:.3f},{error:.3f},{np.median(y):.2f},{ess.min():.0f},{np.percentile(ess, 5):.0f}", flush=True)


def fits(*patterns):
    return {p.split("/")[-2]: p for g in patterns for p in glob.glob(f"results/{g}/ceridwen_result.h5", recursive=True)}


if __name__ == "__main__":
    print("survey,sample,n,width,clock,error,median_age,ess_min,ess_p5")
    d = pd.read_csv("results/sdss-500-2026-11-26/validation.csv")
    f = fits("sdss-500-2026-11-26/**/fits/age15*/*")
    clock("SDSS", d.z, [next(p for k, p in f.items() if k == t or k.endswith(f"-{t}")) for t in d.target.astype(str)], {"all": np.ones(len(d))})
    d = pd.read_csv("results/desi-30-prep-2026-12-22/parameters.csv", dtype={"targetid": str})
    f = fits("desi-30-prep-2026-12-22/run-*/fits/*/*")
    clock("DESI", d.z, [next(p for p in f.values() if t in p) for t in d.targetid],
          {"all": np.ones(len(d)), "young cut": d.mass_fraction_last_1gyr < .1})
    d = pd.read_csv("results/legac-bad-data-prep-2026-12-22/ages_546.csv")
    f = {}  # the refits come last and replace the first fits
    for run in ("legac-dr3-cn-free-age15-2026-11-29", "legac-199-2026-12-21", "legac-bad-data-prep-2026-12-22"):
        f |= {k.split("-", 1)[1]: p for k, p in fits(f"{run}/**").items()}
    clock("LEGA-C", d.z, [f[t] for t in d.target], {"347": d.new_in_347, "515": d.new_in_young_cut})
