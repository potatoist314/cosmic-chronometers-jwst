"""Table, flags and stacked residuals of the 30 DESI fits: python check_fits.py. Same rules as results/legac-199-look-2026-12-22.

Reads run-1, run-2 and run-3; writes parameters.csv, flags.csv (with eye_notes.tsv, once written) and stacked_residuals.csv.
"""
import json
import re
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np
import pandas as pd
from astropy.cosmology import Planck18
from scipy.signal import find_peaks
from scipy.stats import gaussian_kde

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "external/sedpy_jax")]
from per_galaxy_diagnostics import load_galaxy  # noqa: E402

FITS = sorted(HERE.glob("run-[123]/fits/*/*/ceridwen_derived_outputs.h5"))


def bounds(t):
    if t.startswith("{"):
        d=json.loads(t); return d.get("low"),d.get("high")
    d=dict(re.findall(r"(\w+)=([-\d.e]+)",t)); lo=d.get("mini",d.get("low")); hi=d.get("maxi",d.get("high"))
    return (float(lo) if lo else None, float(hi) if hi else None)
def one(p):
    g=load_galaxy(p.parent); w=np.exp(g.log_weights-g.log_weights.max()); w/=w.sum()
    r=dict(folder=str(p.parent),targetid=g.target.split('-')[0],z=g.z,sn=g.catalogue_sn,sigma_cat=g.sigma_star_kms)
    rng=np.random.default_rng(1); idx=rng.choice(len(w),4000,p=w)
    for k,v in g.samples.items():
        v=v.reshape(len(w),-1)
        if k=="logsfr_ratios":
            r["ratio_absmax"]=float(np.abs(np.median(v[idx],0)).max()); continue
        x=v[:,0][idx]; q=np.quantile(x,[.025,.16,.5,.84,.975])
        r[k+"_q16"],r[k],r[k+"_q84"]=q[1:4]
        lo,hi=bounds(g.prior_text[k]) if k in g.prior_text else (None,None)
        if lo is not None and hi is not None:
            d=.05*(hi-lo); r[k+"_lo"]=lo; r[k+"_hi"]=hi
            r[k+"_edgelo"]=(x<lo+d).mean(); r[k+"_edgehi"]=(x>hi-d).mean()
        kd=gaussian_kde(x); s=np.linspace(q[0]-.3*(q[4]-q[0]),q[4]+.3*(q[4]-q[0]),200); y=kd(s); y/=y.max()
        pk,pr=find_peaks(y,height=.25,prominence=.12); r[k+"_npeak"]=len(pk)
    e=g.sfh_edges_gyr; f=g.mass_fraction_draws; f=f/f.sum(1,keepdims=True)
    def young(t): return f@np.clip((t-e[:-1])/np.diff(e),0,1)
    for t in (.1,.5,1,2): r[f"f{t}"]=np.median(young(t)); r[f"f{t}_q16"]=np.quantile(young(t),.16)
    r["f_last"]=np.median(f[:,-1]); U=Planck18.age(g.z).value; r["U"]=U; old=1-young(U); r["f_overU_q16"],r["f_overU"],r["f_overU_q84"]=np.quantile(old,[.16,.5,.84])
    a=g.mass_weighted_age_draws; r["age_q16"],r["age"],r["age_q84"]=np.quantile(a,[.16,.5,.84])
    kd=gaussian_kde(a); s=np.linspace(a.min(),a.max(),200); y=kd(s); r["age_npeak"]=len(find_peaks(y/y.max(),height=.25,prominence=.12)[0])
    d=g.derived_phot; m=d["mask"].astype(bool); pu=d["pull"]
    r["phot_n"]=m.sum(); r["phot_chi2"]=(pu[m]**2).sum(); i=np.argmax(np.where(m,abs(pu),0)); r["phot_worst"]=g.phot["filters"][i]; r["phot_worst_pull"]=pu[i]; r["phot_n3"]=(abs(pu[m])>3).sum()
    r["phot_worst_frac"]=(d["observed"][i]/d["posterior_q50"][i]-1)
    d=g.derived_spec; m=d["mask"].astype(bool); pu=d["pull"][m]; r["spec_n"]=m.sum(); r["spec_chi2"]=(pu**2).sum(); r["spec_n4"]=(abs(pu)>4).sum(); r["spec_maxpull"]=pu[np.argmax(abs(pu))]
    r["spec_raw"]=(((d["observed"]-d["posterior_q50"])/d["uncertainty"])[m]**2).mean()
    # runs: correlated residuals
    rest=g.spec["wavelength"][m]/(1+g.z); b=((rest-rest.min())//15).astype(int); c=np.bincount(b); 
    bp=np.bincount(b,pu)/np.sqrt(np.maximum(c,1)); bp=np.where(c>8,bp,0); j=np.argmax(abs(bp)); r["spec_bin_pull"]=bp[j]; r["spec_bin_wave"]=rest.min()+15*j+7.5
    r["wmin"],r["wmax"]=rest.min(),rest.max(); r["ess"]=g.diagnostics.get("posterior_weight_ess"); r["passed"]=g.diagnostics["passed"]; r["wall_s"]=g.wall_time_s; r["logZ"]=g.log_evidence; r["logZ_err"]=g.log_evidence_err; r["finite"]=all(np.isfinite(q[k][q["mask"].astype(bool)]).all() for q in (g.derived_phot,g.derived_spec) for k in ("posterior_q16","posterior_q50","posterior_q84"))
    return r


TWO = set()  # target ids with two age peaks, by eye
L={'logzsol':'[Fe/H]','afe':'[alpha/Fe]','cfe':'[C/Fe]','nfe':'[N/Fe]','diffuse_tau_noll':'tau_V','diffuse_delta':'dust slope','diffuse_Ebump':'UV bump','dust_ratio':'young-star dust ratio','sigma_smooth':'velocity dispersion','zh_beta_unit':'metallicity history slope','logmass':'log mass','log_f_calib':'error floor'}
A=('logzsol','afe','cfe','nfe','diffuse_tau_noll'); MAIN='abundance or dust amount at prior edge'; OTHER='other parameter at prior edge'
def rules(r):
    o=[]
    if not np.isfinite(r.phot_chi2) or not np.isfinite(r.spec_chi2): o.append(('failed fit','all predicted fluxes NaN','finite'))
    for p,l in L.items():
        for e,n in(('lo','lower'),('hi','upper')):
            v=r[f'{p}_edge{e}']
            lim=r[p+'_'+e]; lim=f'{100*np.exp(lim):.0f}%' if p=='log_f_calib' else f'{lim:.0f} km/s' if p=='sigma_smooth' else f'{lim:.2f}'
            if v>.2: o.append((MAIN if p in A else OTHER,f'{l}: {100*v:.0f}% of posterior in the {n} 5% of the prior ({lim})','>20%'))
    if r.targetid in TWO or r.age_npeak>=2: o.append(('two peaks','two separate peaks in age','by eye'))
    if r.f1>=.1 or r.f2>=.25: o.append(('young stars',f'{100*r.f1:.0f}% of mass formed in last 1 Gyr, {100*r.f2:.0f}% in last 2 Gyr','>=10% in 1 Gyr or >=25% in 2 Gyr (about 0.5% in last 2 Gyr of nearby massive early types, arXiv:1912.06700)'))
    if r.f_overU>=.1: o.append(('stars older than the Universe',f'{100*r.f_overU:.0f}% of mass (16-84%: {100*r.f_overU_q16:.0f}-{100*r.f_overU_q84:.0f}%) is older than the Universe at this redshift, {r.U:.1f} Gyr (Planck18)','>=10% of mass'))
    if r.f_last>=.5: o.append(('age at grid end',f'{100*r.f_last:.0f}% of mass in the 12.75-15 Gyr bin','>=50%'))
    if r.logzsol_q84<-.55: o.append(('low [Fe/H]',f'[Fe/H] {r.logzsol:.2f} (84th percentile {r.logzsol_q84:.2f})','84th percentile < -0.55 (lowest LEGA-C quiescent, arXiv:2303.03412 Fig 4)'))
    if r.afe<-.10 or r.afe>.58: o.append(('odd [alpha/Fe]',f'[alpha/Fe] {r.afe:.2f}','outside -0.10 to 0.58 (LEGA-C quiescent mean +-2 sd, arXiv:2308.03441)'))
    if r.diffuse_tau_noll_q16>.69: o.append(('high dust',f'tau_V {r.diffuse_tau_noll:.2f} (16th percentile {r.diffuse_tau_noll_q16:.2f})','16th percentile > 0.69 (median of star-forming LEGA-C, arXiv:2502.03021 Table 2)'))
    d=(r.sigma_smooth-r.sigma_cat)/((r.sigma_smooth_hi-r.sigma_smooth_lo)/6)
    if abs(d)>=2: o.append(('dispersion off',f'{r.sigma_smooth:.0f} against {r.sigma_cat:.0f} km/s ({d:+.1f} catalogue errors)','>=2 errors'))
    c=r.phot_chi2/r.phot_n
    if c>=3 or abs(r.phot_worst_pull)>=4: o.append(('poor photometry fit',f'chi2/N {c:.1f}, worst band {r.phot_worst} {r.phot_worst_pull:+.1f} sigma','chi2/N >=3 or a band >=4 sigma'))
    s=r.spec_chi2/r.spec_n; f=100*np.exp(r.log_f_calib)
    if s>=1.5 or f>=9 or r.spec_n4>=5: o.append(('poor spectrum fit',f'chi2/N {s:.2f}, error floor {f:.1f}%, {r.spec_n4:.0f} pixels beyond 4 sigma','chi2/N >=1.5, floor >=9% or >=5 pixels'))
    return o


def residuals(p):
    """Residual (observed/model - 1, %) of the fitted pixels in 5 A bins, rest and observed frame."""
    g = load_galaxy(p.parent)
    d, wave = g.derived_spec, g.spec["wavelength"]
    m = d["mask"].astype(bool)
    y = 100 * (d["observed"][m] / d["posterior_q50"][m] - 1)
    e = 100 * d["uncertainty"][m] / d["posterior_q50"][m]
    out = []
    for frame, x in (("rest", wave[m] / (1 + g.z)), ("observed", wave[m])):
        b = (x // 5).astype(int)
        t = pd.DataFrame(dict(b=b, y=y, v=e**2)).groupby("b").agg(y=("y", "mean"), v=("v", "sum"), n=("y", "size"))
        out.append(pd.DataFrame(dict(targetid=g.target.split("-")[0], z=g.z, frame=frame, wave=5.0 * t.index + 2.5,
                                     residual_pct=t.y.values, error_pct=np.sqrt(t.v.values) / t.n.values)))
    return pd.concat(out)


if __name__ == "__main__":
    with Pool(6) as pool:
        table = pd.DataFrame(pool.map(one, FITS, chunksize=1))
        stack = pd.concat(pool.map(residuals, FITS, chunksize=1))
    targets = pd.read_csv(HERE / "targets.csv", dtype={"targetid": str}).set_index("targetid")
    group = targets["bin"]
    table["zbin"] = table.targetid.map(group)
    table = table.sort_values("z").reset_index(drop=True)
    found = [rules(r) for _, r in table.iterrows()]
    table["kinds"] = ["; ".join(dict.fromkeys(k for k, _, _ in o)) for o in found]
    table["measured"] = ["; ".join(v for _, v, _ in o) for o in found]
    table.to_pickle(HERE / "table.pkl")
    notes = HERE / "eye_notes.tsv"
    note = dict(line.rstrip("\n").split("\t") for line in notes.open()) if notes.exists() else {}
    flags = pd.DataFrame(dict(
        targetid=table.targetid, z=table.z.round(4), redshift_group=table.zbin, spectrum_sn=table.sn.round(1),
        looked_at=np.where(table.targetid.isin(note), "yes", "no"),
        result=np.where(table.kinds != "", "odd", np.where(table.targetid.map(note).fillna("ok").str.strip() == "ok", "clean", "minor")),
        what_is_odd=table.kinds, measured_value=table.measured,
        threshold=["; ".join(dict.fromkeys(f"{k}: {h}" for k, _, h in o)) for o in found],
        eye_note=table.targetid.map(note), age_gyr=table.age.round(2), planck18_age_at_z_gyr=table.U.round(2),
        age_above_planck18=np.where(table.age > table.U, "yes", "no")))
    flags.to_csv(HERE / "flags.csv", index=False)
    names = {"age": "mass_weighted_age_gyr", "logmass": "log_formed_mass", "logzsol": "fe_h", "afe": "alpha_fe", "cfe": "c_fe",
             "nfe": "n_fe", "diffuse_tau_noll": "tau_v", "diffuse_delta": "dust_slope", "diffuse_Ebump": "uv_bump",
             "sigma_smooth": "sigma_kms"}
    out = table[["targetid", "z", "zbin", "sn"]].rename(columns={"zbin": "redshift_group", "sn": "spectrum_sn"})
    for key, name in names.items():
        for end, tag in (("_q16", "_p16"), ("", ""), ("_q84", "_p84")):
            out[name + tag] = table[key + end]
    for end, tag in (("_q16", "_p16"), ("", ""), ("_q84", "_p84")):
        out["noise_fraction_pct" + tag] = 100 * np.exp(table["log_f_calib" + end])
    out = out.assign(sigma_starlight_kms=table.sigma_cat, mass_fraction_last_1gyr=table.f1, mass_fraction_last_2gyr=table.f2,
                     mass_fraction_12_75_to_15gyr=table.f_last, spectrum_pixels=table.spec_n, spectrum_chi2_per_pixel=table.spec_chi2 / table.spec_n,
                     spectrum_chi2_per_pixel_desi_errors=table.spec_raw, photometry_bands=table.phot_n,
                     photometry_chi2_per_band=table.phot_chi2 / table.phot_n, worst_band=table.phot_worst, worst_band_sigma=table.phot_worst_pull,
                     log_evidence=table.logZ, log_evidence_err=table.logZ_err, ess=table.ess)
    out.round(4).to_csv(HERE / "parameters.csv", index=False)
    stack["redshift_group"] = stack.targetid.map(group)
    stack.round(4).to_csv(HERE / "stacked_residuals.csv", index=False)
    print(len(table), "fits; passed", int(table.passed.sum()), "finite", int(table.finite.sum()))
    show = table.assign(chi_s=table.spec_chi2 / table.spec_n, chi_p=table.phot_chi2 / table.phot_n, noise=100 * np.exp(table.log_f_calib))
    print(show[["targetid", "z", "zbin", "sn", "ess", "wall_s", "age", "U", "logzsol", "afe", "cfe", "nfe", "diffuse_tau_noll", "sigma_smooth",
                "sigma_cat", "noise", "chi_s", "spec_raw", "spec_n4", "chi_p", "phot_worst", "phot_worst_pull", "kinds"]].round(2).to_string())
    print(show.groupby("zbin")[["z", "chi_s", "spec_raw", "noise", "chi_p"]].median().round(2).to_string())
