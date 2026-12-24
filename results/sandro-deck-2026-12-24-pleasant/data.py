"""Data for the easier-to-read deck of 24 December 2026, from stored fits and images. No new fits.

Ages: mass weighted posterior medians, cosmology independent bins. Universe age: astropy Planck18.
Usage, in the project root: MPLBACKEND=Agg ceridwen/.venv/bin/python results/sandro-deck-2026-12-24-pleasant/data.py < /dev/null
"""
import glob
import sys
from multiprocessing import Pool
from pathlib import Path

import astropy.units as u
import h5py
import numpy as np
import pandas as pd
from astropy.cosmology import Planck18
from astropy.io import fits as pyfits
from astropy.table import Table
from PIL import Image
from specutils.utils.wcs_utils import air_to_vac

HERE = Path(__file__).resolve().parent
R = HERE.parent
OUT = HERE / "data"
sys.dont_write_bytecode = True
sys.path[:0] = [str(R / "sandro-deck-2026-12-23"), str(R.parent / "scripts")]
from prior_width import WIDTHS, ages, fits  # noqa: E402

universe = lambda z: Planck18.age(np.asarray(z, float)).value  # noqa: E731
PICTURED = ["M7_161004", "M20_79276", "M11_215585", "M12_97931", "M10_226316"]  # one per step of cosmic time


def slope(t, y, seed=20261213):
    pick = np.random.default_rng(seed).integers(0, len(t), (4000, len(t)))
    tb = t[pick] - t[pick].mean(1, keepdims=True)
    return *np.polyfit(t, y, 1), ((tb * y[pick]).sum(1) / (tb ** 2).sum(1)).std()


def legac():
    d = pd.read_csv(R / "legac-bad-data-prep-2026-12-22/ages_546.csv")
    d = pd.DataFrame(dict(target=d.target, z=d.z, universe_gyr=universe(d.z), age_gyr=d.new_age_gyr, kept=d.new_in_young_cut.astype(bool)))
    d.round(4).to_csv(OUT / "legac.csv", index=False)
    k = d[d.kept].copy()
    print("LEGA-C", len(k), "slope, intercept, error", slope(k.universe_gyr.to_numpy(), k.age_gyr.to_numpy()))
    k["step"] = pd.cut(k.universe_gyr, 5, labels=False)
    rng, rows = np.random.default_rng(20261224), []
    for (step, g), target in zip(k.groupby("step"), PICTURED):
        assert target in set(g.target)
        p = g[g.target == target].iloc[0]
        rows.append(dict(step=step + 1, n=len(g), z_min=g.z.min(), z_max=g.z.max(), universe_gyr=g.universe_gyr.median(),
                         age_gyr=g.age_gyr.median(), age_error=np.median(rng.choice(g.age_gyr, (10000, len(g))), axis=1).std(),
                         pictured=target, pictured_z=p.z, pictured_age_gyr=p.age_gyr))
    pd.DataFrame(rows).round(3).to_csv(OUT / "legac_steps.csv", index=False)
    print(pd.DataFrame(rows).round(2).to_string())


def desi():
    d = pd.read_csv(R / "desi-30-prep-2026-12-22/parameters.csv", dtype={"targetid": str}).sort_values("z")
    paths = {p.split("/")[-2]: p for p in glob.glob(str(R / "desi-30-prep-2026-12-22/run-*/fits/*/*/ceridwen_result.h5"))}
    age = [ages(next(p for k, p in paths.items() if t in k))[3][0] for t in d.targetid]
    q = "mass_weighted_age_gyr"
    d = pd.DataFrame(dict(targetid=d.targetid, z=d.z, universe_gyr=universe(d.z), age_gyr=age, age_p16=d[f"{q}_p16"], age_p84=d[f"{q}_p84"]))
    d["nearest_five"] = np.arange(len(d)) < 5
    d.round(4).to_csv(OUT / "desi.csv", index=False)
    print("DESI", len(d), slope(d.universe_gyr.to_numpy(), d.age_gyr.to_numpy()), "without five", slope(d.universe_gyr[5:].to_numpy(), d.age_gyr[5:].to_numpy()))
    s = pd.read_csv(R / "sdss-500-2026-11-26/validation.csv")
    column = next(k for k in ("mwage_q50", "age_q50", "mass_weighted_age_q50", "tmw_q50") if k in s)
    pd.DataFrame(dict(z=s.z, universe_gyr=universe(s.z), age_gyr=s[column])).round(4).to_csv(OUT / "sdss.csv", index=False)


def legac_snr(galaxy):
    """S/N per rest Angstrom, 4074.5 to 4666.1 A, from the DR3 spectrum."""
    import desi_noise_check as dnc
    target, z = galaxy
    t = Table.read(R.parent / f"data/raw/legac_dr3/sp/legac_{target}_v3.0.fits")[0]
    flux, error = np.ma.filled(t["FLUX"], np.nan), np.asarray(t["ERR"], float)
    good = (np.asarray(t["QUAL"]) != 1) & (error > 0) & np.isfinite(flux)
    return dnc.rest_snr(air_to_vac(np.asarray(t["WAVE"], float) * u.AA).value, flux, error, good, z)["snr_fit"]


def snr():
    noise = R / "desi-noise-check-2026-12-21"
    old = R / "snr-redshift-2026-12-22"
    keep = pd.read_csv(R / "legac-bad-data-prep-2026-12-22/ages_546.csv").query("new_in_young_cut")  # the galaxies of the clock
    with Pool(4) as pool:
        frames = [pd.DataFrame(dict(survey="LEGA-C", z=keep.z, snr=pool.map(legac_snr, list(zip(keep.target, keep.z))), window="fit"))]
    for name, path in dict(SDSS=noise / "sdss-snr.csv", GAMA=old / "gama-snr.csv", JWST=old / "jwst-snr.csv").items():
        d = pd.read_csv(path)
        frames.append(pd.DataFrame(dict(survey=name, z=d.z, snr=d.snr_fit, window="fit")))
    v = pd.read_csv(old / "vandels-snr.csv")
    far = v.z > 1.10  # VANDELS errors rescaled by the scatter of the whole spectrum, as in scripts/snr_redshift.py
    frames.append(pd.DataFrame(dict(survey="VANDELS", z=v.z, snr=np.where(far, v.snr_blue, v.snr_fit) / v.scatter_all, window=np.where(far, "blue", "fit"))))
    d = pd.concat(frames)
    d.round(4).to_csv(OUT / "snr.csv", index=False)
    print(d.groupby(["survey", "window"]).snr.agg(["size", "median"]).round(1).to_string())


def desi_noise():
    import desi_noise_check as dnc
    spectra = pd.read_csv(dnc.OUT / "desi-snr.csv")
    _, rows = dnc.desi_catalogue()
    z_term, spread = dnc.conversion(spectra, rows)
    _, drawn = dnc.count(rows, spectra.set_index("target").snr_fit, {}, z_term, spread)
    middle = [np.percentile(drawn[g.index], [16, 50, 84]) for _, g in rows.groupby("bin")]
    pd.DataFrame(middle, columns=["p16", "median", "p84"]).assign(z=(dnc.EDGES[:-1] + dnc.EDGES[1:]) / 2).round(3).to_csv(OUT / "snr_desi_bins.csv", index=False)
    shown = rows.sample(3000, random_state=20261221).index
    pd.DataFrame(dict(z=rows.z[shown], snr=np.asarray(drawn)[shown])).round(4).to_csv(OUT / "snr_desi_points.csv", index=False)
    print("DESI galaxies", len(rows), pd.read_csv(OUT / "snr_desi_bins.csv").to_string())


def spectrum(target="M10_226316"):
    path = glob.glob(str(R / f"legac-199-2026-12-21/part-*/run/fits/*/*-{target}/ceridwen_derived_outputs.h5"))[0]
    with h5py.File(path) as h:
        s = {k: h["spectrum"][k][:] for k in ("wavelength", "observed", "mask", "posterior_q50")}
        z = h.attrs["redshift"]
        print("spectrum", target, "z", z, "S/N", h.attrs["catalogue_sn"], "sigma", h.attrs["sigma_star_kms"], h.attrs["sigma_star_err"],
              "age 16/50/84", np.percentile(h["sfh/mass_weighted_age_gyr"][:], [16, 50, 84]))
    good = np.flatnonzero(s["observed"] > 0)
    keep = slice(good[0], good[-1] + 1)
    pd.DataFrame(dict(observed_vacuum_A=s["wavelength"][keep], rest_vacuum_A=s["wavelength"][keep] / (1 + z), flux_uJy=s["observed"][keep] * 1e29,
                      fitted=s["mask"][keep].astype(bool), model_uJy=np.where(s["mask"], s["posterior_q50"], np.nan)[keep] * 1e29)).to_csv(OUT / "spectrum.csv", index=False)


def images(half=67, size=804):
    """Hubble F814W, 4 arcsec across, sky set to black, asinh stretch, enlarged 6 times with Lanczos."""
    for target in PICTURED:
        d = pyfits.getdata(R.parent / f"data/raw/hst_f814w/{target}.fits").astype(float)
        n = d.shape[0] // 2
        edge = np.r_[d[:40].ravel(), d[-40:].ravel()]
        sky = np.nanmedian(edge)
        noise = 1.4826 * np.nanmedian(np.abs(edge - sky))
        d = d[n - half:n + half, n - half:n + half] - sky
        big = np.asarray(Image.fromarray(d.astype(np.float32)).resize((size, size), Image.LANCZOS))
        v = np.arcsinh(np.clip(big - noise, 0, None) / (4 * noise))
        Image.fromarray((255 * np.clip(v / np.nanpercentile(v, 99.97), 0, 1)).astype(np.uint8)[::-1]).save(OUT / f"{target}.png")


def prior_change():
    """Change of the slope from 0.2 to 0.5 dex, error from resampling the same galaxies at both widths. About 2 min."""
    keep = pd.read_csv(R / "legac-bad-data-prep-2026-12-22/ages_546.csv").query("new_in_young_cut")
    legac = {}
    for run in ("legac-dr3-cn-free-age15-2026-11-29", "legac-199-2026-12-21", "legac-bad-data-prep-2026-12-22"):
        legac |= {k.split("-", 1)[1]: p for k, p in fits(f"{run}/**").items()}
    d = pd.read_csv(R / "desi-30-prep-2026-12-22/parameters.csv", dtype={"targetid": str})
    s = pd.read_csv(R / "sdss-500-2026-11-26/validation.csv")
    desi, sdss = fits("desi-30-prep-2026-12-22/run-*/fits/*/*"), fits("sdss-500-2026-11-26/**/fits/age15*/*")
    rows = []
    for name, z, paths in (("DESI", d.z, [next(p for p in desi.values() if t in p) for t in d.targetid]),
                           ("LEGA-C", keep.z, [legac[t] for t in keep.target]),
                           ("SDSS", s.z, [next(p for k, p in sdss.items() if k == t or k.endswith(f"-{t}")) for t in s.target.astype(str)])):
        with Pool(8) as pool:
            age = np.array(pool.map(ages, paths))[:, :, 0][:, [WIDTHS.index(0.2), WIDTHS.index(0.5)]]
        rows.append((name, len(z), *slope(universe(z), age[:, 1] - age[:, 0])[::2]))
    pd.DataFrame(rows, columns=["survey", "n", "change", "error"]).round(3).to_csv(OUT / "prior_change.csv", index=False)


OUT.mkdir(exist_ok=True)
if __name__ == "__main__":
    legac(), desi(), snr(), desi_noise(), spectrum(), images(), prior_change()
