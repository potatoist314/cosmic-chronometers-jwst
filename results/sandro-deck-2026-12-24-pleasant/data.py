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
from prior_width import WIDTHS, ages, fits, weighted_median  # noqa: E402

universe = lambda z: Planck18.age(np.asarray(z, float)).value  # noqa: E731
PICTURED = ["M7_161004", "M20_79276", "M11_215585", "M12_97931", "M10_226316"]  # one per step of cosmic time
NOISE_TARGET = "1237667967496683658-2793-54271-0396"  # its age change is the middle one of the 12 nearest galaxies


def slope(t, y, seed=20261213):
    pick = np.random.default_rng(seed).integers(0, len(t), (4000, len(t)))
    tb = t[pick] - t[pick].mean(1, keepdims=True)
    return *np.polyfit(t, y, 1), ((tb * y[pick]).sum(1) / (tb ** 2).sum(1)).std()


def legac_paths():
    """The fit of each LEGA-C galaxy; the refits come last and replace the first fits."""
    paths = {}
    for run in ("legac-dr3-cn-free-age15-2026-11-29", "legac-199-2026-12-21", "legac-bad-data-prep-2026-12-22"):
        paths |= {k.split("-", 1)[1]: p for k, p in fits(f"{run}/**").items()}
    return paths


def legac():
    d = pd.read_csv(R / "legac-bad-data-prep-2026-12-22/ages_546.csv")
    paths = legac_paths()
    with Pool(8) as pool:  # weighted median of all samples, as on the prior slide; ages_546.csv has the median of 400 draws
        age = np.array(pool.map(ages, [paths[t] for t in d.target], chunksize=8))[:, WIDTHS.index(0.3), 0]
    d = pd.DataFrame(dict(target=d.target, z=d.z, universe_gyr=universe(d.z), age_gyr=age, kept=d.new_in_young_cut.astype(bool)))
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
    paths_legac = legac_paths()
    d = pd.read_csv(R / "desi-30-prep-2026-12-22/parameters.csv", dtype={"targetid": str})
    s = pd.read_csv(R / "sdss-500-2026-11-26/validation.csv")
    desi, sdss = fits("desi-30-prep-2026-12-22/run-*/fits/*/*"), fits("sdss-500-2026-11-26/**/fits/age15*/*")
    rows = []
    for name, z, paths in (("DESI", d.z, [next(p for p in desi.values() if t in p) for t in d.targetid]),
                           ("LEGA-C", keep.z, [paths_legac[t] for t in keep.target]),
                           ("SDSS", s.z, [next(p for k, p in sdss.items() if k == t or k.endswith(f"-{t}")) for t in s.target.astype(str)])):
        with Pool(8) as pool:
            age = np.array(pool.map(ages, paths))[:, :, 0][:, [WIDTHS.index(0.2), WIDTHS.index(0.5)]]
        rows.append((name, len(z), *slope(universe(z), age[:, 1] - age[:, 0])[::2]))
    pd.DataFrame(rows, columns=["survey", "n", "change", "error"]).round(3).to_csv(OUT / "prior_change.csv", index=False)


CELLS = np.arange(3400, 7300, 4.)  # rest Angstrom


def fitted(path):
    """Redshift, weighted median age and the rest wavelengths kept by the spectrum mask of one stored fit."""
    with h5py.File(path) as h:
        w, r = h["samples/log_weights"][:], h["samples/logsfr_ratios"][:]
        free = {n.decode() for n in h["model/param_names"][()]}
    with h5py.File(path.replace("ceridwen_result", "ceridwen_derived_outputs")) as h:
        z, edges = float(h.attrs["redshift"]), h["sfh/lookback_time_gyr"][:]
        rest, keep = h["spectrum/wavelength"][:] / (1 + z), h["spectrum/mask"][:].astype(bool)
    assert {"cfe", "nfe"} <= free, path
    mass = 10 ** -np.concatenate([np.zeros((len(r), 1)), np.cumsum(r, 1)], 1) * np.diff(edges)
    used, seen = (np.histogram(x, CELLS)[0] for x in (rest[keep], rest))
    return dict(target=path.split("/")[-2], z=z, age=weighted_median(mass @ ((edges[1:] + edges[:-1]) / 2) / mass.sum(1), np.exp(w - w.max())),
                oldest=round(edges[-1], 1), first=rest[keep].min(), last=rest[keep].max(), used=used > seen / 2)


def survey_paths():
    """The stored main fits of each survey."""
    legac = legac_paths()
    keep = pd.read_csv(R / "legac-bad-data-prep-2026-12-22/ages_546.csv").query("new_in_young_cut").target
    return {"GAMA": [p for r in ("pilot", "part*") for p in fits(f"gama-hunt-clock/{r}/run/fits/hunt15/*").values()],
            "SDSS": fits("sdss-500-2026-11-26/*/fits/age15_nad/*").values(), "DESI": fits("desi-30-prep-2026-12-22/run-*/fits/*/*").values(),
            "LEGA-C": [legac[t] for t in keep], "JWST": [p for r in ("pilot", "part?") for p in fits(f"jwst-fixed-clock/{r}/run/fits/fixed5/*").values()]}


def surveys():
    """Slope, redshifts and fitted rest wavelengths of each survey, and the slope before and after one choice changes. About 1 min."""
    key = lambda t: t.split("-hunt-")[-1].split("-", 1)[-1]  # noqa: E731  the target without the run's own prefix
    paths = survey_paths() | {
             "LEGA-C 347": fits("legac-dr3-cn-free-age15-2026-11-29/**").values(),
             "LEGA-C wide": [p for r in ("pilot", "part*") for p in fits(f"legac-wide-clock/{r}/run/fits/wide15/*").values()],
             "GAMA swap": fits("gama-hunt-clock/swap*/run/fits/sdssphot/*").values()}
    with Pool(8) as pool:
        d = {k: pd.DataFrame(pool.map(fitted, sorted(p), chunksize=8)).sort_values("z") for k, p in paths.items()}
    rows, bands = [], []
    for name in ("GAMA", "SDSS", "DESI", "LEGA-C", "JWST"):
        g = d[name]
        value, _, error = slope(universe(g.z), g.age.to_numpy())
        used = np.stack(g.used).mean(0) > .5  # by more than half of the galaxies
        turn = np.flatnonzero(np.diff(np.r_[0, used, 0]))
        parts = [(CELLS[a], CELLS[b]) for a, b in zip(turn[::2], turn[1::2])]
        bands += [(name, *part) for part in parts]
        rows.append((name, len(g), g.z.min(), g.z.max(), value, error, g.oldest.unique().item(), g["first"].median(), g["last"].median()))
    pd.DataFrame(rows, columns=["survey", "n", "z_min", "z_max", "slope", "error", "oldest_gyr", "rest_first", "rest_last"]).round(3).to_csv(OUT / "surveys.csv", index=False)
    pd.DataFrame(bands, columns=["survey", "rest_first", "rest_last"]).to_csv(OUT / "survey_bands.csv", index=False)
    rows = []
    for choice, survey, before, after in (("wavelength range", "LEGA-C", "LEGA-C 347", "LEGA-C wide"), ("photometry", "GAMA", "GAMA", "GAMA swap")):
        m = d[before].assign(k=d[before].target.map(key)).merge(d[after].assign(k=d[after].target.map(key)), on="k", suffixes=("", "_new"), validate="one_to_one")
        t = universe(m.z)
        rows.append((choice, survey, len(m), *(x for y in (m.age, m.age_new, m.age_new - m.age) for x in slope(t, y.to_numpy())[::2])))
        print(choice, len(m), "after: first", m.first_new.min(), "last", m.last_new.max(), m.groupby(pd.cut(m.z, [.6, .7, .8, .9, 1.]), observed=True).last_new.median().to_dict())
    prior, change = pd.read_csv(R / "sandro-deck-2026-12-23/prior_width.csv"), pd.read_csv(OUT / "prior_change.csv").set_index("survey")
    for name, sample in (("LEGA-C", "515"), ("SDSS", "all"), ("DESI", "all")):
        a, b = (prior[(prior.survey == name) & (prior["sample"] == sample) & (prior.width == w)].iloc[0] for w in (.2, .5))
        rows.append(("SFH prior", name, a.n, a.clock, a.error, b.clock, b.error, *change.loc[name, ["change", "error"]]))
    pd.DataFrame(rows, columns=["choice", "survey", "n", "before", "before_error", "after", "after_error", "change", "change_error"]).round(3).to_csv(OUT / "choices.csv", index=False)
    print((OUT / "surveys.csv").read_text(), (OUT / "survey_bands.csv").read_text(), (OUT / "choices.csv").read_text())


def composition(path):
    """Weighted medians of [Fe/H], [alpha/Fe], [Z/H] and the mass shares formed in the last 1 Gyr and 100 Myr of one stored fit."""
    with h5py.File(path) as h:
        w, r, feh, afe = (h["samples/" + k][:] for k in ("log_weights", "logsfr_ratios", "logzsol", "afe"))
        edges = h["model/sfh_times_yr"][:] / 1e9
    with h5py.File(path.replace("ceridwen_result", "ceridwen_derived_outputs")) as h:
        z = float(h.attrs["redshift"])
    sfr = 10 ** -np.concatenate([np.zeros((len(r), 1)), np.cumsum(r, 1)], 1)
    share = lambda t: sfr @ np.diff(np.minimum(edges, t)) / (sfr @ np.diff(edges))  # noqa: E731  mass formed in the last t Gyr
    middle = lambda x: weighted_median(x, np.exp(w - w.max()))  # noqa: E731
    return dict(target=path.split("/")[-2], z=z, feh=middle(feh), afe=middle(afe), zh=middle(feh + 0.94 * afe),  # Thomas et al. 2003, eq. 4
                last_1gyr=middle(share(1)), last_100myr=middle(share(0.1)))


def metals():
    """Metallicity, [alpha/Fe] and recent star formation of each galaxy and each survey. About 1 min."""
    with Pool(8) as pool:
        d = pd.concat(pd.DataFrame(pool.map(composition, sorted(p), chunksize=8)).assign(survey=k) for k, p in survey_paths().items())
    d.round(4).to_csv(OUT / "metals_galaxies.csv", index=False)
    rows = []
    for name, g in d.groupby("survey", sort=False):
        g, t = g.sort_values("z"), universe(g.z.sort_values())
        change, _, error = slope(t, g.zh.to_numpy())
        thirds = [np.median(x) for x in np.array_split(g.zh.to_numpy(), 3)]
        rows.append(dict(survey=name, n=len(g), **{f"{k}_{q}": np.percentile(g[k], q) for k in ("zh", "afe", "feh") for q in (16, 50, 84)},
                         below_solar=(g.zh < 0).sum(), young=(g.last_1gyr >= 0.1).sum(), now=(g.last_100myr >= 0.005).sum(), median_last_1gyr=g.last_1gyr.median(),
                         zh_per_gyr=change, zh_per_gyr_error=error, zh_near=thirds[0], zh_far=thirds[2], universe_min=t.min(), universe_max=t.max()))
    pd.DataFrame(rows).round(3).to_csv(OUT / "metals.csv", index=False)
    print((OUT / "metals.csv").read_text())


def gama_bands():
    """Slope of the same 79 GAMA galaxies as bands are removed, spectra unchanged. About 30 s."""
    key = lambda t: t.split("-hunt-")[-1].split("-", 1)[-1]  # noqa: E731
    arms = {"12 bands": ("pilot", "part*", "hunt15"), "without NUV": ("nouv[0-9]*", "nouv"), "without NUV and YJHKs": ("common7*", "common7"),
            "SDSS + WISE": ("swap*", "sdssphot"), "12 bands, other NUV": ("galex", "galex")}
    with Pool(8) as pool:
        d = {k: pd.DataFrame(pool.map(fitted, [p for r in runs for p in fits(f"gama-hunt-clock/{r}/run/fits/{arm}/*").values()], chunksize=8))
             for k, (*runs, arm) in arms.items()}
    d = {k: g.set_index(g.target.map(key)) for k, g in d.items()}
    same = sorted(set.intersection(*(set(g.index) for g in d.values())))
    t, first, rows = universe(d["12 bands"].z[same]), d["12 bands"].age[same], []
    for name, g in d.items():
        rows.append((name, len(same), *slope(t, g.age[same].to_numpy())[::2], *slope(t, (g.age[same] - first).to_numpy())[::2]))
    pd.DataFrame(rows, columns=["photometry", "n", "slope", "error", "change", "change_error"]).round(3).to_csv(OUT / "gama_bands.csv", index=False)
    print((OUT / "gama_bands.csv").read_text())


def noise():
    """60 SDSS galaxies fitted twice, the second time with the spectrum errors raised to 1/14 of the flux and the fluxes unchanged. About 10 s."""
    base = fits("sdss-500-2026-11-26/*/fits/age15_nad/*")
    raised = fits("sdss-noise-clock/weights*/run/fits/weights/*", "sdss-noise-clock/remaining_weights/**/fits/weights/*")

    def read(path):
        with h5py.File(path) as h:
            w, r = h["samples/log_weights"][:], h["samples/logsfr_ratios"][:]
        with h5py.File(path.replace("ceridwen_result", "ceridwen_derived_outputs")) as h:
            z, edges = float(h.attrs["redshift"]), h["sfh/lookback_time_gyr"][:]
            s = {k: h["spectrum"][k][:] for k in ("wavelength", "observed", "uncertainty", "mask", "posterior_q50")}
        mass = 10 ** -np.concatenate([np.zeros((len(r), 1)), np.cumsum(r, 1)], 1) * np.diff(edges)
        age, w = mass @ ((edges[1:] + edges[:-1]) / 2) / mass.sum(1), np.exp(w - w.max())
        order = np.argsort(age)
        low, middle, high = np.interp([0.16, 0.5, 0.84], np.cumsum(w[order]) / w.sum(), age[order])
        keep = s["mask"].astype(bool)
        return z, middle, (high - low) / 2, 100 * np.median((s["uncertainty"] / s["observed"])[keep]), keep, s

    rows, spectra = [], {}
    for target, path in raised.items():
        a, b = read(base[target]), read(path)
        keep, s = a[4] & b[4], a[5]
        assert np.allclose(s["observed"][keep], b[5]["observed"][keep], rtol=1e-4), target
        ratio = np.where(keep, b[5]["posterior_q50"] / s["posterior_q50"] - 1, np.nan) * 100
        rows.append((target, *a[:4], *b[1:4], np.sqrt(np.nanmean(ratio ** 2))))
        spectra[target] = pd.DataFrame(dict(observed_vacuum_A=s["wavelength"], rest_vacuum_A=s["wavelength"] / (1 + a[0]), flux_uJy=s["observed"] * 1e29,
                                            model_uJy=s["posterior_q50"] * 1e29, model_raised_uJy=b[5]["posterior_q50"] * 1e29, difference_percent=ratio)).loc[keep]
    d = pd.DataFrame(rows, columns=["target", "z", "age", "age_error", "noise_percent", "age_raised", "age_raised_error", "noise_raised_percent", "difference_percent"]).sort_values("z")
    d.round(4).to_csv(OUT / "noise.csv", index=False)
    spectra[NOISE_TARGET].to_csv(OUT / "noise_spectrum.csv", index_label="pixel", float_format="%.5g")
    for name, g in (("12 nearest", d.head(12)), ("12 farthest", d.tail(12))):
        print(name, len(d), g.median(numeric_only=True).round(2).to_dict(), "median change", round((g.age_raised - g.age).median(), 2), "lower", (g.age_raised < g.age).sum())


OUT.mkdir(exist_ok=True)
if __name__ == "__main__":
    legac(), desi(), snr(), desi_noise(), spectrum(), images(), prior_change(), surveys(), metals(), gama_bands(), noise()
