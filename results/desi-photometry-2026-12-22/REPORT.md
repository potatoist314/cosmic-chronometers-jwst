# Photometry of the deep single DESI spectra

807 passive DESI DR1 galaxies have one spectrum with S/N per rest-frame Å of at least 19.1 (the median of the 501 fitted SDSS galaxies) in 4074.5-4666.1 Å. 460 of them are above z = 0.15.

**No source gives the same quality at every redshift.** SDSS has the same bands from one telescope, but its u band fades out above z = 0.25. Legacy Surveys DR9 covers 95 % of the galaxies with good errors, but it has no u or i band and it joins two camera systems.

| z | galaxies | SDSS ugriz + WISE (u above 5σ) | Legacy DR9 grz + WISE (DECam only) | LEGA-C kind | log M* | σ (km/s) | S/N per Å | from SV tiles | exposures | rest-frame range (Å) |
|---|---|---|---|---|---|---|---|---|---|---|
| 0.05-0.15 | 347 | 246 (245) | 319 (266) | 0 | 11.17 | 224 | 35 | 25 % | 3 | 3350-9141 |
| 0.15-0.25 | 142 | 84 (79) | 136 (58) | 0 | 11.30 | 220 | 23 | 68 % | 12 | 3060-8349 |
| 0.25-0.35 | 97 | 72 (5) | 94 (46) | 1 | 11.43 | 244 | 22 | 100 % | 14 | 2755-7517 |
| 0.35-0.45 | 93 | 66 (0) | 91 (48) | 1 | 11.38 | 234 | 21 | 95 % | 11 | 2574-7025 |
| 0.45-0.55 | 85 | 59 (0) | 82 (46) | 1 | 11.43 | 240 | 21 | 94 % | 15 | 2414-6589 |
| 0.55-0.65 | 28 | 20 (1) | 27 (13) | 0 | 11.41 | 232 | 21 | 82 % | 13 | 2268-6190 |
| 0.65-0.75 | 12 | 11 (0) | 12 (7) | 2 | 11.43 | 232 | 22 | 83 % | 15 | 2141-5843 |
| 0.75-0.85 | 3 | 1 (0) | 3 (2) | 1 | 11.21 | 198 | 20 | 100 % | 19 | 2011-5488 |
| all | 807 | 559 (330) | 764 (486) | 6 | | | | | | |

Mass, σ, S/N, exposures and range are medians. σ and mass are from the DESI value-added catalogue [1]. The rest are from the survey-validation (SV) tiles or the main and special programmes [2].

## Compared with the SDSS 501 fits
- The SDSS column uses the photometry cuts of the 501: clean = 1, W1 and W2 above 5σ, model fluxes.
- 649 galaxies have an SDSS match, 560 are clean, and 559 pass all the cuts. Above z = 0.15 it is 313 of 460. 119 of those 313 also have σ of 250-420 km/s, as the 501 do.
- Median u S/N at z 0.05-0.15, 0.15-0.25, 0.25-0.35: 36, 10, 2.3 here; 32, 10, 4.1 in the 501. Above z = 0.35 it is about 1.
- The other SDSS bands stay above S/N 6, except W2 in the last bin (4).

## Compared with the LEGA-C fits
- Six galaxies have good COSMOS2020 or COSMOS2025 photometry [3, 4], all above z = 0.34.
- A deep u band exists for 73 of the 460 above z = 0.15: 43 in CFHTLS [5] and 31 in KiDS DR5 [6], with one in both. Of the 43, 38 are in the Wide catalogue and 8 in the Deep one, with 3 in both. These are other surveys with other apertures.

## Can the source fake an age trend?
- **SDSS:** the bands and telescope are constant, but u is detected only below about z = 0.25.
- **Legacy DR9:** north of Dec 32.375° the images are from BASS and MzLS, elsewhere from DECam [7]. BASS and MzLS supply 22 % of the galaxies in the first bin and 42-58 % in the next six.
- 64 galaxies have fluxes from both systems. BASS and MzLS are fainter by 9 % in g, 6 % in r and 4 % in z, so g - r is 0.04 mag redder.
- **DECam only:** one system at every redshift, with 220 galaxies above z = 0.15. DR10 is DECam only and adds i for 146 of them [8].

## W3 and W4
- Legacy DR9 measures both bands for all 460 galaxies above z = 0.15, but few are detected.
- W3 is above +5σ for 27 of them and below -5σ for 5.
- W4 is above +5σ for 53 and below -5σ for 57, so the W4 errors are too small and these are not real detections.
- The SDSS forced WISE table (`wiseForcedTarget`) holds W1 and W2 only.

## Are they the same kind of galaxy?
- **Mass:** the median rises from 11.17 to 11.43 between the first and third bins, then stays level to z = 0.75.
- **σ:** the median is 220-244 km/s up to z = 0.75.
- **Programme:** 25 % of the first bin is from SV tiles, 68 % of the second, and 82-100 % of the rest.
- **S/N:** 35 in the first bin, 20-23 in the others. The first bin is not complete: there, only galaxies with a predicted S/N above 25 and a small extra set were measured.
- **Wavelength:** all 807 spectra share 3429-5346 Å in the rest frame.
- The last two bins have 12 and 3 galaxies.

## Sources
1. DESI DR1 stellar mass and emission line catalogue: https://data.desi.lbl.gov/doc/releases/dr1/vac/stellar-mass-emline/
2. DESI glossary (sv1, sv2, sv3, main, special): https://data.desi.lbl.gov/doc/glossary/
3. COSMOS2020, Weaver et al. 2022: VizieR J/ApJS/258/11
4. COSMOS2025, Shuntov et al. 2025: VizieR J/A+A/704/A339
5. CFHTLS T0007, Hudelot et al. 2012: VizieR II/317
6. KiDS DR5: VizieR II/383
7. Legacy Surveys DR9: https://www.legacysurvey.org/dr9/description/ and mask bits https://www.legacysurvey.org/dr9/bitmasks/
8. Legacy Surveys DR10: https://www.legacysurvey.org/dr10/description/
9. SDSS DR17 clean flag: https://www.sdss4.org/dr17/algorithms/photo_flags_recommend/

Files: `galaxies.csv` (811 spectra, 282 columns; four galaxies have two spectra, the second marked `repeat`), `bins.csv` (all counts per bin). `galaxies.csv` gives flux or magnitude, error and catalogue flags for: SDSS ugriz, W1, W2; Legacy DR9 grz and DR10 griz, each with W1-W4; CFHTLS Wide ugriz and Deep ugriyz; KiDS ugri, ZYJHKs; and the 31 COSMOS2020 and 28 COSMOS2025 bands that the LEGA-C fits can use. The other COSMOS bands are in the downloaded tables in `data/raw/desi_dr1/photometry/`. Made by `scripts/download_desi_photometry.py` and `scripts/desi_photometry.py`.
