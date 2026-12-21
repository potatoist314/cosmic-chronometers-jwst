# S/N of single DESI DR1 spectra against LEGA-C and SDSS (2026-12-21)

S/N per rest-frame Å: median over good pixels of (flux/error)/sqrt(rest pixel width), rest 4074.5–4666.1 Å.

| Sample | N | z | 16 % | median | 84 % | median, 3700–5300 Å |
|---|---|---|---|---|---|---|
| LEGA-C DR3 | 348 | 0.60–1.00 | 21.8 | 38.3 | 61.0 | 37.5 (58–94 % covered) |
| SDSS DR17 | 501 | 0.05–0.30 | 13.6 | 19.1 | 25.9 | 19.6 |

DESI DR1, all with log M > 10.5; in brackets σ ≥ 250 km/s:

| z | galaxies | median S/N | 16–84 % | ≥ 38.3 (LEGA-C median) | ≥ 19.2 (half of it) | ≥ 19.1 (SDSS median) |
|---|---|---|---|---|---|---|
| 0.05–0.15 | 150,866 (9,126) | 6.5 | 4.1–10.7 | 104 (38) | 2,641 (767) | 2,708 (783) |
| 0.15–0.25 | 409,568 (23,944) | 3.6 | 2.4–5.5 | 0 (0) | 143 (45) | 146 (46) |
| 0.25–0.35 | 478,613 (50,269) | 3.0 | 2.1–4.6 | 0 (0) | 97 (44) | 100 (44) |
| 0.35–0.45 | 294,493 (61,662) | 3.7 | 2.6–6.9 | 0 (0) | 90 (29) | 93 (31) |
| 0.45–0.55 | 170,566 (50,861) | 5.2 | 3.5–7.2 | 0 (0) | 85 (34) | 85 (34) |
| 0.55–0.65 | 177,343 (53,910) | 4.8 | 3.6–6.3 | 1 (0) | 28 (9) | 28 (9) |
| 0.65–0.75 | 197,995 (58,805) | 4.2 | 3.2–5.5 | 0 (0) | 11 (5) | 12 (5) |
| 0.75–0.85 | 259,222 (69,341) | 3.5 | 2.7–4.7 | 0 (0) | 3 (0) | 3 (0) |
| all | 2,138,666 (377,918) | | | 105 (38) | 3,098 (932) | 3,174 (952) |

Of the galaxies with S/N ≥ 19.2 above z = 0.15, 79 % come from the survey-validation programme sv1, with a median of 14 to 15 exposures. The sample median is 1.

## How the numbers were made

- Catalogue: DESI DR1 Stellar Mass and Emission Line Catalog (https://data.desi.lbl.gov/doc/releases/dr1/vac/stellar-mass-emline/), table `desi_dr1.stellar_mass_emline` at Astro Data Lab. All TARGETIDs are covered.
- `snr_med` is the median S/N per pixel over the whole spectrum. It equals the value from the 80 random downloaded spectra to 2 %.
- 160 spectra (per bin 10 random, 10 from the cleanest 1 %) give the conversion from `snr_med` to the window S/N as a cubic in z. Its scatter is 6–21 % per bin.
- All 2,100 other galaxies with a converted S/N above 15 (above 25 at z < 0.15) were downloaded, and count by their measured S/N. The rest count by their probability given that scatter, so the ≥ 19 counts at z < 0.15 are estimates.
- Error arrays: pixel-to-pixel scatter over stated error is 0.99 for the random DESI spectra, 0.96 for SDSS and 1.28 for LEGA-C (part of the LEGA-C excess is real line structure). DESI pixels are uncorrelated (Guy et al. 2023, arXiv:2209.14482, Sect. 4.5).
- Every spectrum above z = 0.15 with S/N above 19 was looked at. Ten were quasars or stars and are removed (`NOT_PASSIVE` in the script).
- Published comparison: DESI LRGs at 0.4 < z < 0.8 with log M > 11.3 have a median S/N of about 4 per Å at rest 4000–4200 Å, and were stacked in groups of 50 (arXiv:2601.09789, Sect. 2.4).

## Differences from the LEGA-C cuts

| | LEGA-C 348 | DESI here |
|---|---|---|
| Quiescence | NUVrJ colours | CIGALE sSFR < 1e-11 per year and Dn4000 > 1.3 |
| [O II] EW < 5 Å, no 3σ [O II] or [O III] | yes, missing [O II] kept | yes |
| Stellar mass | no floor | CIGALE log M > 10.5 |
| Quality | LEGA-C flags | ZWARN = 0, SPECTYPE GALAXY, primary spectrum |
| Photometry | fittable photometry required | not checked |

Counts after each cut are in `desi-cuts.csv`.

Rebuild: `scripts/download_desi_dr1.py catalogue`, then `spectra`, then `scripts/desi_noise_check.py`.
