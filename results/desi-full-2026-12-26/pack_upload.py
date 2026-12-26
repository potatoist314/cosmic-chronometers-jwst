"""Pack once what every rental needs, small enough for this Mac's slow uplink: python3 pack_upload.py.

upload/grid-*.xz   the nebular grid as a difference from the published grid (Zenodo 22937956), which each rental downloads
upload/alf-*.txz   the alf C/N response files that every part uses
"""
import io
import json
import lzma
import tarfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
GRIDS = Path.home() / ".ceridwen/grids"
PIECE = 64 * 2 ** 20  # bytes of the grid in one piece


def write(name, data):
    (HERE / "upload" / name).write_bytes(lzma.compress(data, preset=2))


old, new = (np.fromfile(GRIDS / f"amist_c3k_hr_krou_afe{end}.h5", np.uint8) for end in ("", "_nebular"))
new_length = len(new)
old = np.pad(old, (0, max(0, new_length - len(old))))[:new_length]
change = np.pad(old ^ new, (0, -new_length % 8))
jobs = []
for i, start in enumerate(range(0, len(change), PIECE)):
    jobs.append((f"grid-{i:02d}.xz", change[start:start + PIECE].reshape(-1, 8).T.tobytes()))  # byte planes pack better
files = sorted((ROOT / "data/raw/alf").rglob("*.s100"))
listed = set(json.loads((HERE / "part-1/run/manifest.json").read_text())["source"]["input_files"])
files = [f for f in files if str(f.relative_to(ROOT)) in listed]
for i in range(6):
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w") as archive:
        for f in files[i::6]:
            archive.add(f, f.relative_to(ROOT))
    jobs.append((f"alf-{i}.txz", buffer.getvalue()))
with ThreadPoolExecutor(3) as pool:
    list(pool.map(lambda job: write(*job), jobs))
sizes = {p.name: p.stat().st_size for p in sorted((HERE / "upload").glob("*.*xz"))}
print(sizes, sum(sizes.values()) / 1e6, "MB; grid length", new_length)
