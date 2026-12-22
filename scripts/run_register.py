#!/usr/bin/env python3
"""Rebuild the wiki run register, wiki/notes/run-register.md, from the run folders in results/.

    ceridwen/.venv/bin/python scripts/run_register.py

scripts/experiment.py runs this when a run ends. Every value on the page is read from the
run's own files: settings from each manifest.json, the masks from each arm's executed
notebook and each fit's stored pixel mask, redshift, dispersion, fitted mass, ages and
star-formation histories from each fit's ceridwen_derived_outputs.h5, and Liu Hao's words
from the board card that started the run.
"""
from __future__ import annotations

import argparse
import ast
import fcntl
import json
import math
import re
import subprocess
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import h5py
import numpy as np
from astropy.cosmology import Planck18

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from per_galaxy_diagnostics import formation_lookback_times  # noqa: E402
from ceridwen.observation.absorption_features import feature_windows  # noqa: E402

RESULTS = ROOT / 'results'
NOTE = ROOT / 'wiki/notes/run-register.md'
BOARD = Path.home() / '.claude/scripts/hermes-bridge/board'
STARTED_BY_FILE = 'started-by.json'  # written by experiment.py from JOB_CARD

# ---- Runs left off the page. Liu Hao, 2026-11-29: "leave out old runs for now". -----------
# Every exclusion is here; edit this block to change what the page shows.
NARROW_WINDOW = [4074.5, 4666.1]
WIDER_RERUN = {'sdss_dr17', 'jwst_ito2026'}  # surveys whose narrow-window pilots were refitted at 3604-7079 A
OLD_FOLDERS = {
    'sdss-fine-old-bins-2026-11-27': '10 galaxies picked at the bin edge',
    'hillclimb-one-program-2026-11-23': 'sampler check',
    'inner-steps-10-2026-11-23': 'sampler check',
    'speedups-hillclimb-2026-11-17': 'sampler check',
    'chronometer-135-2026-11-10': 'LEGA-C DR2, before the DR3 sample',
    'cn-response-2026-11-10': 'DR2 and MaNGA C/N tests, before the DR3 sample',
}


def old_reason(folder: str, settings: dict) -> str | None:
    """Why a run arm is left off the page, or None when it is current."""
    if folder in OLD_FOLDERS:
        return OLD_FOLDERS[folder]
    if settings.get('mock_data'):
        return 'mock'
    if not settings.get('abundance_response'):
        return 'C/N fixed'  # Liu Hao, 2026-11-26: "C/N fixed is obsolete"
    if settings.get('rest_range') == NARROW_WINDOW and settings.get('data_source') in WIDER_RERUN:
        return 'narrow window, refitted over a wider range'
    return None


# A C/N-fixed run shown, flagged, only while its survey has no C/N-free run in that bin set.
CN_FIXED_STANDIN = {('LEGA-C', 'cosmology independent'): ('legac-break-fixed-grid-2026-11-24', 'b_age15')}

# ---- Survey names, redshift bins for the oldest-galaxy cuts, dispersion ------------------
SURVEYS = {'legac_dr3': 'LEGA-C', 'sdss_dr17': 'SDSS', 'sdss_dr17_model': 'SDSS', 'jwst_ito2026': 'JWST',
           'gama_dr4': 'GAMA', 'vandels_dr4': 'VANDELS', 'desi_dr1': 'DESI'}
DATA_NAMES = {'legac_dr3': 'LEGA-C DR3', 'sdss_dr17': 'SDSS DR17, cModel photometry',
              'sdss_dr17_model': 'SDSS DR17, model photometry', 'jwst_ito2026': 'JWST, Ito et al. 2026',
              'desi_dr1': 'DESI DR1'}
SURVEY_ORDER = ['LEGA-C', 'SDSS', 'JWST']
ZBINS = {'LEGA-C': ('step', 0.55, 0.1), 'SDSS': ('step', 0.05, 0.05),
         'JWST': ('edges', [1.5, 2.0, 2.5, 3.0, 3.5, 5.0])}
NO_DISPERSION = {'JWST'}  # the JWST catalogue has no stellar velocity dispersion
MASKED_NAMES = {'NaD': 'Na D'}
# The notebook's line masks, SETTINGS["emission_lines"] (rest vacuum Å, ± 1500 km/s).
LINE_MASK_NAMES = {3934.77: 'Ca II K', 3966.6: 'Ca II H', 3973.3: 'Ca II H', 4227.92: 'Ca I 4227'}
LINE_MASK_KMS = 1500.0

# ---- Who started each run -----------------------------------------------------------------
# New runs record the card in <run>/started-by.json (experiment.py, from JOB_CARD). These runs
# predate that; each card is the one whose worker made the run folder.
STARTED_BY = {
    'legac-dr3-2026-11-11': 't_5440a254',
    'dr3-more-galaxies-2026-11-16': 't_bc7fff3c',
    'sfh-bins-2026-11-20': 't_ad00f04a',
    'legac-prior-cosmology-2026-11-24': 't_93f88c29',
    'sdss-wide-range-2026-11-24': 't_0c96cd9b',
    # His words in the sdss-wide-range worker pane, recorded in t_0c96cd9b-detail.md.
    'sdss-wide-fixed-age-2026-11-24': {'card': 't_0c96cd9b', 'words': 'ugh. step 1 seems good.'},
    'sdss-mask-nad-2026-11-24': 't_dcbba686',
    'legac-break-fixed-grid-2026-11-24': 't_5775081a',
    'sdss-carbon-mask-15gyr-2026-11-25': 't_289e80d1',
    'sdss-500-2026-11-26': 't_a09b1dbd',
    'jwst-t90-bins-2026-11-26': 't_03e1fc2c',
}

CUTS = [('All', None), ('log M ≥ 10.8', ('mass', 10.8)), ('log M ≥ 11.0', ('mass', 11.0)),
        ('log M ≥ 11.3', ('mass', 11.3)), ('σ ≥ 250 km/s', ('sigma', 250.0)), ('σ ≥ 300 km/s', ('sigma', 300.0)),
        ('Oldest quarter per redshift bin', ('oldest', 0.25)), ('Oldest tenth per redshift bin', ('oldest', 0.10))]
MEASURES = {'age': 'mass weighted', 't90': 't90'}
TOO_FEW = 6
BOOTSTRAPS = 400
PLANCK_H0 = Planck18.H0.value


def bin_set(settings: dict) -> str:
    """His names: "Planck" (bins end at the Planck 2018 age at z), "cosmology independent" (15 Gyr)."""
    age, h0 = settings.get('sfh_grid_age'), settings.get('sfh_grid_h0')
    if age is not None:
        name = 'cosmology independent' if float(age) == 15.0 else f'ends at {float(age):g} Gyr'
    elif h0 is None:
        name = 'Planck'
    elif float(h0) == round(float(h0)):
        name = f'H0 {float(h0):g}'
    else:
        name = f'Planck × {PLANCK_H0 / float(h0):.2g}'
    if settings.get('sfh_old_bins'):
        name += f', old bins {settings["sfh_old_bins"]}'
    return name


def window(settings: dict) -> str:
    rest = settings.get('rest_range')
    return f'{rest[0]:.1f}–{rest[1]:.1f}' if rest else 'all'


# ---- Reading the runs ---------------------------------------------------------------------

def applied_masks(arm_dir: Path) -> list[tuple[str, float, float]]:
    """(name, low, high) in rest vacuum Å of every mask the arm's executed notebook set up.

    The line masks (SETTINGS["emission_lines"]) and the Lick bandpasses
    (SETTINGS["masked_absorption_features"]), after the run's SETTINGS.update override.
    """
    for notebook in sorted(arm_dir.glob('*/*_executed.ipynb')):
        try:
            cells = json.loads(notebook.read_text())['cells']
        except (OSError, ValueError, KeyError):
            continue
        source = next((''.join(c['source']) for c in cells if 'SETTINGS = {' in ''.join(c['source'])), '')
        lines = re.search(r'"emission_lines":\s*(\[[^\]]*\])', source)
        features = re.search(r'"masked_absorption_features":\s*(\[[^\]]*\])', source)
        if not lines:
            continue
        applied = {'emission_lines': ast.literal_eval(lines.group(1)),
                   'masked_absorption_features': ast.literal_eval(features.group(1)) if features else []}
        override = re.search(r'^\s*SETTINGS\.update\((\{.*\})\)\s*(#.*)?$', source, re.M)
        if override:
            applied |= {k: v for k, v in ast.literal_eval(override.group(1)).items() if k in applied}
        out = [(LINE_MASK_NAMES.get(line, f'{line:g} Å'), line * (1 - LINE_MASK_KMS / 2.998e5),
                line * (1 + LINE_MASK_KMS / 2.998e5)) for line in applied['emission_lines']]
        features = applied['masked_absorption_features']
        out += [(MASKED_NAMES.get(name, name), float(low), float(high))
                for name, (low, high) in zip(features, feature_windows(features, zred=0.0))]
        return out
    return []


def removed(f: h5py.File, z: float, candidates: list[tuple[str, float, float]]) -> set[str]:
    """The masks that took pixels out of this fit: the middle half of the mask lies inside the
    fitted span and every pixel there is out of the stored mask."""
    if 'spectrum/wavelength' not in f or 'spectrum/mask' not in f:
        return set()
    rest = f['spectrum/wavelength'][:] / (1 + z)
    fitted = f['spectrum/mask'][:].astype(bool)
    if not fitted.any():
        return set()
    low, high = rest[fitted].min(), rest[fitted].max()
    out = set()
    for name, a, b in candidates:
        middle = (rest >= max(a + (b - a) / 4, low)) & (rest <= min(b - (b - a) / 4, high))
        if middle.any() and not fitted[middle].any():
            out.add(name)
    return out


def fit_values(path: Path, candidates: list[tuple[str, float, float]] = ()) -> dict | None:
    """Redshift, dispersion, fitted mass, mass-weighted age, t90 and masks of one finished fit."""
    try:
        with h5py.File(path, 'r') as f:
            names = [p.decode() if isinstance(p, bytes) else p for p in f['summary/parameter'][:]]
            q50 = dict(zip(names, f['summary/q50'][:]))
            t90 = formation_lookback_times(f['sfh/lookback_time_gyr'][:], f['sfh/mass_fraction_draws'][:],
                                           levels=(0.9,))[0.9]
            z = float(f.attrs['redshift'])
            return {'target': str(f.attrs['target_id']), 'z': z,
                    'sigma': float(f.attrs.get('sigma_star_kms', math.nan)),
                    'mass': float(q50['logmass']), 'age': float(q50['mass-weighted age [Gyr]']),
                    't90': float(np.median(t90)), 'masks': removed(f, z, candidates)}
    except (OSError, KeyError, ValueError):
        return None


def started_by(folder_path: Path, folder: str) -> dict:
    for path in (folder_path / STARTED_BY_FILE, *folder_path.glob(f'*/{STARTED_BY_FILE}'),
                 *folder_path.glob(f'*/*/{STARTED_BY_FILE}')):
        if path.exists():
            return json.loads(path.read_text())
    entry = STARTED_BY.get(folder)
    return {'card': entry} if isinstance(entry, str) else dict(entry or {})


def card_words(card: str) -> str:
    """His words at the top of a board card: the text before its first 'Liu Hao, <date>' line."""
    try:
        out = subprocess.run([str(BOARD), 'show', card, '--json'], capture_output=True, text=True, timeout=60)
        body = json.loads(out.stdout)['task'].get('body') or ''
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return ''
    body = body.split('\n---\n', 1)[-1]
    return ' '.join(re.split(r'\n\s*Liu Hao, \d{4}-\d\d-\d\d', body, maxsplit=1)[0].split())


def running(run: Path, data: dict) -> bool:
    """Whether a driver still holds the lock of an unfinished run part."""
    lock = run / '.lock'
    if len(data.get('completed_cells', [])) >= len(data['source']['experiment']) or not lock.exists():
        return False
    with lock.open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(handle, fcntl.LOCK_UN)
    return False


def samples() -> tuple[list[dict], list[dict]]:
    """Current samples, and the C/N-fixed stand-ins.

    A sample is one arm across the parts of a run and across run folders that share the
    arm name and every setting the page shows; a galaxy fitted twice counts once (first fit).
    """
    groups: dict[tuple, dict] = {}
    standins: dict[tuple, dict] = {}
    for manifest in sorted(RESULTS.glob('**/manifest.json')):
        if '.modal' in manifest.parts or 'fits' in manifest.parts:
            continue
        try:
            data = json.loads(manifest.read_text())
            cells = data['source']['experiment']
        except (OSError, ValueError, KeyError, TypeError):
            continue
        folder = manifest.relative_to(RESULTS).parts[0]
        live = running(manifest.parent, data)
        arms: dict[str, dict] = {}
        for cell in cells:
            arms.setdefault(cell['arm'], cell)
        for arm, cell in arms.items():
            settings = cell['settings']
            fits = sorted((manifest.parent / 'fits' / arm).glob('*/ceridwen_derived_outputs.h5'))
            if not fits:
                continue
            survey = SURVEYS.get(settings.get('data_source'), settings.get('data_source'))
            candidates = applied_masks(manifest.parent / 'fits' / arm)
            columns = (survey, DATA_NAMES.get(settings.get('data_source'), settings.get('data_source')),
                       window(settings), bin_set(settings), settings.get('sfh_nbins'),
                       'free' if settings.get('abundance_response') else 'fixed', tuple(candidates))
            reason = old_reason(folder, settings)
            standin = CN_FIXED_STANDIN.get((survey, bin_set(settings))) == (folder, arm)
            if reason and not standin:
                continue
            store = standins if reason else groups
            group = store.setdefault((arm, columns), {
                'arm': arm, 'survey': survey, 'data': columns[1], 'window': columns[2], 'bins': columns[3],
                'nbins': columns[4], 'cn': columns[5], 'candidates': candidates, 'settings': settings,
                'priors': cell.get('priors') or {}, 'folders': {}, 'parts': [], 'created': [], 'fits': {},
                'running': False})
            group['running'] |= live
            for kind in ('settings', 'priors'):
                every = group.setdefault(kind + '_all', defaultdict(set))
                for key, value in (cell.get(kind) or {}).items():
                    every[key].add(json.dumps(value, sort_keys=True))
            group['folders'].setdefault(folder, manifest.parent.relative_to(RESULTS).parts[0])
            group['parts'].append(str(manifest.parent.relative_to(ROOT)))
            group['created'].append(data.get('created') or manifest.stat().st_mtime)
            for path in fits:
                values = fit_values(path, candidates)
                if values and values['target'] not in group['fits']:
                    group['fits'][values['target']] = values
    for store in (groups, standins):
        for group in store.values():
            group['galaxies'] = list(group['fits'].values())
            # Every mask that took pixels out of at least one fit, by wavelength.
            start = {name: low for name, low, _ in reversed(group['candidates'])}
            used = set().union(*(g['masks'] for g in group['galaxies']))
            group['masks'] = ', '.join(sorted(used, key=start.get)) or 'none'
            group['date'] = datetime.fromtimestamp(min(group['created'])).strftime('%Y-%m-%d')
            words = []
            for folder in group['folders']:
                who = started_by(RESULTS / folder, folder)
                if who:
                    words.append({'folder': folder, 'card': who.get('card'),
                                  'words': who.get('words') or (card_words(who['card']) if who.get('card') else '')})
            group['started_by'] = words
    return list(groups.values()), list(standins.values())


# ---- Clock values ---------------------------------------------------------------------------

def z_bins(survey: str, z: np.ndarray) -> np.ndarray | None:
    """Index of each galaxy's redshift bin (-1 outside the bins); None when the survey has none."""
    spec = ZBINS.get(survey)
    if spec is None:
        return None
    if spec[0] == 'edges':
        edges = np.asarray(spec[1])
    else:
        start, width = spec[1], spec[2]
        edges = start + width * np.arange(int(np.ceil((z.max() - start) / width)) + 2)
    index = np.searchsorted(edges, z, side='right') - 1
    return np.where((index >= 0) & (index < len(edges) - 1), index, -1)


def oldest(y: np.ndarray, bins: np.ndarray, fraction: float) -> np.ndarray:
    """Within each redshift bin, the galaxies in the oldest `fraction` by y."""
    keep = np.zeros(len(y), bool)
    for b in np.unique(bins[bins >= 0]):
        members = np.flatnonzero(bins == b)
        n = max(1, int(round(fraction * len(members))))
        keep[members[np.argsort(y[members])[::-1][:n]]] = True
    return keep


def slope(t_u: np.ndarray, y: np.ndarray) -> float:
    return float(np.polyfit(t_u, y, 1)[0]) if len(y) > 1 and np.ptp(t_u) > 0 else math.nan


def clock(sample: dict, measure: str, cut) -> tuple[float, float, int] | str:
    """OLS slope of age (or t90) against the Planck18 age of the Universe, bootstrap error."""
    g = sample['galaxies']
    z = np.array([x['z'] for x in g])
    y = np.array([x[measure] for x in g])
    t_u = Planck18.age(z).value
    mass = np.array([x['mass'] for x in g])
    sigma = np.array([x['sigma'] for x in g])

    if cut is None:
        def select(i):
            return np.ones(len(i), bool)
    elif cut[0] == 'mass':
        def select(i):
            return mass[i] >= cut[1]
    elif cut[0] == 'sigma':
        if sample['survey'] in NO_DISPERSION or not np.isfinite(sigma).any():
            return 'no dispersion'

        def select(i):
            return sigma[i] >= cut[1]
    else:
        bins = z_bins(sample['survey'], z)
        if bins is None:
            return 'no redshift bins'

        def select(i):
            return oldest(y[i], bins[i], cut[1])

    every = np.arange(len(g))
    kept = every[select(every)]
    if len(kept) < TOO_FEW:
        return f'too few ({len(kept)})'
    rng = np.random.default_rng(20261129)
    draws = []
    for _ in range(BOOTSTRAPS):
        i = rng.integers(0, len(g), len(g))
        k = i[select(i)]
        draws.append(slope(t_u[k], y[k]))
    return slope(t_u[kept], y[kept]), float(np.nanstd(draws)), len(kept)


def summary_columns(current: list[dict], standins: list[dict]) -> list[tuple[str, str, dict | None]]:
    """(survey, bin set, sample) per column: Planck and cosmology independent for each survey.

    The largest finished current sample fills a column. A C/N-fixed stand-in keeps it until a
    finished current sample has at least as many galaxies. A running sample fills no column.
    """
    def largest(found):
        return max(found, key=lambda s: len(s['galaxies'])) if found else None

    columns = []
    for survey in SURVEY_ORDER:
        for bins in ('Planck', 'cosmology independent'):
            pick = largest([s for s in current if s['survey'] == survey and s['bins'] == bins and not s['running']])
            standin = largest([s for s in standins if s['survey'] == survey and s['bins'] == bins])
            if standin and (not pick or len(pick['galaxies']) < len(standin['galaxies'])):
                pick = standin
            if pick or bins == 'Planck' or any(s['survey'] == survey for s in current):
                columns.append((survey, bins, pick))
    return columns


SETTING_NAMES = {'abundance_response': 'C/N', 'data_source': 'data', 'masked_absorption_features': 'masked',
                 'rest_range': 'rest range', 'sfh_nbins': 'SFH bins', 'sigma_err_fraction': 'sigma_err_fraction'}
BIN_SET_KEYS = {'sfh_grid_age', 'sfh_grid_h0'}
MASK_KEYS = {'emission_lines', 'masked_absorption_features'}


def setting_text(key: str, value) -> str:
    if key == 'abundance_response':
        return 'C/N free' if value else 'C/N fixed'
    if key == 'data_source':
        return DATA_NAMES.get(value, value)
    if key == 'rest_range':
        return 'rest range ' + window({'rest_range': value}) + ' Å'
    return f'{SETTING_NAMES.get(key, key)} {json.dumps(value, ensure_ascii=False)}'


def differences(a: dict, b: dict) -> list[tuple[str, str]]:
    """Settings and priors, other than the bin set, that differ between two samples: (in a, in b).

    A setting left out counts as null. Masks are those that took pixels out of the fits.
    """
    out = [] if a['masks'] == b['masks'] else [(f'masked {a["masks"]}', f'masked {b["masks"]}')]
    for kind in ('settings', 'priors'):
        values_a, values_b = a[kind + '_all'], b[kind + '_all']
        for key in sorted(set(values_a) | set(values_b)):
            if key in BIN_SET_KEYS | MASK_KEYS or (values_a.get(key) or {'null'}) == (values_b.get(key) or {'null'}):
                continue
            if kind == 'settings' and key == 'sampler':
                sub = defaultdict(lambda: [set(), set()])
                for side, values in ((0, values_a.get(key, set())), (1, values_b.get(key, set()))):
                    for v in values:
                        for k, x in json.loads(v).items():
                            sub[k][side].add(json.dumps(x))
                for k, (x, y) in sorted(sub.items()):
                    if x != y:
                        out.append((f'sampler {k} {" and ".join(sorted(x))}', f'sampler {k} {" and ".join(sorted(y))}'))
                continue

            def text(values):
                shown = [setting_text(key, json.loads(v)) if kind == 'settings' else f'prior {key} {json.loads(v)}'
                         for v in sorted(values)]
                return ' and '.join(shown) or (f'no {SETTING_NAMES.get(key, key)}' if kind == 'settings' else f'prior {key} default')
            out.append((text(values_a.get(key, set())), text(values_b.get(key, set()))))
    return out


NB, WJ = '\u00a0', '\u2060'  # no-break space; word joiner, so a date or range never splits
CUT_LABELS = {'All': 'All', 'log M ≥ 10.8': r'\({\log M \geq 10.8}\)', 'log M ≥ 11.0': r'\({\log M \geq 11.0}\)',
              'log M ≥ 11.3': r'\({\log M \geq 11.3}\)', 'σ ≥ 250 km/s': r'\({\sigma \geq 250}\)' + NB + 'km/s',
              'σ ≥ 300 km/s': r'\({\sigma \geq 300}\)' + NB + 'km/s'}
MEASURE_LABELS = {'age': 'mass weighted', 't90': r'\(t_{90}\)'}
MARKS = ['*', '†', '‡', '§']


def cell(value) -> str:
    if isinstance(value, str):
        return value.replace(' (', NB + '(').replace('too few', 'too' + NB + 'few')
    return f'{value[0]:.2f}{NB}±{NB}{value[1]:.2f}{NB}({value[2]})'


def bare(value) -> str:
    """A value without its galaxy count, for the runs table."""
    return value if isinstance(value, str) else f'{value[0]:.2f}{NB}±{NB}{value[1]:.2f}'


def text(value: str) -> str:
    return str(value).replace('|', '\\|')


def joined(value: str) -> str:
    return value.replace('-', '-' + WJ).replace('–', '–' + WJ)


def run_names(sample: dict) -> str:
    return ', '.join(sorted(sample['folders']))


def bins_label(name: str) -> str:
    return name.replace('H0 ', r'\(H_0\) ')


def bins_text(sample: dict) -> str:
    return f'{bins_label(sample["bins"])}, {sample["nbins"]} bins'


def table(header: list[str], rows: list[list[str]]) -> list[str]:
    return ['| ' + ' | '.join(header) + ' |', '| ' + ' | '.join('---' for _ in header) + ' |',
            *('| ' + ' | '.join(row) + ' |' for row in rows)]


def cut_rows(samples_: list[dict | None], measure: str, clocks: dict, missing: list[str] | None = None) -> list[list[str]]:
    """One row per cut; an empty column says `missing` ('none run' or 'running') in its first row."""
    missing = missing or ['none run'] * len(samples_)
    rows = []
    for i, (name, _) in enumerate(CUTS):
        row = [CUT_LABELS.get(name, name)]
        for sample, gap in zip(samples_, missing):
            row.append(cell(clocks[id(sample)][measure][name]) if sample else (gap if i == 0 else ''))
        rows.append(row)
    return rows


def render(current: list[dict], standins: list[dict], now: datetime) -> str:
    columns = summary_columns(current, standins)
    headline = [sample for _, _, sample in columns if sample]
    shown = current + [s for s in standins if any(s is h for h in headline)]
    clocks = {id(s): {m: {name: clock(s, m, cut) for name, cut in CUTS} for m in MEASURES}
              for s in shown if not s['running']}

    # Footnote: settings, other than the bin set, that differ between a survey's two columns.
    marks, notes = {}, []
    for survey in SURVEY_ORDER:
        pair = [sample for sv, _, sample in columns if sv == survey]
        if len(pair) == 2 and all(pair):
            diff = differences(*pair)
            if diff:
                mark = MARKS[len(notes)]
                marks[survey] = mark
                notes.append([f'{mark}{NB}{survey}', '; '.join(text(a) for a, _ in diff),
                              '; '.join(text(b) for _, b in diff)])

    out = ['---', 'title: Run register', f'date: {now:%Y-%m-%d}', 'section: Analyses',
           'theme: Population results', 'tags: [chronometer, legac-dr3, sdss-dr17]', 'job: t_3a67dbee', '---', '',
           f'Rebuilt {now:%Y-%m-%d %H:%M} from `results/` by `scripts/run_register.py`. '
           'Cells: age gained per Gyr of cosmic time ± error (galaxies). 1 = clock.', '']
    for measure, heading in (('age', 'Mass-weighted age'), ('t90', r'\(t_{90}\)')):
        header = ['Cut'] + [f'{survey} ({MEASURE_LABELS[measure]}, {bins}){marks.get(survey, "") if sample else ""}'
                            for survey, bins, sample in columns]
        gaps = ['running' if any(s['running'] and s['survey'] == survey and s['bins'] == bins for s in current)
                else 'none run' for survey, bins, _ in columns]
        out += [f'# {heading}', '', *table(header, cut_rows([c[2] for c in columns], measure, clocks, gaps)), '']
    if notes:
        out += [*table(['Settings that differ', 'Planck column', 'Cosmology independent column'], notes), '']

    order = {survey: i for i, survey in enumerate(SURVEY_ORDER)}
    shown.sort(key=lambda s: (order.get(s['survey'], len(order)), s['survey'], -len(s['galaxies']), s['date']))
    rows, details = [], []
    for s in shown:
        z = [g['z'] for g in s['galaxies']]
        values = ['running'] * 2 if s['running'] else [bare(clocks[id(s)][m]['All']) for m in MEASURES]
        galaxies = f'{len(s["galaxies"])} so far' if s['running'] else str(len(s['galaxies']))
        rows.append([s['survey'], run_names(s), galaxies.replace(' ', NB), joined(s['window']), bins_text(s), s['cn'],
                     s['masks'], *values])
        words = [f'"{text(w["words"])}"' + (f' ({w["folder"]})' if len(s['started_by']) > 1 else '')
                 for w in s['started_by'] if w['words']]
        details.append([run_names(s), s['arm'], joined(s['date']), joined(f'{min(z):.2f}–{max(z):.2f}'), '; '.join(words)])
    out += ['# Runs', '', *table(['Survey', 'Run', 'Galaxies', 'Rest range (Å)', 'SFH bins', 'C and N', 'Masked',
                                  'Mass weighted', r'\(t_{90}\)'], rows), '',
            '<details><summary>Arms, dates and requests</summary>', '',
            *table(['Run', 'Arm', 'Date', 'Redshift', 'Request'], details), '', '</details>', '']

    others = [s for s in shown if not s['running'] and not any(s is h for h in headline)]
    if others:
        out += ['<details><summary>Cuts for every other run</summary>', '']
        for survey in sorted({s['survey'] for s in others}, key=lambda v: (order.get(v, len(order)), v)):
            group = [s for s in others if s['survey'] == survey]
            for measure in MEASURES:
                header = ['Cut'] + [f'{survey} ({MEASURE_LABELS[measure]}, {bins_label(s["bins"])})' for s in group]
                rows = [['Run'] + [run_names(s) for s in group], ['Arm'] + [s['arm'] for s in group],
                        *cut_rows(group, measure, clocks)]
                out += [*table(header, rows), '']
        out += ['</details>', '']
    return '\n'.join(out)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--json', action='store_true', help='print the samples and clock values; write nothing')
    args = parser.parse_args(argv)
    current, standins = samples()
    if args.json:
        out = []
        for s in current + standins:
            out.append({k: s[k] for k in ('arm', 'survey', 'data', 'window', 'bins', 'nbins', 'cn', 'masks',
                                          'date', 'parts', 'started_by')}
                       | {'n': len(s['galaxies']), 'running': s['running'],
                          'clock': {m: {name: cell(clock(s, m, cut)) for name, cut in CUTS} for m in MEASURES}})
        print(json.dumps(out, indent=1, ensure_ascii=False))
        return 0
    NOTE.write_text(render(current, standins, datetime.now()))
    print(f'wrote {NOTE.relative_to(ROOT)}')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
