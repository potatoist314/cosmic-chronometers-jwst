# S/N of single spectra of passive galaxies against redshift (2026-12-22)

S/N per rest-frame Å: median over good pixels of (flux/error)/sqrt(rest pixel width), as in `results/desi-noise-check-2026-12-21/`.

![S/N against redshift](snr-redshift.png)

| Sample | N | z | Rest window, Å | 16 % | median | 84 % | scatter / stated error |
|---|---|---|---|---|---|---|---|
| SDSS DR17 | 501 | 0.05–0.30 | 4074.5–4666.1 | 13.6 | 19.1 | 25.9 | 0.96 |
| GAMA (Hunt selection) | 190 | 0.04–0.40 | 4074.5–4666.1 | 10.4 | 14.9 | 22.8 | 0.98 |
| LEGA-C DR3 | 348 | 0.60–1.00 | 4074.5–4666.1 | 21.8 | 38.3 | 61.0 | 1.28 |
| VANDELS DR4, z ≤ 1.10 | 82 | 1.00–1.10 | 4074.5–4666.1 | 5.3 | 7.9 | 11.2 | 2.35 before correction |
| VANDELS DR4, z > 1.10 | 135 | 1.11–1.47 | 3375.5–3967.1 | 4.0 | 5.8 | 8.6 | 2.54 before correction |
| JWST (Ito et al. 2026) | 57 | 1.51–4.62 | 4074.5–4666.1 | 7.1 | 10.2 | 13.1 | 0.88 |

DESI DR1 is unchanged: medians 3.0–6.5 per 0.1 redshift bin.

## Spectra

- GAMA: the fitted spectra, all from SDSS DR17 (150 SDSS, 39 BOSS, 1 eBOSS), none from AAOmega.
- JWST: the 57 fitted medium-grating spectra. All cover the whole window. NIRSpec medium gratings reach 0.70–5.27 µm ([JWST documentation](https://jwst-docs.stsci.edu/jwst-near-infrared-spectrograph/nirspec-instrumentation/nirspec-dispersers-and-filters)).
- VANDELS: 217 public ESO DR4 spectra. Cuts: passive target, 1.0 ≤ z ≤ 1.5, redshift flag 3 or 4, UVJ box. [Tomasetti et al. 2023](https://arxiv.org/abs/2305.16387) (Sect. 2.2) count 219 after the same steps and publish no list. Their later [O II], H/K and visual cuts (to 49 galaxies) are not applied; the median S/N in their Table 1 changes only from 5.46 to 5.69 over them.

## VANDELS window

- VIMOS covers 4800–9800 Å in air ([Garilli et al. 2021](https://arxiv.org/abs/2101.07645), Sect. 3), so 4074.5–4666.1 Å fits only at z ≤ 1.10. That loses 135 of the 217 galaxies.
- The 135 are open circles, measured in the nearest window of equal width covered at every redshift of the sample.
- The 82 galaxies at z ≤ 1.10 have median S/N 7.9 in the fitted window and 6.4 in the bluer one. The open circles are therefore not directly comparable with the other points.
- All 217 galaxies are plotted. Seven of the 82 have less than 80 % of the fitted window (down to 36 %).

## VANDELS errors

- The released errors are too small by about 2 and must be multiplied by one factor per object ([Talia et al. 2023](https://arxiv.org/abs/2309.14436), Sect. 5). Their factor table could not be downloaded.
- The factor here is each galaxy's pixel-to-pixel scatter over stated error, measured over its whole spectrum: median 2.31, range 1.17–4.69 (`scatter_all`). It is an estimate, not the published factor.
- Without it the medians are 18.1 (z ≤ 1.10, fitted window) and 13.6 (all 217, bluer window).
- Check at rest 3100–3500 Å, median S/N per pixel: 5.8 with the factor, 13.8 without. Tomasetti et al. publish 5.5 for their UVJ sample. `snr_redshift.py` prints both values.
- UDS_199793 has constant filler flux redward of about 9080 Å. Straight-line runs of 5 or more pixels are left out in every VANDELS spectrum; this galaxy keeps 45 % of the fitted window.
- One factor does not fit the fitted window of four galaxies: UDS_193667, UDS_190963, UDS_020821 and CDFS_003752. The scatter there is 0.39–0.59 of the rescaled errors, so their plotted S/N (0.9, 10.1, 6.2, 3.2) is too low.
- The other samples keep their stated errors.

Files: `snr-table.csv`; `gama-snr.csv`, `vandels-snr.csv` (stated errors and the scatter) and `jwst-snr.csv` per galaxy.

Rebuild: `scripts/download_vandels_dr4.py --chronometers`, then `scripts/snr_redshift.py`.
