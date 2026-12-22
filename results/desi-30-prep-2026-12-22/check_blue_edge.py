"""Error of the broadened C/N response against distance from the first template wavelength: the templates
are cut at 13 wavelengths from 3515 to 3635 A and compared with the uncut ones, at the four corners of the
[C/Fe], [N/Fe] prior. python check_blue_edge.py RESULTS_FOLDER WORKTREE TARGETID SCRATCH_FOLDER"""
import json,os,sys,warnings
from pathlib import Path
O=Path(sys.argv[1]); ROOT=Path(sys.argv[2]); target=sys.argv[3]; os.chdir(ROOT)
sys.path[:0]=[str(ROOT),str(ROOT/"ceridwen"),str(ROOT/"external/sedpy_jax"),str(ROOT/"scripts")]
warnings.simplefilter("ignore")
import numpy as np
from types import SimpleNamespace
from astropy.io import fits
cfg=json.loads((O/"experiment.json").read_text()); (arm,)=cfg["arms"].values()
st={**cfg["settings"],**arm["settings"]}; st.pop("sampler")
nb=json.loads((ROOT/"notebooks/ceridwen_integrated_photometry_spectra.ipynb").read_text())
cells=["".join(c["source"]) if c["cell_type"]=="code" else "" for c in nb["cells"]]
os.environ.update(CERIDWEN_RESULT_DIR=sys.argv[4]+"/edge-"+target,CERIDWEN_TARGET_ID=target,CERIDWEN_PLOTS="0")
sp={}
for i,s in enumerate(cells[:11]):
    if "SETTINGS = {" in s: s+=f"\nSETTINGS.update({st!r})\n"
    if i==10: s=s[:s.index("model_parameter_block_text")]
    exec(compile(s,f"c{i}","exec"),sp)
from ceridwen.ssps.abundance_response import AlfCNResponse
R=sp["cn_response"]; obs=sp["spectrum_obs"]; z=sp["z_catalog"]
w=np.asarray(obs.wavelength); keep=(w/(1+z)>3400)&(w/(1+z)<4200)
sub=SimpleNamespace(wavelength=w[keep],instrument=SimpleNamespace(sigma_kms_at=lambda x: np.interp(x,w,np.asarray(obs.instrument.sigma_kms_at(w)))))
rest=w[keep]/(1+z); T=R.templates[:,1:,1:,:]; m0=R.wave<4300
def ratio(cut):
    m=m0&(R.wave>=cut); r=AlfCNResponse(R.wave[m],T[...,m],sigma_catalog=R.sigma_catalog)
    p,_=r.projected_templates(sub,z,R.sigma_catalog); out=[]
    for c,n in ((.5,1.),(-.3,-.3),(.5,-.3),(-.3,1.)):
        ci=1 if c>0 else 2; ni=3 if n>0 else 4; x=5+(ci-1)*2+ni-3
        a,b=abs(c)/.15,abs(n)/.3
        q=1+(a*p[ci]+b*p[ni]+a*b*p[x])/p[0]; q[...,rest<cut]=1; out.append(q)
    return np.array(out)
full=ratio(0.); inst=sub.instrument.sigma_kms_at(w[keep]); tot=np.hypot(R.sigma_catalog,inst); ext=np.sqrt(tot**2-1e4)
k=np.argmin(abs(rest-3520)); print(target,f"z {z:.3f} sigma {R.sigma_catalog:.0f} total {tot[k]:.0f} km/s kernel {ext[k]*3520/2.998e5:.2f} A; |ratio-1| max at 3501-3530: {abs(full[...,(rest>3501)&(rest<3530)]-1).max():.3f}")
dist=np.arange(0,31,1.); err=[]
for cut in np.arange(3515,3636,10.):
    e=abs(ratio(cut)/full-1).max(axis=(0,1,2)); err.append([e[(rest>=cut+d)&(rest<cut+60)].max() for d in dist])
err=np.array(err)
for d,a,b in zip(dist,err.max(0),np.median(err,0)): print(f"{d:4.0f} A  worst {100*a:8.4f} %  median {100*b:8.4f} %")
