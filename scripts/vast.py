#!/usr/bin/env python3
"""Shared Vast.ai transport and offer policy for experiment and benchmark runners."""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import os
import json
import math
import re
import shlex
import subprocess
import time
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPOSITORY_URL = "https://github.com/potatoist314/cosmic-chronometers-jwst.git"
REMOTE_ROOT = "/workspace/cosmic-chronometers-jwst"

# Dependency-only image; runtime source remains pinned separately.
DEFAULT_IMAGE = "ghcr.io/potatoist314/ceridwen-gpu@sha256:e1c8846c0f06db1793ad788d46fcc99493cd9d5419aca4eecacce5fc30315c34"
LEGACY_IMAGE = "vastai/base-image:cuda-12.6.3-auto"
DEFAULT_DISK_GB = 40
DESTROY_ATTEMPTS = 3
VASTAI_JSON_ATTEMPTS = 3
BENCHMARK_GPU_MEMORY_MIB = 6000
SSH_KEY_PATH = Path.home() / ".ssh/id_ed25519"
EXPECTED_SPECTRUM_FILES = 1988

MAX_INET_COST_USD_PER_TB = 10.0
FIT_GPU_NAMES = ("RTX 5060", "RTX 5060 Ti", "RTX 5070", "RTX 5080", "RTX 5090")
FIT_MIN_RELIABILITY = 0.995
RELIABILITY_TIERS = (FIT_MIN_RELIABILITY, 0.96)
FIT_BID_MARGIN_USD = 0.005
FIT_MAX_INET_COST_USD_PER_TB = MAX_INET_COST_USD_PER_TB
HOSTS_PATH = PROJECT_ROOT / "scripts/vast_hosts.csv"


def experiment_cap(value):
    amount = float(value)
    if not math.isfinite(amount) or not 0 < amount <= 1:
        raise argparse.ArgumentTypeError("experiment spend cap must be above zero and at most USD 1")
    return amount


def host_outcomes(path=HOSTS_PATH):
    """Latest recorded outcome, good or poor, for each host id; later rows win."""
    with open(path, newline="") as handle:
        return {int(row["host_id"]): row["outcome"] for row in csv.DictReader(handle)}


def host_speeds(gpu, path=HOSTS_PATH):
    """Latest benchmark speed, '<N> calls/s' in the reason, for each host id with this GPU type."""
    with open(path, newline="") as handle:
        return {int(row["host_id"]): float(match[1]) for row in csv.DictReader(handle)
                if row["gpu"] == gpu and (match := re.search(r"(\d+) calls/s", row["reason"]))}


def bandwidth_qualifies(offer):
    return all(float(offer.get(field, math.inf)) < MAX_INET_COST_USD_PER_TB / 1000
               for field in ("inet_down_cost", "inet_up_cost"))


FIT_OFFER_QUERY_BASE = (f"gpu_name in [RTX_5060,RTX_5060_Ti,RTX_5070,RTX_5080,RTX_5090] verified=true rentable=true num_gpus=1 "
                        f"inet_down>200 disk_space>=40 reliability>{FIT_MIN_RELIABILITY} "
                        f"inet_down_cost<{FIT_MAX_INET_COST_USD_PER_TB / 1000} "
                        f"inet_up_cost<{FIT_MAX_INET_COST_USD_PER_TB / 1000}")
FIT_OFFER_QUERY = FIT_OFFER_QUERY_BASE


RUNNING_TIMEOUT_SECONDS = 600
SSH_TIMEOUT_SECONDS = 600
SSH_POLL_SECONDS = 15
BOOTSTRAP_TIMEOUT_SECONDS = 3600


def fit_bid_price(offer: dict[str, Any]) -> float:
    """Interruptible bid: the host's minimum bid plus a small margin; you pay the bid."""
    return round(float(offer["min_bid"]) + FIT_BID_MARGIN_USD, 4)


def fit_offer_price(offer: dict[str, Any], *, interruptible: bool = False) -> float:
    """Hourly price: the bid for an interruptible rental, else on-demand."""
    if interruptible and "min_bid" in offer:
        return fit_bid_price(offer) + float(offer.get("storage_total_cost") or 0)
    return float(offer.get("dph_total") or 1e9)


def fit_offer_qualifies(offer: dict[str, Any], *, interruptible: bool = False,
                        min_reliability: float = FIT_MIN_RELIABILITY) -> bool:
    """Require supported GPUs, the selected reliability tier, and bandwidth below $10/TB."""
    return (offer.get("gpu_name") in FIT_GPU_NAMES
            and float(offer.get("reliability2") or 0.0) > min_reliability
            and bandwidth_qualifies(offer))


def fit_offers(*, exclude_hosts=(), minimum_gpu_ram_mib=8000, interruptible=False):
    """Use the first reliability tier with eligible offers, ordered by hourly price."""
    for minimum in RELIABILITY_TIERS:
        query = FIT_OFFER_QUERY.replace(f"reliability>{FIT_MIN_RELIABILITY}",
                                        f"reliability>{minimum}")
        offers = [o for o in search_offers(query, rental_type="bid" if interruptible else "on-demand")
                  if fit_offer_qualifies(o, min_reliability=minimum)
                  and float(o.get("gpu_ram") or 0) >= minimum_gpu_ram_mib
                  and float(o.get("cuda_max_good") or 0) >= 12.6
                  and int(o.get("host_id") or 0) not in exclude_hosts]
        if offers:
            return sorted(offers, key=lambda o: fit_offer_price(o, interruptible=interruptible))
    return []


class SweepError(RuntimeError):
    """Report an unusable offer, instance, or remote command."""


class LocalSSHError(SweepError):
    """The local SSH client cannot run; waiting for a GPU cannot repair it."""


def check_local_ssh():
    """Parse SSH configuration locally without opening a network connection."""
    result = subprocess.run(['ssh', '-G', *_ssh_options('22'), 'root@127.0.0.1'],
                            capture_output=True, text=True, timeout=15, check=False)
    if result.returncode:
        raise LocalSSHError(f"local SSH preflight failed: {result.stderr.strip()}")


def _vastai(arguments: list[str], timeout: float = 180.0) -> str:
    command = ["vastai", *arguments]
    result = subprocess.run(
        command,
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        detail = result.stderr.strip() or result.stdout.strip()
        raise SweepError(f"{shlex.join(command)} failed: {detail}")
    return result.stdout


def _vastai_json(arguments: list[str], timeout: float = 180.0) -> Any:
    """Run a vastai command and parse its JSON, retrying an empty response."""
    attempts = 1 if arguments[:2] == ["create", "instance"] else VASTAI_JSON_ATTEMPTS
    for attempt in range(attempts):
        output = _vastai([*arguments, "--raw"], timeout=timeout)
        start = min(
            (index for index in (output.find("["), output.find("{")) if index >= 0),
            default=-1,
        )
        if start >= 0:
            return json.loads(output[start:])
        if attempt + 1 < attempts:
            time.sleep(SSH_POLL_SECONDS)
    raise SweepError(f"vastai returned no JSON: {output.strip()[:200]}")


def search_offers(extra_query: str = "", *, rental_type: str = "on-demand",
                  disk: int = DEFAULT_DISK_GB) -> list[dict[str, Any]]:
    """Search explicit rental terms, sorted by hourly price for the requested disk."""
    query = f"num_gpus=1 rentable=true {extra_query}".strip()
    offers = _vastai_json(["search", "offers", query, "--no-default",
                          "--type", rental_type, "--storage", str(disk),
                          "--order", "dph", "--limit", "5000"])
    if not isinstance(offers, list):
        raise SweepError("vastai search offers did not return a list")
    if len(offers) >= 5000:
        raise SweepError("offer search reached its limit; narrow the GPU query before renting")
    return [{**offer, "rental_type": rental_type} for offer in offers]


def _ssh_options(port: str) -> list[str]:
    """Offer only the Vast-registered key, so sshd cannot exhaust its tries."""
    return [
        "-p",
        port,
        "-i",
        str(SSH_KEY_PATH),
        "-o",
        "IdentitiesOnly=yes",
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "UserKnownHostsFile=/dev/null",
        "-o",
        "LogLevel=ERROR",
        "-o",
        "ConnectTimeout=20",
        # Bootstrap runs for minutes without output; keep the channel alive.
        "-o",
        "ServerAliveInterval=30",
        "-o",
        "ServerAliveCountMax=20",
    ]


def _attach_ssh_key(instance_id: int) -> None:
    """Install the account key on the instance.

    A freshly created instance does not reliably carry the account key, so
    ``vastai ssh-url`` can resolve while every login is refused.
    """
    public_key = SSH_KEY_PATH.with_suffix(".pub").read_text().strip()
    _vastai(["attach", "ssh", str(instance_id), public_key])


_ssh_targets: dict[int, tuple[str, str]] = {}


def _ssh_target(instance_id: int) -> tuple[str, str]:
    """Resolve the SSH target once per instance; the URL is stable for its life."""
    if instance_id not in _ssh_targets:
        url = _vastai(["ssh-url", str(instance_id)]).strip()
        remainder = url.removeprefix("ssh://")
        credentials, _, address = remainder.rpartition("@")
        host, _, port = address.partition(":")
        if not host or not port:
            raise SweepError(f"could not parse the ssh url: {url}")
        _ssh_targets[instance_id] = (f"{credentials or 'root'}@{host}", port)
    return _ssh_targets[instance_id]


def _ssh(
    instance_id: int,
    command: str,
    timeout: float,
    check: bool = True,
) -> subprocess.CompletedProcess[str]:
    target, port = _ssh_target(instance_id)
    result = subprocess.run(
        ["ssh", *_ssh_options(port), target, command],
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode and any(message in result.stderr.lower() for message in
                                 ('no user exists for uid', "you don't exist", 'getpwuid')):
        raise LocalSSHError(f"local SSH failure: {result.stderr.strip()}")
    if check and result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise SweepError("\n".join(detail[-20:]) or "remote command failed")
    return result


def _instance_state(instance_id: int) -> dict[str, Any]:
    payload = _vastai_json(["show", "instance", str(instance_id)])
    if isinstance(payload, list):
        return payload[0] if payload else {}
    return payload


def _wait_for_running(instance_id: int, log: Any) -> None:
    deadline = time.monotonic() + RUNNING_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        state = _instance_state(instance_id)
        status = state.get("actual_status")
        if status == "running":
            return
        if status in {"exited", "offline"}:
            raise SweepError(f"instance entered status {status!r} before running")
        log(f"waiting for instance {instance_id}: status={status}")
        time.sleep(SSH_POLL_SECONDS)
    raise SweepError("instance did not reach the running status in time")


def _wait_for_ssh(instance_id: int, log: Any) -> None:
    deadline = time.monotonic() + SSH_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        try:
            probe = _ssh(instance_id, "true", timeout=60.0, check=False)
        except LocalSSHError:
            raise
        except (SweepError, subprocess.TimeoutExpired) as error:
            log(f"SSH not ready: {error}")
            probe = None
        if probe is not None and probe.returncode == 0:
            return
        log(f"waiting for ssh on instance {instance_id}")
        time.sleep(SSH_POLL_SECONDS)
    raise SweepError("ssh did not become available in time")


def _rsync(
    port: str,
    source: str,
    destination: str,
    timeout: float,
    mirror: bool = False,
) -> None:
    shell = " ".join(shlex.quote(part) for part in ["ssh", *_ssh_options(port)])
    command = ["rsync", "-a", "--partial", "-e", shell]
    if mirror:
        command.append("--delete")
    result = subprocess.run(
        [*command, source, destination],
        check=False,
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    if result.returncode != 0:
        detail = (result.stderr or result.stdout).strip().splitlines()
        raise SweepError("rsync failed: " + ("\n".join(detail[-10:]) or "unknown"))


# Surveys read from data/processed/<data_source>/<target>.fits (SPECTRUM, PHOTOMETRY tables), with the
# primary-header key of the object id: scripts/manga_aperture_spectra.py, scripts/sdss_spectra.py,
# scripts/gama_spectra.py, scripts/vandels_spectra.py, scripts/jwst_ito2026_spectra.py,
# scripts/desi_spectra.py.
PROCESSED_SOURCES = {'manga_dr17': 'NSAID', 'sdss_dr17': 'OBJID', 'sdss_dr17_model': 'OBJID',
                     'gama_dr4': 'CATAID', 'vandels_dr4': 'OBJID', 'jwst_ito2026': 'ITOID',
                     'desi_dr1': 'TARGETID'}


def processed_cell(cell):
    """True for a fit of a processed survey spectrum (notebook SETTINGS["data_source"])."""
    return cell['settings'].get('data_source', 'legac_dr2') in PROCESSED_SOURCES


LEGAC_DR3_CATALOGUE = 'data/raw/legac_dr3/legac_DR3.fits'


def legac_dr3_cell(cell):
    """True for a fit of a LEGA-C DR3 spectrum (notebook SETTINGS["data_source"])."""
    return cell['settings'].get('data_source', 'legac_dr2') == 'legac_dr3'


def selected_inputs(cells):
    files = {'external/fsps/data/emlines_info.dat'} | {
        'data/raw/legac_dr2/legaCdr2.fits.gz',
        'data/raw/cosmos2015/cosmos2015_legac_dr2_photometry_1arcsec.fits',
        'data/raw/cosmos2015/cosmos2015_legac_dr2_apertures_1arcsec.fits',
    }
    # read_matches() opens every matched catalogue, regardless of the fit selection.
    matched_catalogs = ['cosmos2020/cosmos2020_classic_legac_dr2_1arcsec.fits',
                        'cosmos2020/cosmos2020_farmer_legac_dr2_1arcsec.fits',
                        'cosmos2025/cosmos2025_phot_legac_dr2_1arcsec.fits']
    catalogs = dict.fromkeys(('cosmos2020_classic', 'cosmos2020_farmer',
                              'cosmos2025', 'cosmos2025_uv'), matched_catalogs)
    for cell in cells:
        mock_data = cell['settings'].get('mock_data')
        if mock_data is not None:
            files.add(mock_data)
        response = cell['settings'].get('abundance_response')
        if response is not None:
            files.update(str(path.relative_to(PROJECT_ROOT))
                         for path in (PROJECT_ROOT / response).glob('*.abund.krpa.s100'))
        if processed_cell(cell):
            files.add(f"data/processed/{cell['settings']['data_source']}/{cell['target_metadata']['filename']}")
            if cell['settings']['data_source'] == 'gama_dr4':  # KiDS OmegaCAM curves of the notebook's CERIDWEN_FILTER_DIR
                files.update(f'data/raw/gama_dr4/filters/omegacam_{band}.par' for band in 'ugri')
            continue
        matched = catalogs.get(cell['settings']['photometry'], [])
        if legac_dr3_cell(cell):
            files.update({LEGAC_DR3_CATALOGUE, 'data/raw/legac_dr3/sp/' + cell['target_metadata']['filename']})
            # cosmos_photometry.read_matches(release="dr3") opens the DR3 match files.
            matched = [name.replace('legac_dr2', 'legac_dr3') for name in matched]
            if matched:
                matched.append('cosmos2015/cosmos2015_legac_dr3_apertures_1arcsec.fits')
        else:
            files.add('data/raw/legac_dr2/sp/' + cell['target_metadata']['filename'])
        files.add('data/raw/hst_f814w/' + cell['target'] + '.fits')
        files.update('data/raw/' + name for name in matched)
    return sorted(files)


def notebook_settings():
    """SETTINGS of the working-tree production notebook."""
    cells = json.loads((PROJECT_ROOT / 'notebooks/ceridwen_integrated_photometry_spectra.ipynb').read_text())['cells']
    top = next(''.join(c['source']) for c in cells if 'SETTINGS = {' in ''.join(c['source']))
    return next(ast.literal_eval(node.value) for node in ast.parse(top).body if isinstance(node, ast.Assign)
                and getattr(node.targets[0], 'id', None) == 'SETTINGS')


def target_inputs(targets, photometry="cosmos2025_uv"):
    """Resolve catalogue filenames with the local scientific interpreter."""
    code = """
import json, sys
from astropy.table import Table
catalogue = Table.read(sys.argv[1])
def text(value):
    return value.decode() if isinstance(value, bytes) else str(value)
print(json.dumps({text(row['SPECT_ID']): text(row['Filename']) for row in catalogue}))
"""
    filenames = json.loads(subprocess.check_output([
        str(PROJECT_ROOT / 'ceridwen/.venv/bin/python'), '-c', code,
        str(PROJECT_ROOT / 'data/raw/legac_dr2/legaCdr2.fits.gz')], text=True))
    # The notebook default response files: these runners fit with the notebook SETTINGS.
    settings = {'photometry': photometry, 'abundance_response': notebook_settings()['abundance_response']}
    files = selected_inputs([{'target': target, 'target_metadata': {'filename': filenames[target]},
                             'settings': settings} for target in targets])
    for name in files:
        if not (PROJECT_ROOT / name).is_file():
            raise SweepError(f'missing selected input: {name}')
    return files


def _upload_inputs(instance_id: int, log: Any, timeout: float = 3600.0, *, targets) -> None:
    """Upload and verify only the selected target inputs."""
    files = target_inputs(targets)
    target, port = _ssh_target(instance_id)
    log(f'uploading {len(files)} selected input files')
    _ssh(instance_id, f'mkdir -p {shlex.quote(REMOTE_ROOT)}', timeout=60)
    subprocess.run(['rsync', '-aR', '--partial', '-e', shlex.join(['ssh', *_ssh_options(port)]),
                    *files, f'{target}:{REMOTE_ROOT}/'], cwd=PROJECT_ROOT,
                   check=True, capture_output=True, timeout=timeout)
    payload = json.dumps(files)
    checks = ' && '.join('test -f ' + shlex.quote(REMOTE_ROOT + '/' + name) for name in files)
    _ssh(instance_id, f'printf %s {shlex.quote(payload)} > {REMOTE_ROOT}/input-files.json && {checks}', timeout=180)
    log('selected input files verified')


def _bootstrap(instance_id: int, log: Any, timeout: float = BOOTSTRAP_TIMEOUT_SECONDS) -> None:
    log("bootstrapping the CUDA environment")
    grid = Path(os.environ.get('CERIDWEN_GRID_DIR', Path.home() / '.ceridwen/grids')) / 'amist_c3k_hr_krou_afe.h5'
    environment = ''
    if grid.is_file():
        target, port = _ssh_target(instance_id)
        remote_grid = '/root/.ceridwen/grids/' + grid.name
        _ssh(instance_id, 'mkdir -p /root/.ceridwen/grids', timeout=60)
        _rsync(port, str(grid), f'{target}:{remote_grid}', timeout=timeout)
        with grid.open('rb') as stream:
            digest = hashlib.file_digest(stream, 'sha256').hexdigest()
        check = shlex.quote(digest + '  ' + remote_grid)
        _ssh(instance_id, f'printf %s {check} | sha256sum -c -', timeout=timeout)
        environment = f'CERIDWEN_GRID_PATH={shlex.quote(remote_grid)} '
    result = _ssh(
        instance_id,
        f"cd {shlex.quote(REMOTE_ROOT)} && "
        f"CERIDWEN_MIN_GPU_MEMORY_MIB={BENCHMARK_GPU_MEMORY_MIB} "
        f"{environment}bash scripts/bootstrap_vast_ai.sh",
        timeout=timeout,
    )
    for line in result.stdout.strip().splitlines()[-4:]:
        log(f"bootstrap: {line}")


def _verify_cuda_backend(instance_id: int, log: Any, timeout: float = 600.0) -> None:
    """Prove the benchmark interpreter sees a GPU before the benchmark runs.

    The bootstrap checks CUDA in its own shell. Checking again here, through
    the same command form the benchmark uses, catches an environment that
    passed the bootstrap and still cannot reach the GPU.
    """
    probe = (
        "import jax;"
        "print('devices', jax.devices());"
        "print('backend', jax.default_backend())"
    )
    result = _ssh(
        instance_id,
        f"cd {shlex.quote(REMOTE_ROOT)} && "
        "JAX_PLATFORMS=cuda JAX_ENABLE_X64=1 LD_LIBRARY_PATH= "
        f".venv-ceridwen-gpu/bin/python -c {shlex.quote(probe)} 2>&1 | tail -4; "
        "df -h /workspace | tail -1",
        timeout=timeout,
        check=False,
    )
    output = result.stdout.strip()
    for line in output.splitlines():
        log(f"probe: {line}")
    if "backend gpu" not in output:
        raise SweepError(f"the benchmark interpreter has no GPU backend: {output}")


def _instance_exists(instance_id: int) -> bool:
    instances = _vastai_json(["show", "instances"])
    return any(int(entry["id"]) == instance_id for entry in instances)


def _destroy(instance_id: int, log: Any) -> None:
    """Destroy the instance and confirm it is gone, so a rental cannot leak.

    ``vastai destroy instance`` prompts for confirmation and exits zero when it
    reads no answer, so a return code alone does not prove the rental ended.
    """
    for _ in range(DESTROY_ATTEMPTS):
        try:
            _vastai(["destroy", "instance", str(instance_id), "-y"])
            if not _instance_exists(instance_id):
                log(f"destroyed instance {instance_id}")
                return
        except SweepError as error:
            log(f"destroy attempt failed for {instance_id}: {error}")
        time.sleep(SSH_POLL_SECONDS)
    log(f"LEAKED INSTANCE {instance_id}: destroy it manually, it is still billing")


def _create_instance(offer: dict[str, Any], args: argparse.Namespace) -> int:
    slug = str(offer["gpu_name"]).lower().replace(" ", "-")
    payload = _vastai_json(
        [
            "create",
            "instance",
            str(offer["id"]),
            "--image",
            args.image,
            "--disk",
            str(args.disk),
            "--ssh",
            "--direct",
            "--onstart-cmd",
            "touch /root/.no_auto_tmux",
            "--cancel-unavail",
            "--label",
            getattr(args, "label", f"ceridwen-bench-{slug}"),
            *(["--bid_price", str(args.bid)] if getattr(args, "bid", None) else []),
        ],
        timeout=300.0,
    )
    if not payload.get("success", False):
        raise SweepError(f"vastai refused the rental: {payload}")
    return int(payload["new_contract"])
