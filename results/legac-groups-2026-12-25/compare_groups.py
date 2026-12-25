import pandas as pd,numpy as np
from scipy.stats import ks_2samp
R='results/fit-review-2026-12-24/'
d=pd.read_csv('results/legac-cosmos2020-prep-2026-12-24/ages.csv')
g=pd.concat([pd.read_csv(R+'legac/galaxies.csv').assign(new=False),pd.read_csv(R+'legac-2020/galaxies.csv').assign(new=True)]); g['t']=g.target.str.split('-',n=1).str[1]
d=d.merge(g.drop(columns=['target','z','age','universe']),left_on=['target','refit'],right_on=['t','new'],how='left')
k=d[d.on2020&(d.young<.1)].copy(); k['mask']=k.target.str.split('_').str[0]; k['inside']=k.refit
print(len(k),k.sn.isna().sum(),k['mask'].nunique())
C=['z','sn','logmass','sigma_smooth','velocity_offset','logzsol','afe','diffuse_tau_noll','spec_chi2','phot_chi2','noise_percent']
for c in C:
    a,b=k[~k.inside][c],k[k.inside][c]; print('%-16s out %.3f in %.3f KS p %.3g'%(c,a.median(),b.median(),ks_2samp(a,b).pvalue))
# trend of each with cosmic time, per group
rng=np.random.default_rng(3); x=k.universe.values; ins=k.inside.values.astype(float); X0=x-x.mean()
idx=rng.integers(0,len(k),(3000,len(k)))
def fit(M,y,ix=None):
    return np.linalg.lstsq(M,y,rcond=None)[0]
def gap(cov,extra=False,y=None,mask_fe=False):
    y=k.age.values if y is None else y
    cols=[np.ones(len(k)),X0,ins,X0*ins]
    for c in cov:
        v=k[c].values.astype(float); v=(v-v.mean())/v.std(); cols.append(v)
        if extra: cols+= [v*X0]
    if mask_fe: cols+= [(k['mask']==m).values.astype(float) for m in sorted(k['mask'].unique())[1:]]
    M=np.stack(cols,1); b=fit(M,y); bs=np.array([fit(M[i],y[i])[3] for i in idx[:1000]]); return b[1],b[3],bs.std()
for c in C[1:4]+['velocity_offset','noise_percent']:
    s=[np.polyfit(q.universe,q[c],1)[0] for q in (k[~k.inside],k[k.inside])]; print('trend per Gyr',c,np.round(s,3), 'gap err',[round(v,3) for v in gap([],y=k[c].values.astype(float))[1:]])
print('gap raw',gap([]))
for cov in (['logmass'],['sn'],['sigma_smooth'],['velocity_offset'],['logmass','sn','sigma_smooth'],['logmass','sn','sigma_smooth','velocity_offset']):
    print('gap with',cov,np.round(gap(cov),2),'cov also bends slope',np.round(gap(cov,True),2))
print('gap mask fixed',np.round(gap([],mask_fe=True),2))
t=k.groupby('mask').agg(n=('age','size'),inside=('inside','mean'),z=('z','median'),v=('velocity_offset','median'),age=('age','median')); print(t.round(2).to_string())
# resample masks
ms=k['mask'].unique(); G={m:np.flatnonzero((k['mask']==m).values) for m in ms}; bs=[]
for _ in range(3000):
    i=np.concatenate([G[m] for m in rng.choice(ms,len(ms))]); a,b=i[ins[i]==0],i[ins[i]==1]; y=k.age.values
    bs.append((np.polyfit(x[b],y[b],1)[0]-np.polyfit(x[a],y[a],1)[0], np.polyfit(x[i],y[i],1)[0]))
print('mask bootstrap err gap, all slope',np.std(bs,0))
k.to_pickle('results/legac-groups-2026-12-25/k.pkl')
