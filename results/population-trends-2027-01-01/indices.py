"""Line strengths measured on the observed spectra, without a stellar population model. No new fits.

    ceridwen/.venv/bin/python results/population-trends-2027-01-01/indices.py

Lick bands (http://astro.wsu.edu/worthey/html/index.table.html, air), moved to vacuum. Every spectrum is first smoothed to the same total
width of 380 km/s (stars plus instrument), so a galaxy with a larger dispersion does not get weaker lines from broadening.
Masked pixels are filled by interpolation; a band with more than 15 % of its pixels masked is left out.
Mg b follows magnesium, Fe5270 iron, CN2 nitrogen and carbon, C4668 carbon. Writes indices.csv.
"""
from concurrent.futures import ProcessPoolExecutor

import h5py
import numpy as np
import pandas as pd
from specutils.utils.wcs_utils import air_to_vac
from trends import HERE, ROOT, fit
import astropy.units as u

C = 299792.458
TOTAL = 380.0
BANDS = {"Mgb": ("ew", (5142.625, 5161.375), (5160.125, 5192.625), (5191.375, 5206.375)),
         "Fe5270": ("ew", (5233.15, 5248.15), (5245.65, 5285.65), (5285.65, 5318.15)),
         "C4668": ("ew", (4611.5, 4630.25), (4634.0, 4720.25), (4742.75, 4756.5)),
         "CN2": ("mag", (4083.875, 4096.375), (4142.125, 4177.125), (4244.125, 4284.125)),
         "Fe4383": ("ew", (4359.125, 4370.375), (4369.125, 4420.375), (4442.875, 4455.375))}
VAC = {k: (v[0], *[tuple(air_to_vac(np.array(b) * u.AA).value) for b in v[1:]]) for k, v in BANDS.items()}


def smooth(v, sigma_pix):
    """Gaussian smoothing with a width that changes slowly along a grid of equal velocity steps."""
    n = int(np.ceil(4 * sigma_pix.max()))
    off = np.arange(-n, n + 1)
    i = np.clip(np.arange(len(v))[:, None] + off, 0, len(v) - 1)
    k = np.exp(-.5 * (off / sigma_pix[:, None]) ** 2)
    return (v[i] * k).sum(1) / k.sum(1)


def measure(w, f, kind, blue, line, red):
    mean = lambda b, y: np.trapezoid(y[(w >= b[0]) & (w <= b[1])], w[(w >= b[0]) & (w <= b[1])]) / np.ptp(w[(w >= b[0]) & (w <= b[1])])  # noqa: E731
    x1, x2 = sum(blue) / 2, sum(red) / 2
    y1, y2 = mean(blue, f), mean(red, f)
    cont = y1 + (y2 - y1) * (w - x1) / (x2 - x1)
    r = mean(line, f / cont)
    return (1 - r) * (line[1] - line[0]) if kind == "ew" else -2.5 * np.log10(r)


def one(job):
    arm, target, folder, z, sigma = job
    with h5py.File(ROOT / folder / "ceridwen_result.h5") as h:
        o = h["obs/spectrum"]
        w, f, e, m = (o[k][:] for k in ("wavelength", "flux", "uncertainty", "mask"))
        kind, value = o.attrs["instrument_kind"], o["instrument_value"][()]
        lsf = C / value / 2.3548 * np.ones(len(w)) if kind == "R_fwhm" else np.interp(w, o["instrument_wave"][:], value) / w * C
    with h5py.File(ROOT / folder / "ceridwen_derived_outputs.h5") as h:
        model = h["spectrum/posterior_q50"][:]
    good = m.astype(bool) & np.isfinite(f) & np.isfinite(e) & (e > 0)
    rest = w / (1 + z)
    f = f * C * 1e13 / w ** 2 * 1e5  # per Hz to per wavelength; the scale does not matter
    model = model * C * 1e13 / w ** 2 * 1e5
    e = e * C * 1e13 / w ** 2 * 1e5
    step = 30.0
    g = np.exp(np.arange(np.log(rest[good].min()), np.log(rest[good].max()), step / C))
    width = np.sqrt(np.maximum(TOTAL ** 2 - sigma ** 2 - np.interp(g, rest, lsf) ** 2, 30 ** 2)) / step
    d, q = (smooth(np.interp(g, rest[good], x[good]), width) for x in (f, model))
    rng = np.random.default_rng(1)
    noisy = [smooth(np.interp(g, rest[good], (f + e * rng.standard_normal(len(f)))[good]), width) for _ in range(12)]
    row = {"arm": arm, "target": target}
    for name, (kind, *b) in VAC.items():
        inside = (rest >= b[0][0]) & (rest <= b[2][1])
        line = [((rest >= x[0]) & (rest <= x[1])) for x in b]
        if b[0][0] < g[0] + 5 or b[2][1] > g[-1] - 5 or any(good[x].mean() < .85 if x.any() else True for x in line) or not inside.any():
            continue
        row |= {name: measure(g, d, kind, *b), name + "_model": measure(g, q, kind, *b), name + "_err": np.std([measure(g, n, kind, *b) for n in noisy])}
    return row


if __name__ == "__main__":
    t = pd.read_csv(HERE / "sample.csv", dtype={"target": str})
    main = t[t.arm != "jwst"]
    c = pd.read_csv(HERE / "checks.csv", dtype={"target": str})
    wide = c[c.arm == "legac_wide"]
    todo = pd.concat([main, wide])[["arm", "target", "folder", "z", "sigma_fit"]].itertuples(index=False, name=None)
    with ProcessPoolExecutor(6) as pool:
        o = pd.DataFrame(pool.map(one, list(todo), chunksize=16))
    o["MgFe"] = np.log10(o.Mgb.where(o.Mgb > .3) / o.Fe5270.where(o.Fe5270 > .3))
    o.to_csv(HERE / "indices.csv", index=False, float_format="%.5g")
    about = t[["target", "z", "log_sigma", "log_sn", "fibre", "afe", "feh", "zh", "cfe", "nfe", "age", "arm"]]
    for s in ("desi", "sdss", "gama", "legac"):
        g = about[about.arm == s].merge(o[o.arm == ("legac_wide" if s == "legac" else s)].drop(columns="arm"), on="target")
        print("\n", s, len(g))
        for y in ("Mgb", "Fe5270", "MgFe", "C4668", "CN2", "Fe4383"):
            if g[y].notna().sum() < 40:
                continue
            n, b, e, r = fit(g, y, "log_sigma", ("z", "log_sn"))
            k = g[["afe", "feh", "zh", "cfe", "nfe", "age", y]].corr("spearman")[y].drop(y)
            line = f"{y:7s} n {n} per dex of sigma {b:+.3f} +- {e:.3f} rho {r:+.2f}; median {g[y].median():.3f}; corr with fitted " + " ".join(f"{a} {v:+.2f}" for a, v in k.items())
            if y + "_model" in g:
                _, mb, me, _ = fit(g, y + "_model", "log_sigma", ("z", "log_sn"))
                line += f"; model line {mb:+.3f} +- {me:.3f}; data-model {(g[y] - g[y + '_model']).median():+.3f}"
            print(line)
