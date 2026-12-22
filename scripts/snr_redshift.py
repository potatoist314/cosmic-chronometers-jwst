"""S/N per rest-frame angstrom against redshift for the samples of desi_noise_check.py plus GAMA, VANDELS and JWST.

The S/N is desi_noise_check.rest_snr. VIMOS ends at 9800 A in air (Garilli et al. 2021, A&A 647,
A150, Sect. 3), so the fitted window is covered only to z = 1.10. VANDELS galaxies above that use
the "blue" window: the same width, ending where the highest-redshift galaxy of the sample ends.

The released VANDELS errors are too small by about 2 and need one factor per object (Talia et al.
2023, arXiv:2309.14436, Sect. 5). That catalogue could not be downloaded, so the factor here is the
pixel-to-pixel scatter over stated error of the whole spectrum, measured as in rest_snr.
"check" is the window of the S/N per pixel in Table 1 of Tomasetti et al. (2023).
"""
from pathlib import Path

import astropy.units as u
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.table import Table
from specutils.utils.wcs_utils import air_to_vac

import desi_noise_check as dnc

ROOT = dnc.ROOT
OUT = ROOT / "results/snr-redshift-2026-12-22"
RAW_VANDELS = ROOT / "data/raw/vandels_dr4"
VIMOS_AIR = (4800.0, 9800.0)
VIMOS_RED = air_to_vac(VIMOS_AIR[1] * u.AA).value
FIT = dnc.WINDOWS["fit"]
VANDELS = pd.read_csv(RAW_VANDELS / "chronometers.csv")
BLUE_END = VIMOS_RED / (1 + VANDELS.zspec.max())
BLUE = dnc.WINDOWS["blue"] = (BLUE_END - (FIT[1] - FIT[0]), BLUE_END)
dnc.WINDOWS["check"] = (3100.0, 3500.0)
Z_FIT = VIMOS_RED / FIT[1] - 1


def processed(folder, targets):
    for row in targets.itertuples():
        t = Table.read(ROOT / f"data/processed/{folder}/{row.target}.fits", hdu="SPECTRUM")
        yield dict(target=row.target, z=row.z,
                   **dnc.rest_snr(*(np.asarray(t[c]) for c in ("WAVE", "FLUX", "ERROR", "VALID")), row.z))


def gama():
    return processed("gama_dr4", pd.read_csv(ROOT / "data/processed/gama_dr4/hunt_summary.csv"))


def jwst():
    summary = pd.read_csv(ROOT / "data/processed/jwst_ito2026/summary.csv")
    return processed("jwst_ito2026", summary[summary.selected])


def filler(flux, error):
    """Pixels in straight-line runs of 5 or more: replaced flux, for example the red end of UDS_199793."""
    straight = np.abs(np.diff(flux, 2)) < 1e-4 * np.abs(error[1:-1])
    out = np.zeros(len(flux), bool)
    for i in np.flatnonzero(straight[:-2] & straight[1:-1] & straight[2:]):
        out[i:i + 5] = True
    return out


def vandels():
    for row in VANDELS.itertuples():
        t = Table.read(RAW_VANDELS / "spectra" / row.FILENAME, hdu=1)[0]
        air, flux, error = (np.asarray(t[c], float) for c in ("WAVE", "FLUX", "ERR"))
        good = (error > 0) & (air >= VIMOS_AIR[0]) & (air <= VIMOS_AIR[1]) & ~filler(flux, error)
        wave, error = air_to_vac(air * u.AA).value, np.where(good, error, 1.0)
        dnc.WINDOWS["all"] = tuple(wave[good][[0, -1]] / (1 + row.zspec))
        yield dict(target=row.id, z=row.zspec, zflg=row.zflg, **dnc.rest_snr(wave, flux, error, good, row.zspec))
    del dnc.WINDOWS["all"]


def rescaled(table):
    """S/N with the errors of each galaxy multiplied by its scatter over the whole spectrum."""
    return table.assign(**{f"snr_{w}": table[f"snr_{w}"] / table.scatter_all for w in dnc.WINDOWS})


def line(name, table, window="fit"):
    low, middle, high = table[f"snr_{window}"].quantile([0.16, 0.5, 0.84])
    return dict(sample=name, window="{:.1f}-{:.1f}".format(*dnc.WINDOWS[window]), n=len(table),
                z_min=table.z.min(), z_max=table.z.max(), p16=low, median=middle, p84=high,
                cover_min=table[f"cover_{window}"].min(), scatter=table[f"scatter_{window}"].median())


def desi():
    """DESI galaxies and their S/N as drawn in desi_noise_check.summary."""
    spectra = pd.read_csv(dnc.OUT / "desi-snr.csv")
    _, rows = dnc.desi_catalogue()
    z_term, spread = dnc.conversion(spectra, rows)
    _, drawn = dnc.count(rows, spectra.set_index("target").snr_fit, {}, z_term, spread)
    return rows, drawn


def figure(t, rows, drawn, seed=20261221):
    style = Path.home() / ".claude/skills/graph-plotting/assets/graph-plotting.mplstyle"
    near = t["vandels"].z <= Z_FIT
    colour = dict(sdss="#CA572A", gama="#7953A2", legac="#2271B5", vandels="#008C76", jwst="#C2307A")
    with plt.style.context(style, after_reset=True):
        fig, ax = plt.subplots(figsize=(7.2, 4.6))
        shown = rows.sample(min(6000, len(rows)), random_state=seed).index
        ax.plot(rows.z[shown], drawn[shown], ".", ms=1.6, color="#9AA0A6", alpha=0.5, rasterized=True)
        for name in ("sdss", "gama", "legac", "jwst"):
            ax.plot(t[name].z, t[name].snr_fit, ".", ms=4, color=colour[name], alpha=0.7)
        ax.plot(t["vandels"].z[near], t["vandels"].snr_fit[near], ".", ms=4, color=colour["vandels"], alpha=0.7)
        ax.plot(t["vandels"].z[~near], t["vandels"].snr_blue[~near], "o", ms=3, mfc="none", mew=0.7,
                color=colour["vandels"], alpha=0.8)
        low, middle, high = np.array([np.percentile(drawn[g.index], [16, 50, 84])
                                      for _, g in rows.groupby("bin")]).T
        ax.errorbar((dnc.EDGES[:-1] + dnc.EDGES[1:]) / 2, middle, yerr=[middle - low, high - middle],
                    fmt="o-", ms=4, color="#202124")
        ax.set(xscale="log", yscale="log", ylim=(0.8, 200), xlim=(0.035, 5.5), xlabel="Redshift $z$",
               ylabel="S/N per rest-frame Å, 4074.5–4666.1 Å", title="S/N of single spectra of passive galaxies")
        ax.set_xticks([0.05, 0.1, 0.2, 0.5, 1, 2, 4])
        ax.set_xticks([], minor=True)
        for axis in (ax.xaxis, ax.yaxis):
            axis.set_major_formatter("{x:g}")
        for x, y, align, text, name in [
            (0.17, 36, "left", "SDSS (501)", "sdss"),
            (0.05, 75, "left", "GAMA (190)\nSDSS and BOSS spectra", "gama"),
            (0.57, 130, "right", "LEGA-C (348)", "legac"),
            (2.2, 25, "left", "JWST (57)", "jwst"),
            (1.13, 31, "left", f"VANDELS ({near.sum()})", "vandels"),
            (1.5, 1.8, "left", f"○ VANDELS ({(~near).sum()})\n{BLUE[0]:.0f}–{BLUE[1]:.0f} Å", "vandels"),
        ]:
            ax.text(x, y, text, ha=align, color=colour[name], weight="bold", va="center")
        ax.text(0.038, 1.5, "DESI DR1 median\nand 16–84 %", color="#202124", weight="bold", va="center")
        fig.savefig(OUT / "snr-redshift.png")
        plt.close(fig)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    tables = {name: pd.read_csv(dnc.OUT / f"{name}-snr.csv") for name in ("legac", "sdss")}
    for name, rows in {"gama": gama, "vandels": vandels, "jwst": jwst}.items():
        tables[name] = pd.DataFrame(rows())
        tables[name].round(4).to_csv(OUT / f"{name}-snr.csv", index=False)
    stated = tables["vandels"]
    v = tables["vandels"] = rescaled(stated)
    near = v.z <= Z_FIT
    table = pd.DataFrame([
        line("SDSS DR17", tables["sdss"]), line("GAMA", tables["gama"]), line("LEGA-C DR3", tables["legac"]),
        line("VANDELS, z <= 1.10", v[near]), line("VANDELS, z <= 1.10", v[near], "blue"),
        line("VANDELS, z > 1.10", v[~near], "blue"), line("VANDELS, all", v, "blue"),
        line("VANDELS, z <= 1.10, stated errors", stated[near]),
        line("VANDELS, all, stated errors", stated, "blue"),
        line("JWST", tables["jwst"]),
    ])
    table.round(3).to_csv(OUT / "snr-table.csv", index=False)
    print(f"VIMOS red end {VIMOS_RED:.1f} A vacuum, z limit {Z_FIT:.4f}", table.round(2).to_string(), sep="\n")
    pixel = np.sqrt(2.553 / (1 + v.z))  # 2.553 A pixels, header SPEC_BIN
    print("S/N per pixel, 3100-3500 A: corrected {:.2f}, stated {:.2f}".format(
        *(np.median(t.snr_check * pixel) for t in (v, stated))))
    figure(tables, *desi())
