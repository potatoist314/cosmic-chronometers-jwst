"""Download the public photometry of the deep single DESI DR1 spectra into data/raw/desi_dr1/photometry/.

Sample: galaxies of the noise check (scripts/desi_noise_check.py) with a measured S/N per rest A
in 4074.5-4666.1 A at or above the median of the 501 fitted SDSS galaxies.
desi.csv: position, exposures and Legacy Surveys DR9 fluxes, desi_dr1.photometry and desi_dr1.zpix
at Astro Data Lab, by TARGETID.
target.csv: the Legacy Surveys fluxes of the DESI target catalogue in desi_dr1.stellar_mass_emline;
between Dec 32.375 and 34.3 they are DECam fluxes where desi.csv has BASS and MzLS.
ls_dr10.csv: nearest primary Legacy Surveys DR10 source within 1 arcsec, ls_dr10.tractor.
sdss.csv: nearest primary SDSS DR17 object within 1.5 arcsec, PhotoObjAll with the forced WISE
photometry of wiseForcedTarget, the source of the photometry of the 501 fits.
desi_w34.csv, ls_dr10_w34.csv: W3 and W4 of the same rows of the two catalogues;
wiseForcedTarget of SDSS holds W1 and W2 only.
deep: nearest source within 1 arcsec in the deeper catalogues of DEEP, one csv each, from the
VizieR mirror at CfA. Run: download_desi_photometry.py deep
"""
import io
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

import desi_noise_check as noise
import download_desi_dr1 as datalab
from download_sdss_dr17 import cas

OUT = datalab.RAW / "photometry"
LS = ["flux_{b}", "flux_ivar_{b}", "mw_transmission_{b}"]
VIZIER = "https://vizier.cfa.harvard.edu/viz-bin/asu-tsv"
DEEP = {  # output name: (VizieR table, columns, galaxies per request)
    "cosmos2020_classic": ("J/ApJS/258/11/classic", ["**"], 1),
    "cosmos2025": ("J/A+A/704/A339/phot", ["**"], 1),
    "cfhtls_wide": ("II/317/cfhtls_w", ["**"], 30),
    "cfhtls_deep": ("II/317/cfhtls_d", ["**"], 30),
    "kids_dr5": ("II/383/kids_dr5", ["**"], 30),
}
GALAXY = ["fracflux_{b}", "fracmasked_{b}", "nobs_{b}"]


def columns(patterns, bands, prefix):
    return [f"{prefix}{p.format(b=b)}" for b in bands for p in patterns]


def sample():
    rows = noise.desi_catalogue()[1]
    snr = pd.read_csv(noise.OUT / "desi-snr.csv").rename(columns={"target": "targetid"})
    threshold = pd.read_csv(noise.OUT / "sdss-snr.csv").snr_fit.median()
    rows = rows.merge(snr[["targetid", "snr_fit"]], on="targetid")
    return rows[rows.snr_fit >= threshold].reset_index(drop=True)


def batches(rows, size, get, workers=6):
    with ThreadPoolExecutor(workers) as pool:
        parts = pool.map(get, [rows[k:k + size] for k in range(0, len(rows), size)])
        return pd.concat([part for part in parts if len(part)])


def by_targetid(sql):
    return lambda rows: pd.read_csv(io.StringIO(datalab.query(
        sql + f" in ({','.join(map(str, rows.targetid))})")))


def values(rows):
    return ",".join(f"({r.targetid},{r.ra:.6f},{r.dec:.6f})" for r in rows.itertuples())


def ls_dr10(rows):
    names = ["t.release", "t.ls_id", "t.type", "t.maskbits", "t.fitbits", "t.ebv", "t.shape_r",
             *columns(LS, ["g", "r", "i", "z", "w1", "w2"], "t."), *columns(GALAXY, "griz", "t.")]
    r = next(rows.itertuples())
    found = pd.read_csv(io.StringIO(datalab.query(
        f"select {r.targetid} as targetid,q3c_dist(t.ra,t.dec,{r.ra:.6f},{r.dec:.6f})*3600 as sep,"
        f"{','.join(names)} from ls_dr10.tractor t "
        f"where q3c_radial_query(t.ra,t.dec,{r.ra:.6f},{r.dec:.6f},1.0/3600) and t.brick_primary=1")))
    return found.sort_values("sep").head(1)


def vizier(table, names):
    def get(rows):
        lines = [f"-source={table}", "-out.max=9999", "-out.add=_1", "-out.add=_r", "-c.rs=1.0",
                 *[f"-out={name}" for name in names], "-c=<<====L",
                 *[f"{r.ra:.6f} {r.dec:+.6f}" for r in rows.itertuples()], "====L", ""]
        for attempt in range(4):
            try:
                text = urllib.request.urlopen(VIZIER, "\n".join(lines).encode(), timeout=120).read().decode()
                if "#INFO" in text:
                    break
            except OSError as error:
                text = repr(error)
            time.sleep(5)
        else:
            raise RuntimeError(text[:200])
        lines = [line.split("\t") for line in text.splitlines() if line and line[0] != "#"]
        found, header = [], None
        for k, line in enumerate(lines):
            if line[0].startswith("---"):
                header = lines[k - 2]
            elif header and lines[min(k + 1, len(lines) - 1)][0][:3] != "---" and line[0].strip() and line[0] != "_1":
                found.append(dict(zip(header, [value.strip() for value in line])))
        ids = {f"{r.ra:.6f} {r.dec:+.6f}": r.targetid for r in rows.itertuples()}
        table_rows = pd.DataFrame(found)
        if len(table_rows):
            table_rows.insert(0, "targetid", table_rows["_1"].map(ids))
            table_rows = table_rows.sort_values("_r", key=pd.to_numeric).drop_duplicates("targetid")
        return table_rows
    return get


def sdss(rows):
    fluxes = columns(["modelFlux_{b}", "modelFluxIvar_{b}", "extinction_{b}"], "ugriz", "p.")
    return pd.DataFrame(cas(
        f"SELECT CAST(q.k AS varchar(20)) AS targetid,n.distance*60 AS sep,p.objID,p.type,p.clean,"
        f"p.petroR50_r,{','.join(fluxes)},w.has_wise_phot,w.w1_nanomaggies,w.w1_nanomaggies_ivar,"
        f"w.w2_nanomaggies,w.w2_nanomaggies_ivar FROM (VALUES {values(rows)}) AS q(k,ra,dec) "
        "CROSS APPLY dbo.fGetNearestObjEq(q.ra,q.dec,0.025) n JOIN PhotoObjAll p ON p.objID=n.objID "
        "LEFT JOIN wiseForcedTarget w ON w.objID=p.objID"))


def ls_dr10_w34(rows):
    found = pd.read_csv(io.StringIO(datalab.query(
        f"select 1 as targetid,ls_id,{','.join(columns(LS, ['w3', 'w4'], ''))} "
        f"from ls_dr10.tractor where ls_id in ({','.join(map(str, rows.ls_id))})")))
    return rows[["targetid", "ls_id"]].merge(found.drop(columns="targetid"), on="ls_id")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    rows = sample()
    names = ["targetid", "ra", "dec", "release", "maskbits", "morphtype", "ebv",
             *columns(LS, ["g", "r", "z", "w1", "w2"], ""), *columns(GALAXY, "grz", "")]
    if not (OUT / "desi.csv").exists():
        phot = batches(rows, 60, by_targetid(
            f"select {','.join(names)} from desi_dr1.photometry where targetid"))
        zpix = batches(rows, 60, by_targetid(
            "select targetid,survey,program,coadd_exptime,coadd_numexp,coadd_numnight "
            "from desi_dr1.zpix where zcat_primary='t' and targetid"))
        phot.merge(zpix, on="targetid").to_csv(OUT / "desi.csv", index=False)
    if not (OUT / "target.csv").exists():
        batches(rows, 60, by_targetid(
            "select targetid,release,flux_g,flux_r,flux_z,flux_ivar_g,flux_ivar_r,flux_ivar_z "
            f"from {datalab.TABLE} where zcat_primary='t' and targetid"
        )).to_csv(OUT / "target.csv", index=False)
    rows = pd.read_csv(OUT / "desi.csv")
    catalogues = [("sdss", sdss, 40), ("ls_dr10", ls_dr10, 1)]
    if sys.argv[1:] == ["deep"]:
        catalogues = [(name, vizier(table, columns), size) for name, (table, columns, size) in DEEP.items()]
        cosmos = rows[rows.ra.between(148.5, 151.7) & rows.dec.between(0.6, 3.8)]
    for name, get, size in catalogues:
        if not (OUT / f"{name}.csv").exists():
            batches(cosmos if name.startswith("cosmos") else rows, size, get).to_csv(OUT / f"{name}.csv", index=False)
        print(name, len(pd.read_csv(OUT / f"{name}.csv")), "of", len(rows))
    w34 = by_targetid(f"select targetid,{','.join(columns(LS, ['w3', 'w4'], ''))} "
                      "from desi_dr1.photometry where targetid")
    for name, get in (("desi", w34), ("ls_dr10", ls_dr10_w34)):
        if not (OUT / f"{name}_w34.csv").exists():
            matched = pd.read_csv(OUT / f"{name}.csv")
            batches(matched, 40, get).to_csv(OUT / f"{name}_w34.csv", index=False)
            print(name, "W3 and W4", len(pd.read_csv(OUT / f"{name}_w34.csv")), "of", len(matched))
