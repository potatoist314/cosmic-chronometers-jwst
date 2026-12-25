import pandas as pd,numpy as np
R='results/fit-review-2026-12-24/'
d=pd.read_csv('results/legac-cosmos2020-prep-2026-12-24/ages.csv'); k=d[d.on2020&(d.young<.1)]
b=pd.concat([pd.read_csv(R+'legac/bands.csv').assign(run='old'),pd.read_csv(R+'legac-2020/bands.csv').assign(run='new')])
b['t']=b.target.str.split('-',n=1).str[1]
b=b.merge(k[['target','refit','universe','age','new_in_347']].rename(columns={'target':'t'}),on='t')
b=b[(b.run=='new')==b.refit]; b=b[b.used.astype(bool)]
b['pct']=100*(b.flux-b.model)/b.model
print(b.groupby('refit').t.nunique())
rng=np.random.default_rng(0)
def se(x): x=np.asarray(x); return np.median(x[rng.integers(0,len(x),(1000,len(x)))],1).std()
rows=[]
for band,g in b.groupby('band'):
    o,i=g[~g.refit],g[g.refit]
    if min(len(o),len(i))<20: print('few',band,len(o),len(i)); continue
    # slope of the residual with cosmic age per group
    f=lambda q:(np.polyfit(q.universe,q.sigma,1)[0],)
    rows.append((band,g.rest.median(),len(o),len(i),o.sigma.median(),i.sigma.median(),i.sigma.median()-o.sigma.median(),np.hypot(se(o.sigma),se(i.sigma)),o.pct.median(),i.pct.median(),f(o)[0],f(i)[0],(o.sigma.abs()>2).mean(),(i.sigma.abs()>2).mean()))
t=pd.DataFrame(rows,columns='band rest n_out n_in sig_out sig_in diff err pct_out pct_in tr_out tr_in bad_out bad_in'.split()).sort_values('rest'); print(t.round(2).to_string())
# colours of the data: NUV-ish minus r etc
p=b.pivot_table(index='t',columns='band',values='flux'); m=b.drop_duplicates('t').set_index('t')
print([c for c in p.columns])
sys_name={'galex_NUV':'GALEX NUV','cfht_megacam_u_9302':'u','cfht_megacam_us_9301':'u*'}
out=[]
for band,g in b.groupby('band'):
    for r,q in g.groupby('refit'):
        out.append(dict(band=band,label=sys_name.get(band,band.replace('subaru_suprimecam_','').replace('hsc_','HSC ').replace('vista_vircam_','').replace('spitzer_irac_ch','IRAC')),rest_um=g.rest.median()/1e4,group='inside' if r else 'outside',n=len(q),median_sigma=q.sigma.median(),error=se(q.sigma),p16=q.sigma.quantile(.16),p84=q.sigma.quantile(.84),median_percent=q.pct.median()))
o=pd.DataFrame(out).sort_values(['rest_um','group']); o.round(4).to_csv('results/legac-groups-2026-12-25/band_residuals.csv',index=False)
w=o.pivot(index='band',columns='group'); uv=w.rest_um.inside<.32
D=w.median_sigma.inside-w.median_sigma.outside; E=np.hypot(w.error.inside,w.error.outside)
print('UV bands',uv.sum(),'largest |diff|',D[uv].abs().max().round(2),'mean',D[uv].mean().round(3),'z',(D/E)[uv].round(1).to_dict()); print('all bands largest',D.abs().max())
# does the residual depend on group at fixed redshift? and the data's own UV colour
c=b.pivot_table(index='t',columns='band',values='flux'); m=b.drop_duplicates('t').set_index('t')
for x in ('cfht_megacam_us_9301','subaru_suprimecam_B'):
    y=-2.5*np.log10(c[x].where(c[x]>0)/c.subaru_suprimecam_ip); ok=y.notna(); X=np.c_[np.ones(ok.sum()),m.universe[ok]-6.9,m.refit[ok].astype(float),(m.universe[ok]-6.9)*m.refit[ok]]
    beta=np.linalg.lstsq(X.astype(float),y[ok].values,rcond=None)[0]; i=rng.integers(0,len(X),(1000,len(X))); bs=np.array([np.linalg.lstsq(X[j].astype(float),y[ok].values[j],rcond=None)[0] for j in i]).std(0); print(x,'- ip: offset inside %.3f+-%.3f mag, trend difference %.3f+-%.3f mag/Gyr'%(beta[2],bs[2],beta[3],bs[3]))
