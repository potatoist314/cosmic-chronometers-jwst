"""Where the stellar model misses in every survey: mean (data - model) / model in the rest frame. No new fits.

    ceridwen/.venv/bin/python results/population-trends-2027-01-01/residuals.py
The model is the median prediction of each fit with its free continuum polynomial. 5 A bins, mean over galaxies of the median
in the bin; errors from the scatter between galaxies. Writes residuals.csv.
"""
from concurrent.futures import ProcessPoolExecutor

import h5py
import warnings

import numpy as np
import pandas as pd
from trends import HERE, ROOT

warnings.filterwarnings("ignore", category=RuntimeWarning)  # bins outside a survey
EDGE = np.arange(3520, 7100, 5.0)


def one(job):
    folder, z = job
    with h5py.File(ROOT / folder / "ceridwen_derived_outputs.h5") as h:
        s = {k: h[f"spectrum/{k}"][:] for k in ("wavelength", "mask", "observed", "posterior_q50")}
    m = s["mask"] > 0
    w, r = s["wavelength"][m] / (1 + z), 100 * (s["observed"] / s["posterior_q50"] - 1)[m]
    i = np.digitize(w, EDGE) - 1
    return [np.nanmedian(r[i == k]) if (i == k).sum() > 2 else np.nan for k in range(len(EDGE) - 1)]


if __name__ == "__main__":
    t = pd.read_csv(HERE / "sample.csv", dtype={"target": str})
    out = {"rest": EDGE[:-1] + 2.5}
    with ProcessPoolExecutor(6) as pool:
        for s in ("desi", "sdss", "gama", "legac", "jwst"):
            g = t[t.arm == s]
            a = np.array(list(pool.map(one, zip(g.folder, g.z), chunksize=16)))
            n = np.isfinite(a).sum(0)
            lo, hi = np.nanpercentile(a, [2, 98], axis=0)
            a = np.clip(a, lo, hi)
            keep = n >= .5 * len(g)
            out[s] = np.where(keep, np.nanmean(a, 0), np.nan)
            out[s + "_err"] = np.where(keep, np.nanstd(a, 0) / np.sqrt(np.maximum(n, 1)), np.nan)
            g2 = (g.z > g.z.median()).to_numpy()
            out[s + "_near"], out[s + "_far"] = (np.where(keep, np.nanmean(a[q], 0), np.nan) for q in (~g2, g2))
    o = pd.DataFrame(out)
    o.to_csv(HERE / "residuals.csv", index=False, float_format="%.4g")
    k = ["desi", "sdss", "gama", "legac", "jwst"]
    print(o[k].corr(min_periods=40).round(2).to_string())
    print(o[k].std().round(2).to_string())
    print("near against far", {s: round(o[s + "_near"].corr(o[s + "_far"]), 2) for s in k})
    o["mean"] = o[["desi", "sdss", "gama"]].mean(axis=1)
    print(o.loc[o["mean"].abs().sort_values(ascending=False).index[:25], ["rest", *k]].sort_values("rest").round(2).to_string())
