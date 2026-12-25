import pandas as pd,numpy as np
from astropy.table import Table
k=pd.read_pickle('results/legac-groups-2026-12-25/k.pkl')
c=Table.read('data/raw/legac_dr3/legac_DR3.fits',hdu=1); c=c[[n for n in c.colnames if len(c[n].shape)<=1]].to_pandas()
print([n for n in c.columns if 'RA' in n.upper() or 'DEC' in n.upper() or 'SPECT' in n.upper() or 'MASK' in n.upper()][:12])
s=c['SPECT_ID'].map(lambda v:v.decode() if isinstance(v,bytes) else str(v)).str.strip(); ra=dict(zip(s,c[[n for n in c if n.upper().startswith('RA')][0]])); de=dict(zip(s,c[[n for n in c if n.upper().startswith('DEC')][0]]))
k['ra'],k['dec']=k.target.map(ra),k.target.map(de); print(k.ra.isna().sum()); k=k.dropna(subset=['ra'])
print(k.groupby('inside')[['ra','dec']].describe().T.round(2).to_string())
x,y,ins=k.universe.values,k.age.values,k.inside.values
def gap(m): return np.polyfit(x[m],y[m],1)[0]-np.polyfit(x[~m],y[~m],1)[0]
def z(m):
    e=0
    for q in (m,~m):
        p=np.polyfit(x[q],y[q],1); r=y[q]-np.polyval(p,x[q]); e+=r.var(ddof=2)/((x[q]-x[q].mean())**2).sum()
    return gap(m)/e**.5
print('gap',gap(ins),'z',z(ins))
rng=np.random.default_rng(4)
# real galaxies shuffled between positions
perm=[abs(gap(rng.permutation(ins))) for _ in range(5000)]; print('shuffled labels p',np.mean(np.array(perm)>=gap(ins)))
# other sky patches with the same number of galaxies: discs about random points, and cuts at every angle
P=np.c_[(k.ra-k.ra.mean())*np.cos(np.radians(2.2)),k.dec-k.dec.mean()]; n=ins.sum(); disc=[];lab=[]
for _ in range(3000):
    d=np.hypot(*(P-P[rng.integers(len(P))]-rng.normal(0,.1,2)).T); m=np.zeros(len(P),bool); m[np.argsort(d)[:n]]=1; disc.append(gap(m)); lab.append(np.mean(m==ins))
disc=np.array(disc); print('random discs: 5,50,95 %',np.percentile(disc,[5,50,95]).round(2),'max',disc.max().round(2),'share >= gap',np.mean(np.abs(disc)>=gap(ins)))
for a in range(0,180,20):
    q=P@[np.cos(np.radians(a)),np.sin(np.radians(a))]; print(a,round(gap(q>np.median(q)),2),end='; ')
print()
mixed=k.groupby('mask').inside.transform('mean').between(.05,.95).values
for nm,q in(('mixed masks',mixed),):
    j=np.flatnonzero(q); b=[]
    for _ in range(3000):
        i=rng.choice(j,len(j)); b.append(np.polyfit(x[i][ins[i]],y[i][ins[i]],1)[0]-np.polyfit(x[i][~ins[i]],y[i][~ins[i]],1)[0])
    m=ins&q; o=~ins&q; print(nm,m.sum(),o.sum(),np.polyfit(x[m],y[m],1)[0].round(2),np.polyfit(x[o],y[o],1)[0].round(2),'err',np.std(b).round(2))
for lo,hi in((5.6,6.5),(6.5,7.0),(7.0,7.5),(7.5,8.2)):
    q=(x>=lo)&(x<hi); print(lo,hi,(q&ins).sum(),(q&~ins).sum(),np.median(y[q&ins]).round(2),np.median(y[q&~ins]).round(2))
