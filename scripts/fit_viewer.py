"""Watch every stored fit of a survey one galaxy after another: one self-contained HTML file, and one MP4 per survey.

    ceridwen/.venv/bin/python scripts/fit_viewer.py                                  read all surveys and write the viewer
    ceridwen/.venv/bin/python scripts/fit_viewer.py JWST --also results/NEW/run-*    add runs to one survey; the others are not read again
    ceridwen/.venv/bin/python scripts/fit_viewer.py DESI LEGA-C --video              read these two again and write their MP4s, two galaxies per second

Reads stored fits; evaluates no model. Output folder: results/fit-viewer-2026-12-26 (--out). Each survey is kept in packs/, with the
list of its run folders, so a later --also adds to it. A galaxy found in two runs is taken from the run given last.

Residuals are (data - model) / measured error. The fitted noise floor is not in that error: a fit can enlarge the floor until a misfit
looks like noise. The shaded band is 2 sigma of the error the fit used, floor included.
"""
import argparse
import base64
import gzip
import json
import subprocess
import sys
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "external/sedpy_jax")]
import matplotlib as mpl  # noqa: E402
import spectral_figures as sf  # noqa: E402
from ceridwen.observation.absorption_features import feature_windows  # noqa: E402
from review_fits import MICROJANSKY_PHOT, MICROJANSKY_SPEC, find, load_galaxy, short  # noqa: E402

RESULTS, REVIEW = ROOT / "results", ROOT / "results/fit-review-2026-12-24"
LEGAC, LEGAC6 = RESULTS / "legac-cosmos2020-prep-2026-12-24", RESULTS / "legac-order6-2026-12-28"
DESI = RESULTS / "desi-full-2026-12-26"
SURVEYS = {  # run folders and arm; desi() and legac() choose the fit galaxy by galaxy
    "SDSS": (["results/sdss-500-2026-11-26"], "age15_nad"),
    "DESI": ([], None),
    "LEGA-C": ([], None),
    "JWST": (["results/jwst-fixed-clock/pilot", "results/jwst-fixed-clock/part?"], "fixed5"),
}
FONT = Path("/System/Library/Fonts/Supplemental/STIXTwoText.ttf")
CHROME = "Library/Caches/ms-playwright/chromium_headless_shell-*/*/chrome-headless-shell"


def desi():
    """The complete order-18 fit of each galaxy, from the table of the full run."""
    return {Path(f).name: ROOT / f for f in pd.read_csv(DESI / "ages.csv").folder}


def legac():
    """The order-6 fit of each clock galaxy; for the others the order-10 COSMOS2020 fit (the refit, else the stored one)."""
    table = pd.read_csv(LEGAC / "ages.csv")
    table = table[table.on2020]
    name = lambda found: {k.split("-", 1)[1]: v for k, v in found.items()}  # noqa: E731
    stored = name(find([RESULTS / r for r in ("legac-dr3-cn-free-age15-2026-11-29", "legac-199-2026-12-21", "legac-bad-data-prep-2026-12-22")], None))
    refit, order6 = name(find([LEGAC], None)), name(find([LEGAC6], None))
    fits = [order6.get(r.target) or (refit if r.refit else stored)[r.target] for r in table.itertuples()]
    return {f.name: f for f in fits}


def notes(survey):
    """Notes made by eye: {galaxy: [photometry fits, spectrum fits, note]}."""
    if survey == "DESI":
        return {f"{r.targetid}-{r.targetid}": [r.photometry, r.spectrum, r.note] for r in pd.read_csv(DESI / "eye.csv").itertuples()}
    v = pd.read_csv(REVIEW / "verdicts.csv")
    v = v[(v.survey == survey.lower().replace("-", "")) & v.photometry.notna()]
    out = {r.target: [r.photometry, r.spectrum, r.note] for r in v.itertuples()}
    if survey == "LEGA-C":  # verdicts.csv judges the COSMOS2025 fit of the galaxies that were fitted again
        for path in sorted((REVIEW / "legac-2020").glob("eye-*.tsv")):
            for q in (line.split("\t") for line in path.read_text().splitlines()):
                out[q[1]] = [q[2], q[3], "; ".join(q[4:]).strip()]
        judged = {r.target: [r.photometry, r.spectrum, r.note] for r in pd.read_csv(LEGAC6 / "look.csv").itertuples()}
        for f in find([LEGAC6], None):  # a note on the order-10 fit does not describe the order-6 fit
            out[f] = judged.get(f.split("-", 1)[1])
    return out


def galaxy(folder, note):
    """Header entry and the five pixel arrays of one fit."""
    g = load_galaxy(folder)
    p, d, wave = g.derived_phot, g.derived_spec, g.spec["wavelength"].astype(float)
    m = d["mask"].astype(bool)
    k = slice(np.flatnonzero(m)[0], np.flatnonzero(m)[-1] + 1)
    wave, m = wave[k], m[k]
    data, model, error, used = (d[n][k] * MICROJANSKY_SPEC for n in ("observed", "posterior_q50", "uncertainty", "effective_uncertainty"))
    pull = (data - model) / error
    lowest, step = model.min(), max(np.ptp(model) / 60000, np.median(error[m]) / 100)
    ticks = np.round(wave * 100).astype(np.int64)
    levels = np.round((model - lowest) / step).astype(np.int64)
    safe = np.where(m, error, np.median(error[m]))
    unit = safe.min()
    arrays = dict(wave=np.diff(ticks, prepend=ticks[0]).astype("<u2"), model=np.diff(levels, prepend=0).astype("<i2"),
                  pull=np.where(m, np.clip(np.round(np.where(m, pull, 0) * 100), -32000, 32000), -32768).astype("<i2"),
                  error=np.round(400 * np.log(safe / unit)).astype("<u2"),
                  ratio=np.clip(np.round(100 * np.log(np.where(m, used / safe, 1))), 0, 255).astype("u1"))
    order = np.argsort(p["wavelength"])
    flux, sigma, fit = (p[n][order] * MICROJANSKY_PHOT for n in ("observed", "uncertainty", "posterior_q50"))
    ok = p["mask"].astype(bool)[order]
    middle, seen = np.median(model[m]), data[m]
    entry = dict(id=g.target, z=g.z, poly=int(g.extra["calibration_order"]) if "calibration_order" in g.extra else None, sn=g.catalogue_sn, n=len(wave), w0=int(ticks[0]), lo=lowest, step=step, unit=unit, note=note,
                 middle=middle, low=min(np.percentile(seen, .5), model[m].min()), high=max(np.percentile(seen, 99.5), model[m].max()),
                 chi=[float(np.mean(((flux - fit) / sigma)[ok] ** 2)), float(np.mean(pull[m] ** 2))],
                 bands=[short(g.phot["filters"][i]) for i in order], x=p["wavelength"][order].round(1).tolist(),
                 f=flux.tolist(), e=sigma.tolist(), m=fit.tolist(), used=ok.astype(int).tolist())
    rest = wave[m] / (1 + g.z)
    return entry, arrays, (rest.min(), rest.max())


def pack(survey, also, out):
    """Read one survey and write packs/SURVEY.gz: header length, header, then the pixel arrays with their bytes split in planes."""
    path = out / "packs" / f"{survey}.gz"
    extra = []
    if also:
        if path.exists():
            stored = gzip.decompress(path.read_bytes())
            extra = json.loads(stored[4:4 + int.from_bytes(stored[:4], "little")])["extra"]
        extra = list(dict.fromkeys(extra + [str(Path(r).resolve().relative_to(ROOT)) for r in also]))
    globs, arm = SURVEYS[survey]
    fits = {"DESI": desi, "LEGA-C": legac}[survey]() if survey in ("DESI", "LEGA-C") else find([p for g in globs for p in sorted(ROOT.glob(g))], arm)
    fits |= find([ROOT / r for r in extra], None)
    judged = notes(survey)
    entries, arrays, rest = zip(*(galaxy(f, judged.get(k)) for k, f in fits.items()))
    order = sorted(range(len(entries)), key=lambda i: entries[i]["z"])
    entries, arrays = [entries[i] for i in order], [arrays[i] for i in order]
    ratio = lambda key, q: float(np.percentile([e[key] / e["middle"] for e in entries], q))  # noqa: E731
    first, last = min(r[0] for r in rest), max(r[1] for r in rest)
    orders = {e["poly"] for e in entries}
    windows = feature_windows([n for n, _ in sf.MARKED_FEATURES], zred=0, window_kms=1000.0)
    header = dict(
        name=survey, extra=extra, mixed=len(orders) > 1, rest=[float(first), float(last)],
        spectrum=[max(0.0, ratio("low", 5) - .05) if ratio("low", 5) > .35 else 0.0, ratio("high", 80) + .08],  # share of the median flux
        band_range=[min(min(e["x"]) for e in entries), max(max(e["x"]) for e in entries)],
        decades=float(np.percentile([np.log10(max(e["m"]) / min(e["m"])) for e in entries], 90)) + .15,
        features=[[label, mpl.colors.to_hex(sf.FEATURE_COLORS[n]), float(a), float(b)]
                  for (n, label), (a, b) in zip(sf.MARKED_FEATURES, windows) if b > first and a < last],
        galaxies=entries)
    text = json.dumps(header, separators=(",", ":"), default=float).encode()
    body = b"".join(np.frombuffer(joined.tobytes(), "u1").reshape(len(joined), -1).T.tobytes()
                    for joined in (np.concatenate([a[n] for a in arrays]) for n in ("wave", "model", "pull", "error", "ratio")))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(gzip.compress(len(text).to_bytes(4, "little") + text + b"\0" + body, 9))
    print(f"{survey}: {len(entries)} galaxies, {path.stat().st_size / 1e6:.1f} MB, {sum(e['note'] is not None for e in entries)} with notes, "
          + ", ".join(f"{sum(e['poly'] == o for e in entries)} at polynomial order {o}" for o in orders))


def font():
    """STIX Two Text, the letters of the figures only, as a data URI."""
    from fontTools import subset
    with tempfile.TemporaryDirectory() as folder:
        uris = []
        for path in (FONT, FONT.with_name("STIXTwoText-Italic.ttf")):
            small = Path(folder) / (path.stem + ".woff")
            subset.main([str(path), f"--output-file={small}", "--flavor=woff", "--layout-features=kern,liga,tnum,lnum",
                         "--unicodes=U+0020-007E,U+00B1,U+00B2,U+00B5,U+00C5,U+00D7,U+0370-03FF,U+2212,U+2070-209F"])
            uris.append("data:font/woff;base64," + base64.b64encode(small.read_bytes()).decode())
    return uris


def page(out):
    packs = {s: out / "packs" / f"{s}.gz" for s in SURVEYS}
    upright, italic = font()
    blocks = "\n".join(f'<script type="text/plain" class="pack" data-name="{s}">{base64.b64encode(p.read_bytes()).decode()}</script>'
                       for s, p in packs.items() if p.exists())
    text = PAGE.replace("@UPRIGHT@", upright).replace("@ITALIC@", italic).replace("@PACKS@", blocks)
    (out / "survey-fits.html").write_text(text)
    print(out / "survey-fits.html", f"{len(text) / 1e6:.1f} MB")


def video(out, survey):
    """The page draws each frame in a headless browser and posts it here; ffmpeg joins them."""
    path = out / f"{survey.lower()}-fits.mp4"
    encoder = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "image2pipe", "-framerate", "2", "-c:v", "png", "-i", "-", "-c:v", "libx264",
                                "-crf", "26", "-g", "4", "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(path)], stdin=subprocess.PIPE)
    count = [0]

    class Handler(BaseHTTPRequestHandler):
        def reply(self, body=b"", kind="text/html; charset=utf-8"):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self.reply((out / "survey-fits.html").read_bytes() if self.path.startswith("/?") else b"")

        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            if self.path == "/frame":
                encoder.stdin.write(body)
                count[0] += 1
            self.reply()
            if self.path == "/done":
                server.shutdown_request_seen = True

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.shutdown_request_seen, server.timeout = False, 1
    with tempfile.TemporaryDirectory() as profile:
        browser = subprocess.Popen([str(sorted(Path.home().glob(CHROME))[-1]), "--headless", "--disable-gpu", f"--user-data-dir={profile}", "--remote-debugging-port=0",
                                    f"http://127.0.0.1:{server.server_port}/?video#{survey}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        while not server.shutdown_request_seen:
            server.handle_request()
        browser.terminate()
        browser.wait()
    encoder.stdin.close()
    encoder.wait()
    print(path, f"{count[0]} frames, {path.stat().st_size / 1e6:.1f} MB")


PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Survey fits</title>
<style>
@font-face { font-family: "Fit"; src: url(@UPRIGHT@) format("woff"); font-weight: 400 700; }
@font-face { font-family: "Fit"; src: url(@ITALIC@) format("woff"); font-weight: 400 700; font-style: italic; }
:root {
  color-scheme: light dark;
  --desk: #e6ebf0; --plate: #ffffff; --ink: #16232f; --soft: #566573; --data: #3d4b58; --pixel: #8795a2; --model: #d3122e; --band: #dbe4ec; --edge: #a9b6c2;
  --figure: "Fit", "STIX Two Text", "Times New Roman", serif;
}
@media (prefers-color-scheme: dark) {
  :root { --desk: #1c2732; --plate: #243140; --ink: #edf2f6; --soft: #a9b7c4; --data: #c3ced8; --pixel: #8496a7; --model: #ff6a5c; --band: #34465a; --edge: #5d7184; }
}
* { box-sizing: border-box; }
html, body { height: 100%; margin: 0; }
body { display: flex; flex-direction: column; background: var(--desk); color: var(--ink); font: 14px/1.3 system-ui, -apple-system, sans-serif;
  padding: max(10px, env(safe-area-inset-top)) max(14px, env(safe-area-inset-right)) max(10px, env(safe-area-inset-bottom)) max(14px, env(safe-area-inset-left)); gap: 8px;
  height: 100dvh; -webkit-text-size-adjust: 100%; }
.top, .name, .play { display: flex; align-items: center; gap: 8px 14px; }
.top { justify-content: space-between; flex-wrap: wrap; }
.surveys, .pick, .step { display: flex; gap: 4px; }
.pick { gap: 8px; }
button, select, input { font: inherit; color: inherit; }
button, select, .find { min-height: 34px; border: 1px solid transparent; border-radius: 5px; background: none; padding: 0 10px; }
button { cursor: pointer; }
select, .find { border-color: var(--edge); background: var(--plate); }
.find { width: 150px; }
button:hover { background: color-mix(in srgb, var(--ink) 9%, transparent); }
button[aria-pressed="true"] { background: var(--ink); color: var(--plate); }
:focus-visible { outline: 2px solid var(--model); outline-offset: 2px; }
.name { font-family: var(--figure); font-variant-numeric: tabular-nums lining-nums; align-items: baseline; font-size: 17px; }
.name h1 { font-size: 22px; font-weight: 600; margin: 0; line-height: 1.15; }
.name i { font-style: italic; }
.name button { font: 13px system-ui, -apple-system, sans-serif; margin-left: auto; min-height: 28px; color: var(--soft); }
.note { margin: 0; flex: none; height: 3.9em; overflow-y: auto; max-width: 110ch; }  /* fixed, so that the panels do not move */
.note[hidden] { display: none; }
.plate { flex: 1; min-height: 300px; position: relative; background: var(--plate); border-radius: 3px; cursor: pointer; overflow: hidden; }
canvas { position: absolute; inset: 0; width: 100%; height: 100%; display: block; }
.play .step button { min-width: 40px; min-height: 40px; padding: 0; display: grid; place-items: center; }
.play svg { width: 18px; height: 18px; fill: currentColor; }
.play #toggle { background: var(--ink); color: var(--plate); min-width: 56px; }
.play input { flex: 1; min-width: 0; accent-color: var(--ink); height: 40px; margin: 0; cursor: pointer; }
.count { font-variant-numeric: tabular-nums; min-width: 6.2em; text-align: right; white-space: nowrap; }
@media (max-width: 700px) {
  body { padding-left: 8px; padding-right: 8px; gap: 6px; }
  .surveys { width: 100%; justify-content: space-between; }
  .surveys button { padding: 0 7px; }
  .pick { width: 100%; }
  .pick select, .find { flex: 1; min-width: 0; width: 0; font-size: 16px; }
  .pick select { flex: 1.5; }
  .name { font-size: 15px; gap: 4px 10px; } .name h1 { font-size: 18px; } .name button { padding: 0 4px; }
  .play { flex-wrap: wrap; justify-content: space-between; gap: 4px 6px; }
  .play .count { min-width: 0; }
  .play input { flex: 1 0 100%; order: -1; height: 30px; }
  .play select { font-size: 16px; padding: 0 4px; }
}
@media (max-height: 480px) { .top .find { display: none; } body { gap: 4px; padding-top: 4px; padding-bottom: 4px; } .plate { min-height: 200px; } }
</style>
</head>
<body>
<div class="top">
  <div class="surveys" role="group" aria-label="Survey"></div>
  <div class="pick">
    <select id="order" aria-label="Order">
      <option value="z">By redshift</option>
      <option value="1">Worst spectrum first</option>
      <option value="0">Worst photometry first</option>
    </select>
    <input class="find" id="find" list="names" placeholder="Go to galaxy" aria-label="Go to galaxy" autocomplete="off" autocapitalize="off" spellcheck="false" enterkeyhint="go">
    <datalist id="names"></datalist>
  </div>
</div>
<div class="name"><h1 id="id"></h1><span><i>z</i> <span id="z"></span></span><span>S/N <span id="sn"></span></span><button id="notes" aria-expanded="false">Show notes</button></div>
<p class="note" id="note" hidden></p>
<div class="plate"><canvas id="plot" role="img"></canvas></div>
<div class="play">
  <div class="step">
    <button id="back" aria-label="Previous galaxy"><svg viewBox="0 0 18 18"><path d="M13 2v14L4 9z"/></svg></button>
    <button id="toggle" aria-label="Play"><svg viewBox="0 0 18 18"><path id="icon" d="M4 1.5v15L16 9z"/></svg></button>
    <button id="next" aria-label="Next galaxy"><svg viewBox="0 0 18 18"><path d="M5 2v14l9-7z"/></svg></button>
  </div>
  <input type="range" id="bar" min="0" value="0" step="1" aria-label="Galaxy">
  <span class="count" id="count"></span>
  <select id="speed" aria-label="Speed">
    <option value="1">1 per second</option><option value="2" selected>2 per second</option><option value="4">4 per second</option>
    <option value="8">8 per second</option><option value="15">15 per second</option>
  </select>
</div>
@PACKS@
<script>
"use strict";
const $ = id => document.getElementById(id), canvas = $("plot"), LIMIT = 6;
const surveys = {}, last = {};
let survey, order = [], at = 0, playing = false, layout = "", colour = {};

/* ---------- stored numbers ---------- */
async function load(name) {
  if (surveys[name]) return surveys[name];
  const text = atob(document.querySelector(`.pack[data-name="${name}"]`).textContent), packed = new Uint8Array(text.length);
  for (let i = 0; i < text.length; i++) packed[i] = text.charCodeAt(i);
  const raw = new Uint8Array(await new Response(new Blob([packed]).stream().pipeThrough(new DecompressionStream("gzip"))).arrayBuffer());
  const size = new DataView(raw.buffer).getUint32(0, true), s = JSON.parse(new TextDecoder().decode(raw.subarray(4, 4 + size)));
  const total = s.galaxies.reduce((t, g) => t + g.n, 0);
  let p = 5 + size;
  const two = kind => { const v = new kind(total); for (let i = 0; i < total; i++) v[i] = raw[p + i] | raw[p + total + i] << 8; p += 2 * total; return v; };
  s.wave = two(Uint16Array); s.model = two(Int16Array); s.pull = two(Int16Array); s.error = two(Uint16Array); s.ratio = raw.subarray(p, p + total);
  let start = 0;
  for (const g of s.galaxies) { g.start = start; start += g.n; g.label = label(name, g.id); }
  return surveys[name] = s;
}
const label = (name, id) => name === "SDSS" ? id.slice(id.indexOf("-") + 1) : name === "LEGA-C" ? id.slice(id.indexOf("-") + 1) : id.split("-")[0];

function pixels(s, g) {
  if (last.g === g) return last.v;
  const n = g.n, a = g.start, v = { w: new Float64Array(n), data: new Float64Array(n), model: new Float64Array(n), pull: new Float64Array(n), used: new Float64Array(n), mean: new Float64Array(n) };
  let w = g.w0, level = 0;
  for (let i = 0; i < n; i++) {
    const j = a + i, masked = s.pull[j] === -32768;
    w += s.wave[j]; level += s.model[j];
    v.w[i] = w / 100;
    v.pull[i] = masked ? NaN : s.pull[j] / 100;
    v.model[i] = masked ? NaN : g.lo + level * g.step;
    v.data[i] = v.model[i] + v.pull[i] * g.unit * Math.exp(s.error[j] / 400);
    v.used[i] = masked ? NaN : Math.exp(s.ratio[j] / 100);
  }
  // mean of the residual in 15 A of rest wavelength
  const step = (v.w[n - 1] - v.w[0]) / (n - 1), width = Math.max(3, Math.round(15 * (1 + g.z) / step)), half = width >> 1, need = Math.max(3, Math.floor(width / 3));
  let sum = 0, count = 0;
  const add = (i, sign) => { if (i >= 0 && i < n && !Number.isNaN(v.pull[i])) { sum += sign * v.pull[i]; count += sign; } };
  for (let i = -half; i < half; i++) add(i, 1);
  for (let i = 0; i < n; i++) { add(i + half, 1); if (i > 0) add(i - half - 1, -1); v.mean[i] = Number.isNaN(v.pull[i]) || count < need ? NaN : sum / count; }
  last.g = g;
  return last.v = v;
}

/* ---------- drawing ---------- */
const face = (size, style = "") => `${style} ${size}px Fit, "STIX Two Text", "Times New Roman", serif`;
const nice = span => { const p = 10 ** Math.floor(Math.log10(span)); return [1, 2, 5, 10].map(k => k * p).find(k => k >= span); };
const range = (a, b, step) => { const out = []; for (let v = Math.ceil(a / step - 1e-9); v * step <= b + 1e-9 * step; v++) out.push(v * step); return out; };
const plain = v => String(+v.toPrecision(6)).replace("-", "\u2212");

function boxes(W, H, fs, kind, wraps) {
  const left = 4.6 * fs, axis = 3.1 * fs, head = 4.1 * fs, side = wraps ? .8 * fs : 9.2 * fs, gap = .5 * fs;
  if (kind === "stacked") {
    const foot = wraps ? 4.9 * fs : 0, free = H - 2 * head - 2 * axis - 2 * gap - foot, x1 = W - side;
    const [a, b, c] = [.34, .2, .24].map(k => k * free), y2 = head + a + gap + b + axis + foot + head;
    return { sf: [left, head, x1, head + a], sr: [left, head + a + gap, x1, head + a + gap + b], legend: wraps ? [left, head + a + gap + b + axis + .4 * fs, x1] : [x1 + fs, head],
      pf: [left, y2, x1, y2 + c], pr: [left, y2 + c + gap, x1, H - axis] };
  }
  const free = H - head - axis - gap, split = kind === "residuals" ? .36 : .62, top = head + split * free, inner = W - 2 * left - side - fs, cut = left + .37 * inner;
  return { pf: [left, head, cut, top], pr: [left, top + gap, cut, H - axis], sf: [cut + fs + left, head, W - side, top], sr: [cut + fs + left, top + gap, W - side, H - axis], legend: [W - side + fs, head] };
}

function draw(c, W, H, s, g, kind) {
  const fs = W < 600 ? 11.5 : Math.min(15, Math.max(12.5, W / 90)), portrait = W < 700, wraps = portrait;
  const v = pixels(s, g), box = boxes(W, H, fs, kind || (portrait ? "stacked" : "side"), wraps), one = 1 + g.z, C = colour;
  c.fillStyle = C.plate; c.fillRect(0, 0, W, H);
  c.lineJoin = "round"; c.textBaseline = "alphabetic";
  const write = (t, x, y, align = "left", style = "", ink = C.ink, size = fs) => { c.font = face(size, style); c.fillStyle = ink; c.textAlign = align; c.fillText(t, x, y); return c.measureText(t).width; };
  const clip = (b, f) => { c.save(); c.beginPath(); c.rect(b[0], b[1], b[2] - b[0], b[3] - b[1]); c.clip(); f(); c.restore(); };
  const line = (x, y, ink, width) => { c.beginPath(); let on = false; for (let i = 0; i < x.length; i++) { if (Number.isNaN(y[i])) { on = false; continue; } on ? c.lineTo(x[i], y[i]) : c.moveTo(x[i], y[i]); on = true; } c.strokeStyle = ink; c.lineWidth = width; c.stroke(); };
  const tick = (x0, y0, x1, y1) => { c.beginPath(); c.moveTo(x0, y0); c.lineTo(x1, y1); c.strokeStyle = C.soft; c.lineWidth = 1; c.stroke(); };
  const frame = b => { c.strokeStyle = C.edge; c.lineWidth = 1; c.strokeRect(b[0], b[1], b[2] - b[0], b[3] - b[1]); };
  const turned = (x, y, parts) => { c.save(); c.translate(x, y); c.rotate(-Math.PI / 2); let wide = 0; for (const [t, st, k] of parts) { c.font = face(fs * (k || 1), st); wide += c.measureText(t).width; } let u = -wide / 2; for (const [t, st, k, d] of parts) u += write(t, u, (d || 0) * fs, "left", st, C.ink, fs * (k || 1)); c.restore(); };
  const flux = b => turned(b[0] - 3.75 * fs, (b[1] + b[3]) / 2, [["F", "italic"], ["\u03bd", "italic", .75, .25], [" (\u00b5Jy)", ""]]);
  const across = (b, up, ticks, at, name) => { let end = -1e9; c.font = face(fs); for (const [value, text] of ticks) { const x = at(value); if (x < b[0] - .5 || x > b[2] + .5) continue; up ? tick(x, b[1], x, b[1] - 4) : tick(x, b[3], x, b[3] + 4); const w = c.measureText(text).width; if (x - w / 2 < end + .5 * fs || x + w / 2 > W) continue; write(text, x, up ? b[1] - 7 : b[3] + 4 + fs, "center"); end = x + w / 2; }
    write(name, (b[0] + b[2]) / 2, up ? b[1] - 7 - 1.25 * fs : b[3] + 4 + 2.25 * fs, "center", "", C.soft); };
  const levels = (b, ticks, at) => { for (const [value, text] of ticks) { const y = at(value); if (y < b[1] - .5 || y > b[3] + .5) continue; tick(b[0], y, b[0] - 4, y); write(text, b[0] - 7, y + .33 * fs, "right"); } };
  const zero = (b, R) => { c.beginPath(); c.moveTo(b[0], R(0)); c.lineTo(b[2], R(0)); c.strokeStyle = C.model; c.lineWidth = 1.5; c.stroke(); };
  const residual = b => { const at = r => (b[1] + b[3]) / 2 - r / LIMIT * (b[3] - b[1]) / 2; return at; };
  const edge = (x, y, up, ink) => { const k = .32 * fs; c.beginPath(); c.moveTo(x - k, y); c.lineTo(x + k, y); c.lineTo(x, y + (up ? -1.5 : 1.5) * k); c.closePath(); c.fillStyle = ink; c.fill(); };

  /* spectrum: the rest wavelength stands still, so a feature stays in place from galaxy to galaxy */
  {
    const b = box.sf, r = box.sr, pad = .008 * (s.rest[1] - s.rest[0]), a0 = s.rest[0] - pad, a1 = s.rest[1] + pad;
    const X = rest => b[0] + (rest - a0) / (a1 - a0) * (b[2] - b[0]);
    const low = Math.min(s.spectrum[0], g.low / g.middle - .04) * g.middle, high = Math.max(s.spectrum[1], g.high / g.middle * 1.04) * g.middle;
    const Y = f => b[3] - (f - low) / (high - low) * (b[3] - b[1]), R = residual(r);
    for (const q of [b, r]) clip(q, () => { for (const [, ink, x0, x1] of s.features) { c.globalAlpha = .13; c.fillStyle = ink; c.fillRect(X(x0), q[1], X(x1) - X(x0), q[3] - q[1]); c.globalAlpha = 1; } });
    clip(b, () => { for (const [, ink, x0, x1] of s.features) { c.fillStyle = ink; c.fillRect(X(x0), b[1], X(x1) - X(x0), 4); } });
    const x = v.w.map(w => X(w / one)), clamp = p => p > LIMIT ? LIMIT : p < -LIMIT ? -LIMIT : p;
    clip(b, () => { line(x, v.data.map(Y), C.data, .8); line(x, v.model.map(Y), C.model, 1.5); });
    clip(r, () => {
      c.fillStyle = C.band; c.beginPath();
      for (let i = 0; i < x.length;) { if (Number.isNaN(v.used[i])) { i++; continue; } let j = i; while (j < x.length && !Number.isNaN(v.used[j])) j++;
        c.moveTo(x[i], R(2 * v.used[i])); for (let k = i; k < j; k++) c.lineTo(x[k], R(2 * v.used[k])); for (let k = j - 1; k >= i; k--) c.lineTo(x[k], R(-2 * v.used[k])); c.closePath(); i = j; }
      c.fill();
      line(x, v.pull.map(p => R(clamp(p))), C.pixel, .7);
    });
    zero(r, R);
    clip(r, () => line(x, v.mean.map(p => R(clamp(p))), C.ink, 2));
    for (let i = 0; i < x.length; i++) if (Math.abs(v.pull[i]) > LIMIT) edge(x[i], v.pull[i] > 0 ? r[1] + .5 * fs : r[3] - .5 * fs, v.pull[i] > 0, C.ink);
    frame(b); frame(r);
    const wide = (b[2] - b[0]) / (4.2 * fs), rs = nice((a1 - a0) / wide), os = nice((a1 - a0) * one / wide);
    across(b, true, range(a0, a1, rs).map(t => [t, plain(t)]), X, "Rest-frame vacuum wavelength (\u00c5)");
    across(r, false, range(a0 * one, a1 * one, os).map(t => [t, plain(t)]), t => X(t / one), "Observed vacuum wavelength (\u00c5)");
    levels(b, range(low, high, nice((high - low) / Math.max(3, (b[3] - b[1]) / (3 * fs)))).map(t => [t, plain(t)]), Y);
    levels(r, (r[3] - r[1] < 7 * fs ? [-4, 0, 4] : [-4, -2, 0, 2, 4]).map(t => [t, plain(t)]), R);
    const named = write("Spectrum", b[0], b[1] - 7 - 2.35 * fs, "left", "600");
    if (s.mixed) write("Polynomial order " + g.poly, b[0] + named + fs, b[1] - 7 - 2.35 * fs);
    write("\u03c7\u00b2/N " + g.chi[1].toFixed(2), b[2], b[1] - 7 - 2.35 * fs, "right");
    flux(b); turned(r[0] - 3.75 * fs, (r[1] + r[3]) / 2, [["Residual (", ""], ["\u03c3", "italic"], [")", ""]]);
  }

  /* photometry: the observed wavelength stands still, because the filters do */
  {
    const b = box.pf, r = box.pr, l0 = Math.log(s.band_range[0]) - .13, l1 = Math.log(s.band_range[1]) + .13;
    const X = w => b[0] + (Math.log(w) - l0) / (l1 - l0) * (b[2] - b[0]), R = residual(r), big = Math.max(...g.m, ...g.f), small = Math.min(...g.m, ...g.f.filter(f => f > 0));
    const room = .9 * fs / (b[3] - b[1]) * (s.decades + .3), top = Math.log10(big) + room, low = Math.min(top - s.decades - 2 * room, Math.log10(small) - room), Y = f => b[3] - (Math.log10(f) - low) / (top - low) * (b[3] - b[1]);
    const dot = .27 * fs, pull = g.f.map((f, i) => (f - g.m[i]) / g.e[i]);
    c.fillStyle = C.band; c.fillRect(r[0], R(2), r[2] - r[0], R(-2) - R(2)); zero(r, R);
    clip(b, () => g.x.forEach((w, i) => {
      const x = X(w), f = g.f[i], e = g.e[i], k = .42 * fs;
      c.strokeStyle = C.model; c.lineWidth = 1.5; c.strokeRect(x - k, Y(g.m[i]) - k, 2 * k, 2 * k);
      c.strokeStyle = C.ink; c.lineWidth = 1.2; c.beginPath();
      if (f + e > 0) { const y0 = Math.max(b[1], Y(f + e)), y1 = f - e > 0 ? Y(f - e) : b[3]; c.moveTo(x, y0); c.lineTo(x, y1); c.moveTo(x - dot, y0); c.lineTo(x + dot, y0); if (f - e > 0) { c.moveTo(x - dot, y1); c.lineTo(x + dot, y1); } }
      c.stroke();
      if (f > 0) { c.beginPath(); c.arc(x, Y(f), dot, 0, 7); c.fillStyle = g.used[i] ? C.ink : C.plate; c.fill(); c.stroke(); } else edge(x, b[3] - .5 * fs, false, C.ink);
    }));
    const placed = [], far = [], stems = [];
    pull.map((p, i) => [Math.abs(p), i]).sort((p, q) => q[0] - p[0]).forEach(([size, i]) => {
      const p = pull[i], x = X(g.x[i]), y = R(Math.max(-LIMIT, Math.min(LIMIT, p))), off = size > LIMIT;
      c.beginPath(); c.moveTo(x, R(0)); c.lineTo(x, y); c.strokeStyle = C.ink; c.lineWidth = 1; c.stroke();
      if (off) edge(x, p > 0 ? r[1] + .5 * fs : r[3] - .5 * fs, p > 0, C.ink);
      else { c.beginPath(); c.arc(x, y, dot, 0, 7); c.fillStyle = g.used[i] ? C.ink : C.plate; c.fill(); c.stroke(); }
      stems.push([x, y, p]);
      if (size > 2) far.push([x, y, p, g.bands[i] + (off ? (p > 0 ? " +" : " ") + plain(Math.round(p)) : "")]);
    });
    for (const [x, y, p, t] of far) {  // name the worst band, and the others beyond 2 sigma where the name covers no stem
      c.font = face(.92 * fs);
      const w = c.measureText(t).width, h = Math.min(r[3] - .3 * fs, Math.max(r[1] + .9 * fs, y + (p > 0 ? .1 : .6) * fs));
      const crossed = u => stems.filter(q => q[0] > u - 4 && q[0] < u + w + 4 && q[2] * p > 0 && Math.abs(q[1] - R(0)) > Math.abs(h - R(0)) - fs).length;
      const free = [x + .5 * fs, x - .5 * fs - w].filter(u => u > r[0] && u + w < r[2] && !placed.some(q => u < q[1] + 3 && u + w > q[0] - 3 && Math.abs(h - q[2]) < fs)).sort((a, b) => crossed(a) - crossed(b));
      if (!free.length || (placed.length && crossed(free[0]))) continue;
      placed.push([free[0], free[0] + w, h]); write(t, free[0], h, "left", "", C.ink, .92 * fs);
    }
    frame(b); frame(r);
    const steps = [.1, .2, .3, .5, 1, 2, 3, 5].map(t => [t, plain(t)]);
    across(b, true, steps, t => X(t * 1e4 * one), "Rest-frame wavelength (\u00b5m)");
    across(r, false, steps, t => X(t * 1e4), "Observed wavelength (\u00b5m)");
    const powers = []; for (let p = Math.floor(low); p <= top; p++) for (const k of top - low < 2.6 ? [1, 3] : [1]) powers.push([k * 10 ** p, plain(k * 10 ** p)]);
    levels(b, powers, Y); levels(r, (r[3] - r[1] < 7 * fs ? [-4, 0, 4] : [-4, -2, 0, 2, 4]).map(t => [t, plain(t)]), R);
    write("Photometry", b[0], b[1] - 7 - 2.35 * fs, "left", "600");
    write("\u03c7\u00b2/N " + g.chi[0].toFixed(2), b[2], b[1] - 7 - 2.35 * fs, "right");
    flux(b); turned(r[0] - 3.75 * fs, (r[1] + r[3]) / 2, [["Residual (", ""], ["\u03c3", "italic"], [")", ""]]);
  }

  /* legend */
  const tidy = t => t.replace(/\$/g, "").replace("\\epsilon", "\u03b5").replace("\\delta", "\u03b4").replace("\\gamma", "\u03b3").replace("\\beta", "\u03b2");
  const items = [["Data", C.data, 2], ["Model", C.model, 2.5], ["15 \u00c5 mean", C.ink, 3], ["2\u03c3 in the fit", C.band, 9], ...s.features.map(([t, ink]) => [tidy(t), ink, 9])];
  let x = box.legend[0], y = box.legend[1] + (wraps ? .8 * fs : .6 * fs);
  items.forEach(([t, ink, thick], i) => {
    c.font = face(fs); const w = 1.7 * fs + c.measureText(t).width;
    if (wraps && x + w > box.legend[2]) { x = box.legend[0]; y += 1.35 * fs; }
    if (!wraps && i === 4) y += .8 * fs;
    c.globalAlpha = i > 3 ? .75 : 1; c.fillStyle = ink; c.fillRect(x, y - .32 * fs - thick / 2 + .5, 1.2 * fs, thick); c.globalAlpha = 1;
    write(t, x + 1.6 * fs, y);
    wraps ? x += w + .7 * fs : y += Math.min(1.5 * fs, (H - box.legend[1] - 1.6 * fs) / items.length);
  });
}

/* ---------- viewer ---------- */
const now = () => survey.galaxies[order[at]];
function paint() {
  const g = now(), plate = canvas.parentElement, W = plate.clientWidth, H = plate.clientHeight, dpr = Math.min(3, devicePixelRatio || 1);
  if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) { canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr); }
  const c = canvas.getContext("2d"); c.setTransform(dpr, 0, 0, dpr, 0, 0);
  draw(c, W, H, survey, g, layout);
  $("id").textContent = g.label; $("id").title = g.id; $("z").textContent = g.z.toFixed(3); $("sn").textContent = g.sn.toFixed(0);
  $("bar").value = at; $("count").textContent = `${at + 1} of ${order.length}`;
  if (!$("note").hidden) $("note").textContent = g.note ? `Photometry ${g.note[0] === "yes" ? "fits" : "misses"}, spectrum ${g.note[1] === "yes" ? "fits" : "misses"}: ${g.note[2]}` : "No note for this galaxy.";
  if (!playing) canvas.setAttribute("aria-label", `Spectrum and photometry of ${g.label} with the model, redshift ${g.z.toFixed(3)}`);
}
function go(i) { at = Math.max(0, Math.min(order.length - 1, i)); paint(); }
let clock = 0, due = 0;
function tickOn(t) {
  if (!playing) return;
  const wait = 1000 / +$("speed").value;
  if (!due) due = t + wait;
  if (t >= due) { due = Math.max(due + wait, t); if (at + 1 >= order.length) return play(false); go(at + 1); }
  clock = requestAnimationFrame(tickOn);
}
function play(on) {
  playing = on; cancelAnimationFrame(clock); due = 0;
  $("icon").setAttribute("d", on ? "M3 2h4.5v14H3zM10.500 2H15v14h-4.500z" : "M4 1.500v15L16 9z"); $("toggle").setAttribute("aria-label", on ? "Pause" : "Play");
  if (on) { if (at + 1 >= order.length) go(0); clock = requestAnimationFrame(tickOn); } else paint();
}
function step(d) { if (playing) play(false); go(at + d); }
function arrange(keep) {
  const by = $("order").value, all = survey.galaxies, g = keep;
  order = all.map((_, i) => i); if (by !== "z") order.sort((a, b) => all[b].chi[by] - all[a].chi[by]);
  at = g ? order.indexOf(all.indexOf(g)) : 0;
}
async function choose(name) {
  play_stop(); survey = await load(name);
  for (const b of document.querySelectorAll(".surveys button")) b.setAttribute("aria-pressed", b.dataset.name === name);
  $("names").replaceChildren(...survey.galaxies.map(g => new Option(g.label)));
  arrange(survey.seen); $("bar").max = order.length - 1; $("find").value = ""; paint();
}
function play_stop() { if (playing) play(false); if (survey) survey.seen = now(); }
function find() {
  const q = $("find").value.trim().toLowerCase(), all = survey.galaxies; if (!q) return;
  const hit = [g => g.label.toLowerCase() === q, g => g.id.toLowerCase() === q, g => g.id.toLowerCase().includes(q)].map(f => all.findIndex(f)).find(i => i >= 0);
  $("find").setCustomValidity(hit === undefined ? `No galaxy in ${survey.name} has this name.` : "");
  if (hit === undefined) return void $("find").reportValidity();
  if (playing) play(false); go(order.indexOf(hit)); $("find").value = ""; $("find").blur();
}
function ink() { const st = getComputedStyle(document.documentElement); for (const k of ["plate", "ink", "soft", "data", "pixel", "model", "band", "edge"]) colour[k] = st.getPropertyValue("--" + k).trim(); }

$("toggle").onclick = () => play(!playing); canvas.parentElement.onclick = () => play(!playing);
$("back").onclick = () => step(-1); $("next").onclick = () => step(1);
$("bar").oninput = e => { if (playing) play(false); go(+e.target.value); };
$("order").onchange = e => { if (playing) play(false); arrange(); paint(); e.target.blur(); };
$("speed").onchange = e => { due = 0; e.target.blur(); };
$("find").oninput = e => { e.target.setCustomValidity(""); if (survey.galaxies.some(g => g.label === e.target.value) && !(e.inputType || "").startsWith("insertText")) find(); };
$("find").onkeydown = e => { if (e.key === "Enter") find(); };
$("notes").onclick = () => { const on = $("note").hidden; $("note").hidden = !on; $("notes").textContent = on ? "Hide notes" : "Show notes"; $("notes").setAttribute("aria-expanded", on); paint(); };
addEventListener("keydown", e => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.target.id === "find" || e.target.tagName === "SELECT") return;
  if (e.key === " ") { e.preventDefault(); if (!e.repeat) play(!playing); }
  else if (e.key === "ArrowRight" || e.key === "ArrowLeft") { e.preventDefault(); step(e.key === "ArrowRight" ? 1 : -1); }
});
addEventListener("keyup", e => { if (e.key === " " && e.target.tagName === "BUTTON") e.preventDefault(); });
new ResizeObserver(() => survey && paint()).observe(canvas.parentElement);
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => { ink(); paint(); });

async function film(name) {
  const s = await load(name), W = 1280, H = 720, head = 40; canvas.width = 1920; canvas.height = 1080;
  const c = canvas.getContext("2d");
  for (let i = 0; i < s.galaxies.length; i++) {
    const g = s.galaxies[i]; c.setTransform(1.5, 0, 0, 1.5, 0, 1.5 * head); draw(c, W, H - head, s, g, "");
    c.setTransform(1.5, 0, 0, 1.5, 0, 0); c.fillStyle = colour.plate; c.fillRect(0, 0, W, head); c.fillStyle = colour.ink; c.textAlign = "left";
    c.font = face(22, "600"); c.fillText(g.label, 55, 28); let x = 75 + c.measureText(g.label).width;
    c.font = face(17, "italic"); c.fillText("z", x, 28); c.font = face(17); c.fillText(`${g.z.toFixed(3)}     S/N ${g.sn.toFixed(0)}`, x + 13, 28);
    c.textAlign = "right"; c.fillText(`${name} ${i + 1} of ${s.galaxies.length}`, W - 18, 28);
    await fetch("/frame", { method: "POST", body: await new Promise(r => canvas.toBlob(r, "image/png")) });
  }
  await fetch("/done", { method: "POST", body: "x" });
}
(async () => {
  ink(); await Promise.all(["17px Fit", "italic 17px Fit", "600 17px Fit"].map(f => document.fonts.load(f, "z\u03bd"))).catch(() => {});
  const names = [...document.querySelectorAll(".pack")].map(p => p.dataset.name), [first, n, kind] = decodeURIComponent(location.hash.slice(1)).split("/");
  if (location.search === "?video") return film(first);
  for (const name of names) { const b = document.createElement("button"); b.dataset.name = name; b.textContent = name; b.onclick = () => choose(name); document.querySelector(".surveys").append(b); }
  layout = kind || ""; await choose(names.includes(first) ? first : names[0]); if (n) go(n - 1);
})();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("surveys", nargs="*", metavar="SURVEY", help=f"surveys to read again: {', '.join(SURVEYS)} (default all)")
    ap.add_argument("--also", nargs="+", default=[], help="more run folders of the one survey named")
    ap.add_argument("--video", action="store_true", help="write one MP4 per survey named")
    ap.add_argument("--page-only", action="store_true", help="use the packs as they are")
    ap.add_argument("--out", type=Path, default=RESULTS / "fit-viewer-2026-12-26")
    a = ap.parse_args()
    chosen = a.surveys or list(SURVEYS)
    if set(chosen) - set(SURVEYS) or (a.also and len(a.surveys) != 1):
        ap.error(f"name surveys from {', '.join(SURVEYS)}, and exactly one with --also")
    if not a.page_only:
        for s in chosen:
            pack(s, a.also, a.out)
    page(a.out)
    if a.video:
        for s in chosen:
            video(a.out, s)
