# Reporting Ceridwen fits and clocks

Every fit result uses the fields below, in the viewer, paper, wiki and handoffs.
Use one block per arm. For a comparison give the common settings once, then
the changes, matched IDs or count, and paired differences. In chat link the
full block and give the result and the settings that changed.

- **Data and cuts** — survey, release, spectrum and catalogue, actual N and z range,
  parent sample, quality, S/N, resolution, mass and velocity-dispersion cuts,
  duplicate policy and the exact quiescence criteria with a source.
- **Wavelength control and masks** — read the retained pixels from the saved
  spectrum mask at each fitted redshift. Give actual rest-frame Å, whether
  endpoints or pixel sets match, and masks in the fitted range. Give the
  observed frame for telluric and sky masks. Omit requested bounds, unused
  masks and boilerplate warnings. Put each galaxy's values in the viewer.
- **Photometry and apertures** — bands used, catalogue, aperture, spectral
  rescaling, attenuation correction, error floors and calibration.
- **Age, SFH and priors** — age definition and statistic, SFH family, bin
  edges, bounds, priors, stellar grid, IMF, enrichment, abundances, dust,
  redshift, velocity dispersion, gas, free, fixed and marginalised terms.
- **Cosmology** — oldest bin and distance prescription, Planck18 age at
  the sample redshifts, any imposed age limit and its redshift dependence.
- **Sampler and provenance** — algorithm, live points, deletions, inner
  steps, evidence tolerance, actual iterations and stopping values, ESS,
  seeds, revisions and a link to the manifest and saved posteriors.
- **Clock and other posteriors** — T against z with uncertainties, slope
  estimator, Planck18 comparison and resampling unit. Show [Fe/H], [α/Fe],
  [C/Fe], [N/Fe], total metallicity with conversion, dispersion and dust.
  Compare like quantities with cited measurements and give the overlap.
- **Unusual behaviour** — give the ID, measurement and threshold, e.g.
  signed band residuals, subsolar total metallicity, prior boundaries,
  ages above the reference age, bad fits or sampling diagnostics. Show
  flags separately and keep the galaxies in the reported sample.

Run `ceridwen/.venv/bin/python scripts/clock_report.py RUN [RUN ...]`
for the offline `clock.html` viewer and age–redshift SVG. Use `--paper`
for the four survey samples. Add run paths after `--paper` to compare them
with those samples. Use `--paper --sdss-gradient` to recompute the separate
SDSS clock from matched spectral changes with a disjoint GAMA reference.
This step evaluates new stellar spectra for 501 galaxies on the CPU. Keep
its gradients separate from the regression of individual posterior ages.
Use `--paper results/gama-hunt-clock --arm sdssphot --joint-gradient`
for the joint clock from 439 SDSS and 165 GAMA spectra. The 62 SDSS
calibrators stay outside these groups. Report fixed and resampled recent
mass fractions separately, along with the wavelength coverage tests.
For the independent SDSS sample use `--paper --sdss-control` after
`python3 scripts/download_sdss_dr17.py --control`. The projected spectra
are saved in `sdss-control.h5` in the viewer directory. Keep the single
gradient of the 5,259 spectra separate from the catalogue ages of their
FIREFLY matches and the 501 previously fitted galaxies.
Add `--sdss-visits` after `python3 scripts/download_sdss_dr17.py --control-repeats`
for the same-galaxy test. Add `--sdss-random` after
`python3 scripts/download_sdss_dr17.py --random-control` to compare the
same redshift counts with random selection. Link groups by overlapping
imaging IDs when reporting the uncertainty of that difference.
Use `--paper --aaomega` after
`python3 scripts/download_gama_dr4.py --control` for the native GAMA spectra.
The GAMA Hunt selection uses SDSS spectra. Keep the instruments separate.
Use `--paper --legac-gradient` to compare the original 347 LEGA-C galaxies
with the extended selection. Report the dispersion matches, the S/N
matches and the apparent-flux controls together. These fits measure changes
in the spectra and provide no individual posterior ages.
For matched wavelength groups also report the slope
with one intercept per group and resample whole groups. Take each setting
from the fit, its pinned manifest or the sample definition. Leave unrecorded
fields out.
