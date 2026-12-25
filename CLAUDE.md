@AGENTS.md

## Learned

Dated facts about the data, the archives, the stored runs and the tools are in `notes/learned.md`, one line each.
Search it (`grep -i <survey, catalogue, script or folder name>`) before you use a survey, a stored run, a download
script or a GPU launch you have not used in this session. Add new lines there, not here.

These hold for most jobs:

- `scripts/experiment.py` reads the allowed SETTINGS keys from the notebook at the committed revision, so commit a new notebook setting before `run` or `--dry-run`.
- The 546 LEGA-C fits mix two photometry catalogues, COSMOS2020 (261) and COSMOS2025 (285). State the catalogue with every LEGA-C result.
- `passed: True` of a fit tests only log evidence and ESS. Test `photometry_chi2` in `ceridwen_derived_outputs.h5` for NaN as well.
- On macOS `pkill -f NAME -u UID` reads `-u` as another pattern and ends every process with `-u` in its command (such as `python -u`); put options before the pattern.
- `paper/main.pdf` and `results/` are ignored by Git; commit what must be kept with `git add -f`.
