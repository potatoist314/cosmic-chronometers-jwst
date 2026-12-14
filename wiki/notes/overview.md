---
title: Ceridwen project overview
date: 2026-09-01
section: Guides
theme: Model and code reference
tags: [ceridwen, overview]
job: 
old: _old/overview.html
---

Ceridwen is the project’s primary stellar-population inference path. The joint notebook fits spectra and photometry from LEGA-C, SDSS, GAMA and JWST. The longer-term goal is age-based cosmology with massive quiescent galaxies.

<details>
<summary>Project flow</summary>

- **LEGA-C spectra**Flux and uncertainty
- **COSMOS photometry**Matched broadband flux
- **SSP grid**Population spectra

1. **Observations**Spectrum and Photometry
2. **SedModel**Forward prediction
3. **BlackJAX NSS**Posterior search
4. **Saved output**Checkpoints and HDF5

</details>

<figure>
<figcaption>Measured data and an SSP grid become a saved Ceridwen result.</figcaption>
</figure>

<details>
<summary>Details</summary>

The GAMA pilot uses AAOmega spectra. For the Hunt selection, `ceridwen/.venv/bin/python scripts/gama_spectra.py --hunt` reads `data/raw/gama_hunt2026/targets.csv` and the matched SDSS spectra. `scripts/sdss_spectra.py` supplies `read_coadd`. The redshift, velocity dispersion and instrumental resolution come from the same spectrum.

`gama_spectra.process` scales the spectrum and its errors to the GAMA total \(r\)-band flux. The notebook reads `data/processed/gama_dr4/hunt-<CATAID>.fits` with `data_source=gama_dr4`. The file contains the spectrum and 13 photometric bands. `hunt_summary.csv` records the SDSS identifiers and aperture factors.

The matched photometry test uses `python3 scripts/download_sdss_dr17.py --hunt` and `ceridwen/.venv/bin/python scripts/sdss_spectra.py --hunt`. It requires clean SDSS photometry and detections above five times the error in both WISE bands. For 170 matches, `data/processed/sdss_dr17_model/hunt-<CATAID>.fits` has the same spectral data as its GAMA counterpart, including the GAMA aperture scale. The photometry table contains SDSS model \(ugriz\) and forced WISE W1 and W2 fluxes.

`python3 scripts/download_gama_dr4.py --hunt` reads the 190 catalogue identifiers in `hunt_summary.csv`. It joins the [preferred GAMA III matches](https://www.gama-survey.org/dr4/schema/table.php?id=683) to [ProFound](https://www.gama-survey.org/dr4/schema/table.php?id=682) by `uberID`. Multiple tiles can share a `CATAID`. The same query includes [GalexMain](https://www.gama-survey.org/dr4/schema/table.php?id=189) and [LAMBDAR](https://www.gama-survey.org/dr4/schema/table.php?id=519). The result is `data/raw/gama_hunt2026/matched_photometry.csv`.

`gama_spectra.hunt_control(row, photometry="preferred")` takes the photometry of that match. With `photometry="galex"` only the NUV band changes. The [GALEX release](https://www.gama-survey.org/dr4/schema/dmu.php?id=38) gives flux and error in µJy before foreground extinction correction. Multiply both by \(10^{0.4 A_{\rm NUV}}\) and divide by \(3631\times10^6\) for maggies. Both controls retain the original spectrum, aperture scale and uncertainties. Both use `mock_data` for observed arrays.

The current workflow has these boundaries:

- Ceridwen infers stellar-population parameters from spectra and photometry.
- BlackJAX nested sampling explores the configured posterior.
- Earlier inference branches remain only as historical code and records.
- A downstream notebook now audits Borghi-style differential ages, exact-object age-source changes, selection sensitivity, and population drift. Its Ceridwen age ceiling inherits an assumed cosmology, so it is not an independent chronometer measurement.

</details>

<details>
<summary>Ceridwen flow</summary>

1. **SSPData**Stellar grid
2. **CSPBasis**Composite spectrum
3. **Observations**Data projection
4. **SedModel**Parameters
5. **Likelihood**Fit score
6. **SamplingResult**Posterior output

</details>

<figure>
<figcaption>Ceridwen builds a prediction, scores it, and stores the sampled posterior.</figcaption>
</figure>

<details>
<summary>Details</summary>

- The SSP grid supplies spectra for a range of ages and compositions.
- The CSP combines the spectra with an SFH and a metallicity history.
- Each observation projects one model spectrum into measured data space.
- `SedModel` manages parameters, transforms, priors, and predictions.
- The likelihood compares each prediction with the data.
- An adapter runs the sampler.

</details>

<details>
<summary>Ceridwen exports</summary>

`ceridwen/ceridwen/__init__.py:40-42`

</details>

```
from .ssps import SSPData
from .csp import CSPBasis
from .model import SedModel`
```

<details>
<summary>Details</summary>

The package exports `SSPData`, `CSPBasis`, and `SedModel` in forward-model order.

</details>

<details>
<summary>Reading order</summary>

First, read [Reading order](../reading-order/). Then read [Project map](../project-map/). For the current Ceridwen work, continue with [Ceridwen architecture](../ceridwen-architecture/). Consult [Python patterns](../python-patterns/) when you find an unfamiliar Python pattern.

</details>
