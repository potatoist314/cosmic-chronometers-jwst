"""Public photometry of the deep single DESI DR1 spectra, per galaxy and per redshift bin.

Reads data/raw/desi_dr1/photometry/ (scripts/download_desi_photometry.py), the stored spectra and
the photometry of the 501 fitted SDSS galaxies. Writes galaxies.csv and bins.csv to
results/desi-photometry-2026-12-22/. Fluxes are catalogue values in nanomaggies, before the
Galactic extinction correction; SDSS W1 and W2 are Vega nanomaggies (wiseForcedTarget).
c2020_*, c2025_*: COSMOS bands of the LEGA-C fits in uJy, as read by scripts/cosmos_photometry.py;
COSMOS2020 fluxes are 2 arcsec apertures, before the total-flux offset c2020_totaloff2 (mag).
cfhtls_*: AB MAG_AUTO; ifl = 1 means the i magnitude is from the y filter. kids_*: GAaP fluxes
(minimum aperture 0.7 arcsec) in Jy.
sdss_set: the photometry cuts of the 501 (clean = 1, W1 and W2 above 5 sigma), with u to z measured.
ls9_set, ls10_set: g, r, (i,) z measured, W1 and W2 above 5 sigma, no bit of BAD_BITS
(BAD_BITS_DR10).
One galaxy with two DESI target ids counts once in bins.csv, with its higher S/N spectrum; the
other row has repeat = True.
legac_set: COSMOS2025 with warn-flag 0 where matched, otherwise COSMOS2020 Classic with FlagCOMBINED 0.
"""
import numpy as np
import pandas as pd

import cosmos_photometry as cosmos
import desi_noise_check as noise
import download_desi_photometry as raw
from download_desi_dr1 import ROOT

OUT = ROOT / "results/desi-photometry-2026-12-22"
SPECTRA = ROOT / "data/raw/desi_dr1/spectra"
# NPRIMARY, BRIGHT, SATUR_GRZ, ALLMASK_GRZ, WISEM1, WISEM2, BAILOUT:
# https://www.legacysurvey.org/dr9/bitmasks/
BAD_BITS = sum(1 << bit for bit in range(11))
# SATUR_I, ALLMASK_I: https://www.legacysurvey.org/dr10/bitmasks/
BAD_BITS_DR10 = BAD_BITS | 1 << 14 | 1 << 15


def read(name):
    return pd.read_csv(raw.OUT / f"{name}.csv", low_memory=False).set_index("targetid")


def fluxes(table, prefix, bands, flux, ivar):
    """Flux and error of each band; a band without inverse variance is left empty."""
    out = pd.DataFrame(index=table.index)
    for band in bands:
        weight = table[ivar.format(b=band)]
        out[f"{prefix}_{band}"] = table[flux.format(b=band)].where(weight > 0)
        out[f"{prefix}_{band}_err"] = weight.where(weight > 0) ** -0.5
    return out


def cosmos_fluxes(prefix, catalogue, table):
    """Flux, error and flag of every band of the LEGA-C fits in one COSMOS catalogue."""
    out = {}
    for band, (_, _, stems) in cosmos.BANDS.items():
        if catalogue in stems:
            stem = stems[catalogue][0]
            values = [cosmos.catalogue_flux(catalogue, band, stem, row)[:2] for _, row in table.iterrows()]
            out[f"{prefix}_{band}"], out[f"{prefix}_{band}_err"] = zip(*values)
            if f"{stem}Flag" in table:
                out[f"{prefix}_{band}_flag"] = table[f"{stem}Flag"].to_numpy()
    return pd.DataFrame(out, index=table.index)


def deep(g):
    """Every band, error and flag of the deeper catalogues."""
    classic, webb, kids = read("cosmos2020_classic"), read("cosmos2025"), read("kids_dr5")
    g["cosmos2025_warn"], g["cosmos2020_flag"] = webb["warn-flag"], classic.FlagCOMBINED
    for flag in ("FlagHSC", "FlagSUPCAM", "FlagUVISTA", "FlagUDEEP", "totaloff2"):
        g[f"c2020_{flag}"] = classic[flag]
    for flag in ("flag-star-HSC", "flag-blend"):
        g[f"c2025_{flag}"] = webb[flag]
    g = g.join(cosmos_fluxes("c2020", "classic", classic)).join(cosmos_fluxes("c2025", "cosmos2025", webb))
    for name in ("wide", "deep"):
        table = read(f"cfhtls_{name}")
        columns = {f"{e}{b}magA": f"cfhtls_{name}_{b}{'_err' if e else ''}" for b in "ugriyz" for e in ("", "e_") if f"{e}{b}magA" in table}
        columns |= {flag: f"cfhtls_{name}_{flag}" for flag in ("Sfl", "Tfl", "ifl") if flag in table}
        g = g.join(table[list(columns)].rename(columns=columns))
    bands = ["u", "g", "r", "i1", "i2", "Z", "Y", "J", "H", "Ks"]
    columns = {f"{e}F{b}GAAP0.7": f"kids_{b}{end}" for b in bands for e, end in (("", ""), ("e_", "_err"))}
    columns |= {(f"f_F{b}GAAP0.7" if b in ("u", "g", "r", "i1", "i2") else f"f_{b}GAAP0.7"): f"kids_{b}_flag"
                for b in bands} | {"Flag": "kids_flag"}
    return g.join(kids[list(columns)].rename(columns=columns))


def snr(table, prefix, band):
    return table[f"{prefix}_{band}"] / table[f"{prefix}_{band}_err"]


def complete(table, prefix, bands):
    measured = table[[f"{prefix}_{band}" for band in bands]].notna().all(axis=1)
    return measured & (snr(table, prefix, "w1") > 5) & (snr(table, prefix, "w2") > 5)


def coverage(targetid):
    spectrum = np.load(SPECTRA / f"{targetid}.npz")
    good = (spectrum["ivar"] > 0) & (spectrum["mask"] == 0)
    rest = spectrum["wavelength"][good] / (1 + float(spectrum["z"]))
    return rest.min(), rest.max()


def galaxies():
    desi, sdss = read("desi").join(read("desi_w34")), read("sdss")
    ls10 = read("ls_dr10").join(read("ls_dr10_w34").drop(columns="ls_id"))
    rows = raw.sample().set_index("targetid")
    g = desi[["ra", "dec"]].join(rows[["z", "bin", "survey", "logm", "vd_sl", "snr_fit"]])
    g = g.rename(columns={"vd_sl": "sigma", "snr_fit": "snr_rest_A"})
    g[["exposures", "nights", "exptime_s"]] = desi[["coadd_numexp", "coadd_numnight", "coadd_exptime"]]
    g[["rest_min_A", "rest_max_A"]] = [coverage(targetid) for targetid in g.index]

    g["sdss_objid"] = sdss.objID.astype("string")
    g["sdss_sep_arcsec"], g["sdss_clean"] = sdss.sep, sdss.clean
    optical = fluxes(sdss, "sdss", "ugriz", "modelFlux_{b}", "modelFluxIvar_{b}")
    wise = fluxes(sdss, "sdss", ["w1", "w2"], "{b}_nanomaggies", "{b}_nanomaggies_ivar")
    g = g.join(optical).join(wise)
    g["sdss_set"] = (g.sdss_clean == 1) & complete(g, "sdss", "ugriz")

    g["ls9_cameras"] = desi.release.map({9010: "DECam", 9011: "BASS+MzLS"})
    g["ls9_type"], g["ls9_maskbits"] = desi.morphtype, desi.maskbits
    g = g.join(fluxes(desi, "ls9", ["g", "r", "z", "w1", "w2", "w3", "w4"], "flux_{b}", "flux_ivar_{b}"))
    g["ls9_set"] = complete(g, "ls9", "grz") & (g.ls9_maskbits & BAD_BITS == 0)

    south = ls10[ls10.release >= 10000]
    g["ls10_maskbits"] = south.maskbits
    g = g.join(fluxes(south, "ls10", ["g", "r", "i", "z", "w1", "w2", "w3", "w4"], "flux_{b}", "flux_ivar_{b}"))
    g["ls10_set"] = complete(g, "ls10", "griz") & (g.ls10_maskbits.fillna(0).astype(int) & BAD_BITS_DR10 == 0)

    g = deep(g)
    g["legac_set"] = np.where(g.cosmos2025_warn.notna(), g.cosmos2025_warn == 0, g.cosmos2020_flag == 0)
    # one position is one galaxy: four of them have a target id in both main and an SV survey
    g = g.sort_values("snr_rest_A", ascending=False)
    g["repeat"] = g.duplicated(["ra", "dec"])
    return g.sort_values("z")


def deep_u(g, name):
    """u detected above 5 sigma; for magnitudes an error below 0.2 mag."""
    if name == "kids":
        return snr(g, "kids", "u") > 5
    return g[f"{name}_u_err"].between(0, 0.2, inclusive="neither")


def bins(g):
    labels = [f"{a:.2f}-{b:.2f}" for a, b in zip(noise.EDGES[:-1], noise.EDGES[1:])]
    out = []
    for k, group in g[~g.repeat].groupby("bin"):
        row = {"z": labels[k], "galaxies": len(group), "sdss_match": group.sdss_objid.notna().sum(),
               "sdss_set": group.sdss_set.sum(),
               "sdss_set_u_above_5sigma": (group.sdss_set & (snr(group, "sdss", "u") > 5)).sum(),
               "decam": (group.ls9_cameras == "DECam").sum(), "ls9_set": group.ls9_set.sum(),
               "ls9_set_decam": (group.ls9_set & (group.ls9_cameras == "DECam")).sum(),
               "ls10_griz_set": group.ls10_set.sum(), "legac_set": group.legac_set.sum(),
               "cosmos_match": (group.cosmos2025_warn.notna() | group.cosmos2020_flag.notna()).sum(),
               "cfhtls_wide_u": deep_u(group, "cfhtls_wide").sum(),
               "cfhtls_deep_u": deep_u(group, "cfhtls_deep").sum(),
               "kids_u": deep_u(group, "kids").sum(),
               "any_deep_u": (deep_u(group, "cfhtls_wide") | deep_u(group, "cfhtls_deep") | deep_u(group, "kids")).sum()}
        for band in ["u", "g", "r", "i", "z", "w1", "w2"]:
            row[f"sdss_{band}_snr"] = snr(group, "sdss", band).median()
        for band in ["w3", "w4"]:
            row[f"ls9_{band}_above_5sigma"] = (snr(group, "ls9", band) > 5).sum()
        for band in ["g", "r", "z", "w1", "w2"]:
            row[f"ls9_{band}_snr"] = snr(group, "ls9", band).median()
        row |= {f"n_{s}": (group.survey == s).sum() for s in ["main", "special", "sv1", "sv2", "sv3"]}
        row |= {"exposures": group.exposures.median(), "exposures_16": group.exposures.quantile(.16),
                "exposures_84": group.exposures.quantile(.84), "exptime_s": group.exptime_s.median(),
                "rest_min_A": group.rest_min_A.median(), "rest_max_A": group.rest_max_A.median(),
                "common_min_A": group.rest_min_A.max(), "common_max_A": group.rest_max_A.min()}
        for name in ("logm", "sigma", "snr_rest_A"):
            row |= {f"{name}_{q}": group[name].quantile(q / 100) for q in (16, 50, 84)}
        out.append(row)
    return pd.DataFrame(out)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    g = galaxies()
    g.to_csv(OUT / "galaxies.csv", float_format="%.6g")
    table = bins(g)
    table.to_csv(OUT / "bins.csv", index=False, float_format="%.4g")
    print(table.T.to_string())
