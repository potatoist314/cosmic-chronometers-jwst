@AGENTS.md

## Learned

Dated facts about the data, the archives, the stored runs and the tools are in `notes/learned.md`, one line each.
Search it (`grep -i <survey, catalogue, script or folder name>`) before you use a survey, a stored run, a download
script or a GPU launch you have not used in this session. Add new lines there, not here.

These hold for most jobs:

- `scripts/experiment.py` reads the allowed SETTINGS keys from the notebook at the committed revision, so commit a new notebook setting before `run` or `--dry-run`.
- LEGA-C uses COSMOS2020 photometry for every galaxy (Liu Hao, 2026-12-25): set `photometry` to `cosmos2020_classic`, because the default is COSMOS2025. LEGA-C clocks before that date (1.05 of 515, 0.97 of 347) mix the two catalogues. Current ages: `results/legac-cosmos2020-prep-2026-12-24/ages.csv` (468 in the clock).
- `passed: True` of a fit tests only log evidence and ESS. Test `photometry_chi2` in `ceridwen_derived_outputs.h5` for NaN as well.
- On macOS `pkill -f NAME -u UID` reads `-u` as another pattern and ends every process with `-u` in its command (such as `python -u`); put options before the pattern.
- `paper/main.pdf` and `results/` are ignored by Git; commit what must be kept with `git add -f`.
