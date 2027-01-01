# Trends in the stored Ceridwen fits, 1 January 2027

Stored fits only: DESI 543, SDSS 501, LEGA-C 468 (order 6), GAMA 190, JWST 57. All pass the sampler checks and were looked at by eye
earlier. Each survey is fitted on its own. Slopes hold redshift and S/N fixed; errors resample galaxies and are statistical.
sigma = catalogue velocity dispersion. [Z/H] = [Fe/H] + 0.94 [alpha/Fe]. Age = mass weighted, cosmology-independent bins.

## Hold up

1. DESI, 0.05 < z < 0.76: [Z/H], [alpha/Fe], [C/Fe] and [N/Fe] all rise with sigma. Per dex of sigma +0.61 +- 0.05, +0.40 +- 0.04,
   +0.49 +- 0.03, +0.74 +- 0.09. Same sign in four redshift slices, in both S/N halves, at fixed fibre size, at fixed age, without young
   galaxies, with the history prior at 0.2 or 0.5 dex. Mg b, CN2 and Mg b / Fe5270 measured straight on the spectra rise too.
   In 60 galaxies refitted over 3604-7079 A the slopes are smaller by 0.18, 0.11, 0.10 and 0.23: take that as the systematic error.
   At fixed stellar mass the sigma slopes stay (+0.46, +0.44, +0.47, +0.57). At fixed sigma, mass adds nothing to alpha, C or N and +0.08 +- 0.03
   per dex to [Z/H]; the mass may be noisier than sigma, which favours sigma. A second catalogue of sigma (FastSpecFit) gives the same.
   SDSS (sigma > 250 only) agrees for [Z/H] and [C/Fe]; its [alpha/Fe] slope is 0.04 +- 0.06, although Mg b / Fe5270 measured on
   the SDSS spectra rises (+0.27 +- 0.09 per dex, DESI +0.31 +- 0.03). Pernet et al. (2024, arXiv 2406.04394) get a false [alpha/Fe] trend in SDSS
   when one alpha covers all elements over a long range; the narrow sigma range may also do it. Only a refit around Mg b could settle it.
   Published for SDSS: [Z/H] slope 0.65 +- 0.02, [alpha/Fe] 0.33 +- 0.01 (Thomas et al. 2010, arXiv 0912.0259, eq. 1).
2. JWST, 1.5 < z < 4.6, 57 galaxies: [Fe/H] rises with stellar mass, +0.50 +- 0.08 dex per dex. 0.41 to 0.55 over four other sets of fits and
   controls; the 18 galaxies above z = 2.5 alone give 0.82 +- 0.24. [alpha/Fe] shows no trend with mass (-0.05 +- 0.07).
3. Data against model: the leftover pattern is the same in all surveys (correlation 0.84 DESI-SDSS, 0.76 DESI-LEGA-C) and in the near and far
   half of each. The GAMA sample has SDSS spectra, so those two are not independent. The observed C2 4668 band is about 2 A stronger than the model and Mg b 0.4 to 0.65 A stronger, with C and alpha free.

## Direction only

4. Age rises with sigma in DESI, SDSS and LEGA-C (+4.0 +- 0.6, +11.4 +- 1.5, +7.1 +- 0.9 Gyr per dex; GAMA +3.0 +- 2.8). The size depends on the
   wavelength range: LEGA-C falls to +2.4 +- 1.2 over the wide range.

## Do not hold up

5. LEGA-C main fits (4075-4666 A): [alpha/Fe] falls with sigma (-0.24 +- 0.07). Simulated galaxies with one true value give -0.17 +- 0.16.
   In the 112 galaxies whose wide fit reaches Mg b it is +0.20 +- 0.14. The narrow range cannot give abundances.
6. Duration of star formation against anything: longer with sigma in DESI, shorter in LEGA-C, flat in SDSS and GAMA; it follows the prior.
7. Abundance change with redshift at fixed sigma (DESI [Z/H] -0.33 +- 0.05 per unit z): the fibre covers more of the galaxy at high z. Not separable.
8. [Fe/H] against [alpha/Fe], and carbon against alpha, at fixed sigma: the errors of one fit point the same way.

## Model notes

- C and N: free in every fit, through the theoretical response files of the alf code (`AlfCNResponse`), not the alpha-MC grid.
- Alpha free against solar-scaled, over a whole population: not possible with the stored fits. Only ten LEGA-C galaxies have a fit at [alpha/Fe] = 0
  (`results/afe-ladder-floor-2026-11-10`); 135 have one fixed at 0.25 (`results/chronometer-135-2026-11-10`).
- Metallicity across the UVJ diagram in LEGA-C: not possible either, because of item 5.
