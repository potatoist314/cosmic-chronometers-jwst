"""S/N per rest-frame angstrom of DESI DR1, LEGA-C DR3 and SDSS DR17 spectra, measured the same way.

S/N per rest A = median over the good pixels of the window of (flux / error) / sqrt(rest width of
the pixel in A). Pixels count as independent, as in the fits.
"""
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.table import Table
from astropy.stats import mad_std
from scipy.stats import norm
from specutils.utils.wcs_utils import air_to_vac
import astropy.units as u

import download_desi_dr1

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/desi-noise-check-2026-12-21"
WINDOWS = {"fit": (4074.5, 4666.1), "wide": (3700.0, 5300.0)}
# Quasars and one star, seen by eye among all spectra above z = 0.15 with S/N above 19.
NOT_PASSIVE = [
    39089837394953473, 39627776298324745, 39627796506480110, 39627817423472029,
    39627830480343489, 39627947665003201, 39627995962409046, 39628365774195837,
    39633516593416636, 2305843036753504872,
]
EDGES = np.round(np.arange(0.05, 0.86, 0.1), 2)


def rest_snr(wave, flux, error, good, z):
    """S/N per rest A, covered fraction and error-array check in each window."""
    rest = wave / (1 + z)
    width = np.gradient(rest)
    out = {}
    for name, (low, high) in WINDOWS.items():
        inside = (rest >= low) & (rest <= high)
        use = inside & good
        out[f"cover_{name}"] = width[use].sum() / (high - low)
        out[f"snr_{name}"] = (np.median(flux[use] / error[use] / np.sqrt(width[use]))
                              if use.any() else np.nan)
        # Scatter of 2f(i) - f(i-2) - f(i+2) over its expected error (DER_SNR, Stoehr et al. 2008).
        i = np.flatnonzero(use)
        i = i[(i > 1) & (i < len(use) - 2)]
        i = i[use[i - 2] & use[i + 2]]
        if len(i):
            third = 2 * flux[i] - flux[i - 2] - flux[i + 2]
            expected = np.sqrt(4 * error[i] ** 2 + error[i - 2] ** 2 + error[i + 2] ** 2)
            out[f"scatter_{name}"] = mad_std(third / expected)
    return out


def legac():
    fits = pd.read_csv(ROOT / "results/dr3-more-galaxies-2026-11-16/fits.csv")
    fits = fits[fits.arm == "plain"]
    for row in fits.itertuples():
        t = Table.read(ROOT / f"data/raw/legac_dr3/sp/legac_{row.target}_v3.0.fits")[0]
        wave = air_to_vac(np.asarray(t["WAVE"], float) * u.AA).value
        flux, error = np.ma.filled(t["FLUX"], np.nan), np.asarray(t["ERR"], float)
        good = (np.asarray(t["QUAL"]) != 1) & (error > 0) & np.isfinite(flux)
        yield dict(target=row.target, z=row.z, sigma=row.sigma_star, sn_catalogue=row.sn,
                   **rest_snr(wave, flux, error, good, row.z))


def sdss():
    fits = pd.read_csv(ROOT / "results/sdss-500-2026-11-26/validation.csv")
    for row in fits.itertuples():
        t = Table.read(ROOT / f"data/processed/sdss_dr17_model/{row.target}.fits", hdu="SPECTRUM")
        yield dict(target=row.target, z=row.z, sigma=row.sigma_catalogue_kms,
                   sn_catalogue=row.sn_catalogue,
                   **rest_snr(*(np.asarray(t[c]) for c in ("WAVE", "FLUX", "ERROR", "VALID")), row.z))


def desi():
    targets = pd.read_csv(OUT / "spectra-targets.csv")
    for row in targets.itertuples():
        path = ROOT / f"data/raw/desi_dr1/spectra/{row.targetid}.npz"
        if not path.exists():
            continue
        t = np.load(path)
        ivar = t["ivar"]
        good = (ivar > 0) & (t["mask"] == 0)
        error = np.where(ivar > 0, ivar, np.inf) ** -0.5
        yield dict(target=row.targetid, bin=row.bin, group=row.group, z=row.z, sigma=row.vd_sl,
                   logm=row.logm, sn_catalogue=row.snr_med,
                   sn_all_pixels=np.median(t["flux"] * np.sqrt(ivar)),
                   **rest_snr(t["wavelength"], t["flux"], np.where(good, error, 1.0), good, row.z))


def desi_catalogue():
    """Passive selection in the finished TARGETID blocks, with its 0.1 redshift bin.

    Dn4000 > 1.3 removes blue spectra with a wrong galaxy class or redshift, which are
    otherwise most of the highest S/N values above z = 0.5.
    """
    folder = ROOT / "data/raw/desi_dr1/stellar_mass_emline"
    blocks = sorted(p.name.removeprefix("steps-") for p in folder.glob("steps-*.csv"))
    tables = [pd.read_csv(folder / f"rows-{b}") for b in blocks]
    rows = pd.concat([table for table in tables if len(table)])
    rows = rows[(rows.ssfr < 1e-11) & (rows.dn4000 > 1.3)
                & ~rows.targetid.isin(NOT_PASSIVE)].reset_index(drop=True)
    rows["bin"] = pd.cut(rows.z, EDGES, labels=False, include_lowest=True)
    return blocks, rows


def desi_targets(rows, per_group=10, seed=20261221):
    """Spectra to download: random galaxies and galaxies from the cleanest 1 % of each bin."""
    picked = []
    for _, group in rows.groupby("bin"):
        top = group[group.snr_med >= group.snr_med.quantile(0.99)].sample(per_group, random_state=seed)
        typical = group.drop(top.index).sample(per_group, random_state=seed)
        picked += [typical.assign(group="random"), top.assign(group="cleanest 1 %")]
    return pd.concat(picked)


def conversion(spectra, rows):
    """Cubic in z for ln(window S/N per rest A / catalogue S/N), and its scatter per bin."""
    use = spectra[spectra.target.isin(rows.targetid) & (spectra.group != "tail")]
    ratio = np.log(use.snr_fit / use.sn_catalogue)
    z_term = np.polyfit(use.z, ratio, 3)
    return z_term, (ratio - np.polyval(z_term, use.z)).groupby(use.bin).std().to_numpy()


def desi_tail(rows, z_term):
    """Every galaxy that can reach the thresholds: S/N above 15, or above 25 in the first bin."""
    predicted = rows.snr_med * np.exp(np.polyval(z_term, rows.z))
    return rows[predicted > np.where(rows.bin == 0, 25, 15)].assign(group="tail")


def count(rows, measured, thresholds, z_term, spread, seed=20261221):
    """Galaxies per bin above each S/N threshold.

    Galaxies with a downloaded spectrum count by their measured S/N, the others by their
    probability given the scatter of the conversion.
    """
    out = []
    known = rows.targetid.map(measured)
    log_snr = np.log(rows.snr_med.clip(lower=1e-3)) + np.polyval(z_term, rows.z)
    rng = np.random.default_rng(seed)
    drawn = np.exp(log_snr + rng.normal(0, 1, len(rows)) * spread[rows.bin])
    drawn = known.fillna(drawn)
    for b, group in rows.groupby("bin"):
        line = dict(z=f"{EDGES[b]:.2f}-{EDGES[b + 1]:.2f}", n=len(group), measured=known[group.index].notna().sum())
        line |= {f"p{q}": np.percentile(drawn[group.index], q) for q in (5, 16, 50, 84, 95, 99)}
        for name, threshold in thresholds.items():
            chance = norm.sf((np.log(threshold) - log_snr[group.index]) / spread[b])
            here = known[group.index]
            line[name] = np.where(here.notna(), here >= threshold, chance).sum()
        out.append(line)
    return pd.DataFrame(out), drawn


def summary():
    legac, sdss, spectra = (pd.read_csv(OUT / f"{n}-snr.csv") for n in ("legac", "sdss", "desi"))
    blocks, rows = desi_catalogue()
    z_term, spread = conversion(spectra, rows)
    measured = spectra.set_index("target").snr_fit
    thresholds = {"legac_median": legac.snr_fit.median(), "legac_half": legac.snr_fit.median() / 2,
                  "sdss_median": sdss.snr_fit.median()}
    print(f"{len(blocks)} blocks, {len(rows)} galaxies,",
          f"{len(spectra)} spectra, spread {spread.round(2)}, thresholds", thresholds)
    for name, chosen in {"all": rows, "sigma250": rows[rows.vd_sl >= 250].reset_index(drop=True)}.items():
        table, drawn = count(chosen, measured, thresholds, z_term, spread)
        table.round(2).to_csv(OUT / f"desi-counts-{name}.csv", index=False)
        print(name, table.round(1).to_string(), table[list(thresholds)].sum().round(1).to_dict(), sep="\n")
        if name == "all":
            figure(legac, sdss, chosen, drawn)
    folder = ROOT / "data/raw/desi_dr1/stellar_mass_emline"
    steps = pd.concat([pd.read_csv(folder / f"steps-{b}") for b in blocks]).groupby("zbin").sum()
    steps["dn4000"] = rows.groupby(np.floor(rows.z * 20)).size()
    steps = steps.groupby((steps.index.to_numpy().astype(int) - 1) // 2).sum()
    steps.index = [f"{EDGES[b]:.2f}-{EDGES[b + 1]:.2f}" for b in steps.index]
    steps.round(0).astype(int).to_csv(OUT / "desi-cuts.csv", index_label="z")
    print(steps.round(0).to_string())


def figure(legac, sdss, rows, drawn, seed=20261221):
    style = Path.home() / ".claude/skills/graph-plotting/assets/graph-plotting.mplstyle"
    with plt.style.context(style, after_reset=True):
        fig, ax = plt.subplots(figsize=(7.2, 4.4))
        shown = rows.sample(min(6000, len(rows)), random_state=seed).index
        ax.plot(rows.z[shown], drawn[shown], ".", ms=1.6, color="#9AA0A6", alpha=0.5, rasterized=True)
        ax.plot(sdss.z, sdss.snr_fit, ".", ms=4, color="#CA572A", alpha=0.7)
        ax.plot(legac.z, legac.snr_fit, ".", ms=4, color="#2271B5", alpha=0.7)
        centre = (EDGES[:-1] + EDGES[1:]) / 2
        low, middle, high = np.array([np.percentile(drawn[g.index], [16, 50, 84])
                                      for _, g in rows.groupby("bin")]).T
        ax.errorbar(centre, middle, yerr=[middle - low, high - middle], fmt="o-", color="#202124")
        ax.set(yscale="log", ylim=(1, 200), xlim=(0.03, 1.02), xlabel="Redshift $z$",
               ylabel="S/N per rest-frame Å, 4074.5–4666.1 Å",
               title="S/N of single spectra of passive galaxies")
        ax.yaxis.set_major_formatter("{x:g}")
        ax.text(0.32, 27, "SDSS (501)", color="#CA572A", weight="bold")
        ax.text(0.80, 125, "LEGA-C (348)", color="#2271B5", weight="bold")
        ax.text(0.865, middle[-1], "DESI DR1\nmedian and\n16–84 %", color="#202124", weight="bold", va="center")
        fig.savefig(OUT / "snr-redshift.png")
        plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    for name, rows in {"legac": legac, "sdss": sdss, "desi": desi}.items():
        table = pd.DataFrame(rows())
        table.round(4).to_csv(OUT / f"{name}-snr.csv", index=False)
    summary()
