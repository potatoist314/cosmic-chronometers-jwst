"""Four panels per galaxy (a spectrum, b photometry, c corner, d star formation history): python plot_fits.py FOLDER.

Same figures as results/legac-199-look-2026-12-22; reads table.pkl of check_fits.py.
"""
import re
import sys
import warnings
from multiprocessing import Pool
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import corner
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "external/sedpy_jax")]
import spectral_figures as sf  # noqa: E402
from per_galaxy_diagnostics import load_galaxy  # noqa: E402

warnings.filterwarnings("ignore")
OUT = Path(sys.argv[1])
BASE = dict(mpl.rcParamsDefault)
T = pd.read_pickle(HERE / "table.pkl").set_index("targetid")


def one(sid):
    mpl.rcParams.update({k:v for k,v in BASE.items() if k not in('backend','backend_fallback')}); mpl.rcParams.update(sf.FIT_FIGURE_RCPARAMS); 
    t=T.loc[sid]
    g=load_galaxy(Path(t.folder)); z=g.z; d=g.derived_spec; m=d['mask'].astype(bool); U=1e29
    lam=g.spec['wavelength']; lo,hi=lam[m].min()-25,lam[m].max()+25; k=(lam>lo)&(lam<hi)
    n=lambda y:np.where(m,y,np.nan)[k]*U
    fig,ax=plt.subplots(2,1,figsize=(12,7),gridspec_kw={'height_ratios':[3,1]},sharex=True)
    ex=k&~m; ax[0].scatter(lam[ex],d['observed'][ex]*U,s=4,color='0.75',linewidths=0,label='DESI excluded',rasterized=True)
    ax[0].plot(lam[k],n(d['observed']),color='0.15',lw=.5,label='DESI fitted pixels')
    ax[0].plot(lam[k],n(d['posterior_q50']),color='tab:red',lw=1.2,label='Ceridwen joint posterior median')
    ax[0].fill_between(lam[k],n(d['posterior_q16']),n(d['posterior_q84']),color='tab:red',alpha=.25,label='16-84% posterior')
    q=np.nanpercentile(n(d['observed']),[.2,99.8]); ax[0].set_ylim(q[0]-.15*np.ptp(q),q[1]+.15*np.ptp(q)); ax[0].set_xlim(lo,hi)
    ax[0].set(ylabel=r'$F_\nu$ [$\mu$Jy]'); fig.legend(*ax[0].get_legend_handles_labels(),loc='lower center',frameon=False,ncol=4,fontsize=8)
    ax[1].axhspan(-1,1,color='0.85',alpha=.55,linewidth=0); ax[1].axhline(0,color='k',lw=.8)
    ax[1].plot(lam[k],np.where(m,d['pull'],np.nan)[k],color='0.35',lw=.45); ax[1].set_ylabel('pull')
    sf.mark_absorption_features(ax[0],z,show_labels=False); sf.mark_absorption_features(ax[1],z,xlabel='observed vacuum wavelength [angstrom]')
    sf.mark_rest_wavelength_axis(ax[0],z,label='rest-frame vacuum wavelength [angstrom]',title=f'DESI {sid}, $z={z:.3f}$')
    sf.spectral_tight_layout(rect=(0,.04,1,1)); fig.savefig(OUT/f'{sid}_a.png',dpi=150); plt.close(fig)
    from per_galaxy_diagnostics import _band_labels
    p=g.derived_phot; U=3.631e9; names=[{'w1':'W1','w2':'W2'}.get(n.split('_')[-1].lower(),n.split('_')[-1].rstrip('0')) for n in g.phot['filters']]
    fig,(ab,_)=sf.plot_photometry_fit(names,p['wavelength'],p['observed']*U,p['uncertainty']*U,p['posterior_q16']*U,p['posterior_q50']*U,p['posterior_q84']*U,redshift=z,data_label='SDSS and WISE',spectral_range=(lam[m].min(),lam[m].max()),mask=p['mask'].astype(bool))
    lo_,hi_=ab.get_ylim(); tk=[q*10**e for e in range(-1,6) for q in (1,1.5,2,3,5,7) if lo_<q*10**e<hi_]; sf.set_plain_log_ticks(ab.yaxis,tk)
    h,l=ab.get_legend_handles_labels(); ab.legend(h,[q.replace('LEGA-C','DESI').replace('spectroscopic data range','spectrum range') for q in l],frameon=False,loc='lower right')
    fig.savefig(OUT/f'{sid}_b.png',dpi=150); plt.close(fig)
    w=np.exp(g.log_weights-g.log_weights.max()); w/=w.sum(); i=np.random.default_rng(1).choice(len(w),4000,p=w)
    x=lambda q:g.samples[q].reshape(len(w),-1)[:,0][i]
    E=g.sfh_edges_gyr; lr=g.samples['logsfr_ratios'].reshape(len(w),-1)[i]
    f=10**-np.concatenate([np.zeros((len(lr),1)),np.cumsum(lr,1)],1)*np.diff(E); f/=f.sum(1,keepdims=True); age=(f*.5*(E[1:]+E[:-1])).sum(1)
    joint=round(float(np.median(age)-t.age),2)
    P=[(r'$\log_{10}(M_\star/M_\odot)$',x('logmass')),(r'$[\mathrm{Fe}/\mathrm{H}]$',x('logzsol')),(r'$[\alpha/\mathrm{Fe}]$',x('afe')),(r'$[\mathrm{C}/\mathrm{Fe}]$',x('cfe')),(r'$[\mathrm{N}/\mathrm{Fe}]$',x('nfe')),(r'$\tau_{\mathrm{diffuse}}$',x('diffuse_tau_noll')),(r'$f_{\mathrm{calib}}\,[\%]$',100*np.exp(x('log_f_calib'))),(r'$\sigma_\star\,[\mathrm{km\,s^{-1}}]$',x('sigma_smooth'))]
    P.append((r'$t_{\mathrm{MW}}\,[\mathrm{Gyr}]$',age))
    X={'dust slope':('diffuse_delta',r'$\delta_{\mathrm{dust}}$'),'UV bump':('diffuse_Ebump',r'$E_{\mathrm{bump}}$'),'metallicity history slope':('zh_beta_unit',r'$\beta_{Z}$')}
    P+=[(l,x(k)) for n,(k,l) in X.items() if n+':' in t.measured]
    rg=[(a.min()-1e-3*(1+abs(a.min())),a.max()+1e-3*(1+abs(a.max()))) for _,a in P]
    fig=corner.corner(np.column_stack([a for _,a in P]),labels=[l for l,_ in P],range=rg,bins=40,color='#0072B2',smooth=1.2,smooth1d=1.0,plot_datapoints=False,plot_density=True,plot_contours=True,fill_contours=False,hist_kwargs={'linewidth':1.5},contour_kwargs={'linewidths':1.0},quantiles=[.16,.5,.84],title_quantiles=[.16,.5,.84],show_titles=True,title_kwargs={'fontsize':19},label_kwargs={'fontsize':24},max_n_ticks=3,labelpad=.12,levels=(.68,.95))
    for a in fig.axes:
        a.tick_params(labelsize=15); q=a.title; q.set_ha('left'); q.set_x(0)
        for c in a.collections: 
            if type(c).__name__ in('QuadMesh','PcolorQuadMesh','PolyQuadMesh'): c.set_rasterized(True)
    fig.savefig(OUT/f'{sid}_c.png',bbox_inches='tight',dpi=62); plt.close(fig)
    r=np.quantile(f/np.diff(E),[.16,.5,.84],0)
    fig,a=plt.subplots(figsize=(7.5,4.5)); a.stairs(r[1],E,color='tab:green'); a.stairs(r[2],E,baseline=r[0],fill=True,color='tab:green',alpha=.25)
    a.set(yscale='log',xlabel='lookback time [Gyr]',ylabel=r'SFR / formed mass [Gyr$^{-1}$]',ylim=(max(1e-5,np.min(r[0][r[0]>0])*.5),r[2].max()*2)); fig.tight_layout(); fig.savefig(OUT/f'{sid}_d.png',dpi=150); plt.close(fig)
    return joint

if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    with Pool(6) as pool:
        difference = pool.map(one, list(T.index), chunksize=1)
    print(len(T), "galaxies; age difference from the table, min and max:", min(difference), max(difference))
