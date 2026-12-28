#!/usr/bin/env python3
"""Fit parts of this folder on Vast RTX 5090 hosts, several at once, without the local figure rebuild.

Each PART is a folder here with an experiment.json; its fits go to PART/run and its log to PART/driver.log.

    ceridwen/.venv/bin/python results/desi-full-2026-12-26/run_parts.py [--jobs 4] [--budget 16] PART [PART ...]
"""
import argparse
import io
import json
import shlex
import signal
import subprocess
import sys
import tarfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
REVISION = '06fc8a4f'  # calibration_order "auto": the order follows the fitted rest-frame range
NOTEBOOK = 'notebooks/ceridwen_integrated_photometry_spectra.ipynb'
CAP = 1.0  # the runner's USD cap of one part


def spend(manifest):
    """USD of one run: Vast's charge for an ended rental once known, else price times time."""
    total = 0.0
    for attempt in manifest.get('attempts', []):
        if attempt.get('destroyed'):
            total += attempt.get('billed_usd', attempt['price'] * attempt['elapsed'] / 3600)
        else:
            total += attempt['price'] * (time.time() - attempt['started']) / 3600 + attempt['transfer_estimate']
    return total


def state(part):
    """USD so far, every fit retrieved, and whether a new rental can help (not a failed fit or stage)."""
    path = HERE / part / 'run/manifest.json'
    if not path.exists():
        return 0.0, False, True
    manifest = json.loads(path.read_text())
    done = len(manifest.get('completed_cells', [])) == len(manifest['source']['experiment'])
    retryable = not manifest['attempts'] or manifest['attempts'][-1].get('retryable') is not False
    return spend(manifest), done, retryable


def upload(run, attempt):
    """The runner's upload with a third of the bytes: the rental takes Ceridwen from GitHub and the published grid from
    Zenodo, and the packed rest (pack_upload.py) goes up in parallel. The runner checks every input's SHA-256 as before."""
    from benchmark import REMOTE, vast
    source, instance = run.data['source'], attempt['instance_id']
    target, port = vast._ssh_target(instance)
    here, there = HERE / 'upload', f'{REMOTE}/upload'
    vast._ssh(instance, f'mkdir -p {there} {REMOTE}/grid {REMOTE}/ceridwen', timeout=run.timeout(attempt))

    def send(path):
        for _ in range(4):  # a stalled stream resumes where it stopped
            try:
                return subprocess.run(['rsync', '-a', '--partial', '--inplace', '--timeout=60', '-e',
                                       shlex.join(['ssh', *vast._ssh_options(port)]), str(path), f'{target}:{there}/'],
                                      check=True, capture_output=True, timeout=run.timeout(attempt, 900))
            except subprocess.CalledProcessError as caught:
                error = caught
        raise error

    def fetch():
        commit = source['submodules']['ceridwen']
        vast._ssh(instance, f'set -e; cd {there}; '
                  f'curl -sfL --retry 5 https://codeload.github.com/potatoist314/ceridwen/tar.gz/{commit} '
                  f'| tar -xz --strip-components=1 -C {REMOTE}/ceridwen; '
                  'curl -sfL --retry 5 -o published.h5 '
                  '"https://zenodo.org/records/22937956/files/amist_c3k_hr_krou_afe.h5?download=1"',
                  timeout=run.timeout(attempt, 900))

    run.archive(attempt, ROOT, source['commit'], ('scripts', NOTEBOOK))
    run.archive(attempt, ROOT / 'external/sedpy_jax', source['submodules']['external/sedpy_jax'])
    rest = here / f'inputs-{instance}.txz'
    with tarfile.open(rest, 'w:xz') as archive:
        for name in source['input_files']:
            if not name.startswith('data/raw/alf/'):
                archive.add(ROOT / name, name)
        listing = json.dumps(source['input_files']).encode()
        info = tarfile.TarInfo('input-files.json')
        info.size = len(listing)
        archive.addfile(info, io.BytesIO(listing))
    try:
        with ThreadPoolExecutor(9) as pool:
            jobs = [pool.submit(fetch)] + [pool.submit(send, p) for p in (here / 'unpack_grid.py', rest, *sorted(here.glob('grid-*.xz')), *sorted(here.glob('alf-*.txz')))]
            for job in jobs:
                job.result()
    finally:
        rest.unlink()
    grid, = source['grids']
    remote_grid = f"{REMOTE}/grid/{grid['remote_name']}"
    check = f"{grid['grid_sha256']}  {remote_grid}"
    # The image has no xz program; Python unpacks.
    unpack = 'import sys, tarfile; [tarfile.open(p).extractall(sys.argv[1]) for p in sys.argv[2:]]'
    vast._ssh(instance, f'set -e; cd {there}; python3 -c {shlex.quote(unpack)} {REMOTE} *.txz; '
              f"python3 unpack_grid.py published.h5 {remote_grid} {Path(grid['grid']).stat().st_size} grid-*.xz; "
              f'printf %s {shlex.quote(check)} | sha256sum -c -; rm published.h5', timeout=run.timeout(attempt, 600))


def one(part):
    """One part in this process: the project's runner with its figure rebuild switched off."""
    sys.path.insert(0, str(ROOT / 'scripts'))
    import experiment
    experiment.regenerate_figures = lambda output: None
    experiment.Run.upload = upload
    # As the runner does: a terminated driver still destroys its rental.
    signal.signal(signal.SIGTERM, lambda *_: (_ for _ in ()).throw(KeyboardInterrupt()))
    try:
        return experiment.main(['run', str(HERE / part / 'experiment.json'), '--backend', 'vast',
                                '--gpu', 'RTX 5090', '--output', str(HERE / part / 'run'),
                                # Other jobs commit to this branch; a resumed part keeps its saved revision.
                                *([] if (HERE / part / 'run/manifest.json').exists() else ['--revision', REVISION])])
    except (experiment.vast.SweepError, subprocess.SubprocessError, OSError, ValueError, SyntaxError) as error:
        print(f'error: {error}', flush=True)
        return 2


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('parts', nargs='+')
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--budget', type=float, default=16.0, help='USD over every part folder here')
    parser.add_argument('--one', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.one:
        return one(args.parts[0])
    queue = [(part, 0) for part in args.parts if not state(part)[1]]
    active = {}
    while queue or active:
        for part, (process, tries) in list(active.items()):
            if process.poll() is not None:
                del active[part]
                cost, done, retryable = state(part)
                print(f'{time.strftime("%H:%M:%S")} {part}: exit {process.returncode}, '
                      f'{"complete" if done else "incomplete"}, ${cost:.3f}', flush=True)
                if not done and retryable and tries < 3 and cost < 0.7 * CAP:
                    queue.insert(0, (part, tries))
        # Every part folder with a manifest counts; a running part can still reach its cap.
        folders = [p.parent.parent.name for p in HERE.glob('*/run/manifest.json')]
        spent = sum(state(p)[0] for p in folders if p not in active)
        reserved = len(active) * CAP
        # One start per pass: the next driver then sees this one's host as taken.
        if queue and len(active) < args.jobs and spent + reserved + CAP <= args.budget:
            part, tries = queue.pop(0)
            log = (HERE / part / 'driver.log').open('a')
            active[part] = (subprocess.Popen([sys.executable, str(Path(__file__).resolve()), '--one', part],
                                             cwd=ROOT, stdout=log, stderr=subprocess.STDOUT), tries + 1)
            print(f'{time.strftime("%H:%M:%S")} {part}: started (try {tries + 1}); spent ${spent:.2f}', flush=True)
        if queue and not active:
            print(f'stopped before the budget: spent ${spent:.2f} of ${args.budget:.2f}; '
                  f'not run: {" ".join(p for p, _ in queue)}', flush=True)
            return 1
        time.sleep(20)
    return 0 if all(state(part)[1] for part in args.parts) else 1


if __name__ == '__main__':
    raise SystemExit(main())
