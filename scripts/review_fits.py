"""Pictures and number tables for looking at every fit of a survey by eye. Reads stored fits; evaluates no model.

    ceridwen/.venv/bin/python scripts/review_fits.py RUN [RUN ...] --name DESI --out results/desi-review [--arm ARM]
        [--compare RUN [RUN ...] --compare-arm ARM]

RUN is any folder that holds fits. A galaxy found in two runs is taken from the run given last. --compare draws a second
fit of the same galaxy (same folder name, or else same last part of it) in blue. Written to --out:
    galaxies.csv   one row per galaxy: ages, parameters, chi2, worst band, velocity offset, and the number rules it breaks
    bands.csv      one row per galaxy and band: fluxes in microjansky, residual in sigma and in per cent
    spectra.npz    residual of each galaxy in 5 A bins, rest and observed frame, in per cent and in sigma
    sheets/        NAME-001.png ..., six galaxies each, in order of redshift; sheets.csv says who is where
    notes.csv      to fill in by eye, one row per galaxy (an existing file is kept)
"""
import argparse
import json
import re
import sys
import warnings
from multiprocessing import Pool
from pathlib import Path

import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.cosmology import Planck18
from scipy.signal import find_peaks
from scipy.stats import gaussian_kde

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT), str(ROOT / "external/sedpy_jax")]
import spectral_figures as sf  # noqa: E402
from per_galaxy_diagnostics import load_galaxy  # noqa: E402

warnings.filterwarnings("ignore")
MICROJANSKY_PHOT, MICROJANSKY_SPEC = 3.631e9, 1e29  # maggies; erg/s/cm2/Hz
BIN = 5.0  # Angstrom, stacked residuals
REST, OBSERVED = np.arange(3400, 7300, BIN), np.arange(3600, 25000, BIN)
LABELS = {"logzsol": "[Fe/H]", "afe": "[alpha/Fe]", "cfe": "[C/Fe]", "nfe": "[N/Fe]", "diffuse_tau_noll": "tau_V", "diffuse_delta": "dust slope",
          "diffuse_Ebump": "UV bump", "dust_ratio": "young-star dust ratio", "sigma_smooth": "velocity dispersion",
          "zh_beta_unit": "metallicity history slope", "logmass": "log mass", "log_f_calib": "error floor"}
MAIN = ("logzsol", "afe", "cfe", "nfe", "diffuse_tau_noll")


def short(band):
    """subaru_suprimecam_ia427 -> ia427, vista_vircam_Ks -> Ks, sdss_u0 -> u."""
    if band.startswith("cfht"):
        return "CFHT u" + ("*" if "us" in band else "")
    if band.startswith("spitzer"):
        return "IRAC" + band[-1]
    name = band.split("_")[-1]
    prefix = {"hsc": "HSC ", "acs": "", "wfc3": "", "jwst": ""}.get(band.split("_")[0], "")
    return prefix + (re.sub(r"0$", "", name) if band.startswith("sdss") else name.upper() if name[0] in "wf" else name)


def bounds(text):
    if text.startswith("{"):
        d = json.loads(text)
        return d.get("low"), d.get("high")
    d = dict(re.findall(r"(\w+)=([-\d.e]+)", text))
    lo, hi = d.get("mini", d.get("low")), d.get("maxi", d.get("high"))
    return (float(lo) if lo else None, float(hi) if hi else None)


def finite(g):
    return all(np.isfinite(q[k][q["mask"].astype(bool)]).all() for q in (g.derived_phot, g.derived_spec)
               for k in ("posterior_q16", "posterior_q50", "posterior_q84"))


def velocity_offset(wave, data, model, sigma):
    """Shift (km/s) of the data against the model from the slope of the model, and its error. A wrong redshift shows here."""
    slope = np.gradient(model, np.log(wave))
    ok = np.isfinite(slope) & np.isfinite(data) & np.isfinite(sigma)
    norm = (slope[ok] ** 2 / sigma[ok] ** 2).sum()
    return -299792.458 * ((data - model)[ok] * slope[ok] / sigma[ok] ** 2).sum() / norm, 299792.458 / np.sqrt(norm)


def measure(folder):
    """Row of galaxies.csv, rows of bands.csv and the binned spectrum residuals of one fit."""
    g = load_galaxy(folder)
    w = np.exp(g.log_weights - g.log_weights.max())
    w /= w.sum()
    pick = np.random.default_rng(1).choice(len(w), 4000, p=w)
    r = dict(target=g.target, folder=str(folder), z=g.z, sn=g.catalogue_sn, sigma_catalogue=g.sigma_star_kms, finite=finite(g))
    for k, v in g.samples.items():
        if k == "logsfr_ratios":
            continue
        x = v.reshape(len(w), -1)[:, 0][pick]
        r[k + "_q16"], r[k], r[k + "_q84"] = np.quantile(x, [.16, .5, .84])
        lo, hi = bounds(g.prior_text[k]) if k in g.prior_text else (None, None)
        if lo is not None and hi is not None:
            d = .05 * (hi - lo)
            r |= {k + "_lo": lo, k + "_hi": hi, k + "_edgelo": (x < lo + d).mean(), k + "_edgehi": (x > hi - d).mean()}
    edges, widths = g.sfh_edges_gyr, np.diff(g.sfh_edges_gyr)
    ratios = g.samples["logsfr_ratios"].reshape(len(w), -1)[pick]
    share = 10 ** -np.concatenate([np.zeros((len(ratios), 1)), np.cumsum(ratios, 1)], 1) * widths
    share /= share.sum(1, keepdims=True)
    age = share @ ((edges[1:] + edges[:-1]) / 2)
    r["age_q16"], r["age"], r["age_q84"] = np.quantile(age, [.16, .5, .84])
    kde, s = gaussian_kde(age), np.linspace(age.min(), age.max(), 200)
    r["age_peaks"] = len(find_peaks(kde(s) / kde(s).max(), height=.25, prominence=.12)[0])
    for t in (.1, 1, 2):
        r[f"share_{t}gyr"] = np.median(share @ np.clip((t - edges[:-1]) / widths, 0, 1))
    r["share_oldest"], r["universe"] = np.median(share[:, -1]), Planck18.age(g.z).value
    d, names = g.derived_phot, g.phot["filters"]
    used = d["mask"].astype(bool)
    bands = pd.DataFrame(dict(target=g.target, z=g.z, band=names, used=used, rest=d["wavelength"] / (1 + g.z), flux=d["observed"] * MICROJANSKY_PHOT,
                              error=d["uncertainty"] * MICROJANSKY_PHOT, model=d["posterior_q50"] * MICROJANSKY_PHOT,
                              model_q16=d["posterior_q16"] * MICROJANSKY_PHOT, model_q84=d["posterior_q84"] * MICROJANSKY_PHOT))
    bands["sigma"], bands["percent"] = (bands.flux - bands.model) / bands.error, 100 * (bands.flux / bands.model - 1)
    b = bands[used]
    worst = b.loc[b.sigma.abs().idxmax()] if b.sigma.notna().any() else b.iloc[0]
    r |= dict(bands=len(b), phot_chi2=(b.sigma ** 2).sum(min_count=1) / len(b), worst_band=short(worst.band), worst_sigma=worst.sigma, worst_percent=worst.percent)
    d, wave = g.derived_spec, g.spec["wavelength"]
    m = d["mask"].astype(bool)
    rest, pull = wave / (1 + g.z), d["pull"]
    keep = np.where(m, 1.0, np.nan)
    percent, noise = 100 * (d["observed"] / d["posterior_q50"] - 1), 100 * d["uncertainty"] / d["posterior_q50"]
    offset = velocity_offset(wave, d["observed"] * keep, d["posterior_q50"] * keep, d["effective_uncertainty"])
    group = ((rest[m] - rest[m].min()) // 15).astype(int)
    count = np.bincount(group)
    enough = min(9, np.ceil(7.5 / np.median(np.diff(rest))))  # half of the pixels of a full window, 9 at most
    wide = np.where(count >= enough, np.bincount(group, pull[m]) / np.sqrt(np.maximum(count, 1)), 0)  # sigma of the mean pull in 15 A
    r |= dict(pixels=m.sum(), rest_first=rest[m].min(), rest_last=rest[m].max(), spec_chi2=np.mean(pull[m] ** 2), beyond_4sigma=(abs(pull[m]) > 4).sum(),
              spec_chi2_own_errors=np.mean(((d["observed"] - d["posterior_q50"]) / d["uncertainty"])[m] ** 2), widest_pull=wide[np.argmax(abs(wide))],
              widest_rest=rest[m].min() + 15 * np.argmax(abs(wide)) + 7.5, velocity_offset=offset[0], velocity_offset_error=offset[1])
    binned = []
    for grid, x in ((REST, rest[m]), (OBSERVED, wave[m])):
        cell = np.digitize(x, grid) - 1
        n = np.bincount(cell, minlength=len(grid)).astype(float)[:len(grid)]
        n[n == 0] = np.nan
        binned += [np.bincount(cell, y, minlength=len(grid))[:len(grid)] / n for y in (percent[m], pull[m])]
    r["noise_percent"] = np.nanmedian(noise[m])
    return r, bands, binned


def rules(r):
    """Number rules of the LEGA-C review of 22 December 2026: (kind, measured value)."""
    out = []
    if not r.finite:
        out.append(("failed fit", "predicted fluxes are NaN"))
    for k, name in LABELS.items():
        for end, word in (("lo", "lower"), ("hi", "upper")):
            v = r.get(f"{k}_edge{end}", 0)
            if v > .2:
                out.append(("abundance or dust amount at prior edge" if k in MAIN else "other parameter at prior edge",
                            f"{name}: {100 * v:.0f}% of posterior in the {word} 5% of the prior"))
    if r.age_peaks >= 2:
        out.append(("two peaks", "two separate peaks in age"))
    if r["share_1gyr"] >= .1 or r["share_2gyr"] >= .25:
        out.append(("young stars", f"{100 * r['share_1gyr']:.0f}% of mass formed in last 1 Gyr, {100 * r['share_2gyr']:.0f}% in last 2 Gyr"))
    if r.share_oldest >= .5:
        out.append(("age at grid end", f"{100 * r.share_oldest:.0f}% of mass in the oldest bin"))
    if r.logzsol_q84 < -.55:
        out.append(("low [Fe/H]", f"[Fe/H] {r.logzsol:.2f}"))
    if r.afe < -.10 or r.afe > .58:
        out.append(("odd [alpha/Fe]", f"[alpha/Fe] {r.afe:.2f}"))
    if r.diffuse_tau_noll_q16 > .69:
        out.append(("high dust", f"tau_V {r.diffuse_tau_noll:.2f}"))
    off = (r.sigma_smooth - r.sigma_catalogue) / ((r.sigma_smooth_hi - r.sigma_smooth_lo) / 6)
    if abs(off) >= 2:
        out.append(("dispersion off", f"{r.sigma_smooth:.0f} against {r.sigma_catalogue:.0f} km/s ({off:+.1f} catalogue errors)"))
    if r.phot_chi2 >= 3 or abs(r.worst_sigma) >= 4:
        out.append(("poor photometry fit", f"chi2/N {r.phot_chi2:.1f}, worst band {r.worst_band} {r.worst_sigma:+.1f} sigma"))
    floor = 100 * np.exp(r.log_f_calib)
    if r.spec_chi2 >= 1.5 or floor >= 9 or r.beyond_4sigma >= 5:
        out.append(("poor spectrum fit", f"chi2/N {r.spec_chi2:.2f}, error floor {floor:.1f}%, {r.beyond_4sigma:.0f} pixels beyond 4 sigma"))
    return out


def history(g):
    """16, 50 and 84 % of the star formation rate per formed mass, 1/Gyr."""
    share = g.mass_fraction_draws / g.mass_fraction_draws.sum(1, keepdims=True)
    return np.quantile(share / np.diff(g.sfh_edges_gyr), [.16, .5, .84], 0)


def smooth(y, mask, width):
    s = pd.Series(np.where(mask, y, np.nan))
    return np.where(mask, s.rolling(width, center=True, min_periods=max(3, width // 3)).mean(), np.nan)


def row(fig, cell, g, other, number):
    """One galaxy: photometry, spectrum, star formation history. ``other`` is a second fit of it, or None."""
    grid = cell.subgridspec(2, 3, width_ratios=[1.0, 1.75, .34], height_ratios=[1.5, 1], hspace=.05, wspace=.13)
    a, ar = (fig.add_subplot(grid[i, 0]) for i in (0, 1))
    b, br = (fig.add_subplot(grid[i, 1]) for i in (0, 1))
    fits = [(g, "tab:red", "k", 0)] + ([(other, "tab:blue", "tab:blue", .22)] if other else [])
    wave = {f: x for q, *_ in fits for f, x in zip(q.phot["filters"], q.derived_phot["wavelength"])}
    order = sorted(wave, key=wave.get)
    flux = []
    for q, colour, ink, shift in fits:
        d, used = q.derived_phot, q.derived_phot["mask"].astype(bool)
        x = np.array([order.index(f) for f in q.phot["filters"]]) + shift
        y, e, m = (d[k] * MICROJANSKY_PHOT for k in ("observed", "uncertainty", "posterior_q50"))
        flux += [*y[y > 0], *m[m > 0]]
        a.errorbar(x[used], y[used], e[used], fmt="o", ms=3.5, color=ink, capsize=2, lw=1, zorder=3)
        a.plot(x[~used], y[~used], "o", ms=3.5, mfc="none", color=ink, zorder=3)
        a.plot(x, m, "s", ms=6.5, mfc="none", mec=colour, mew=1.2, zorder=2)
        pull = (y - m) / e
        ar.vlines(x, 0, np.clip(pull, -5.6, 5.6), color=colour, lw=.8)
        for pick, face in ((used, colour), (~used, "none")):
            ar.plot(x[pick], np.clip(pull, -5.6, 5.6)[pick], "o", ms=4, mfc=face, mec=colour)
        for i in np.flatnonzero(abs(pull) > 5.6):
            ar.text(x[i], np.sign(pull[i]) * 4.6, f" {pull[i]:+.0f}", fontsize=7, color=colour, va="center")
    a.set(yscale="log", ylim=(max(min(flux) * .6, max(flux) * 1e-5), max(flux) * 1.8), ylabel=r"$F_\nu$ [$\mu$Jy]", xlim=(-.6, len(order) - .3))
    a.tick_params(labelbottom=False)
    a.set_title(f"{number}.  {g.target}", loc="left", fontsize=10, fontweight="bold", pad=4)
    ar.set(ylim=(-6, 6), yticks=[-4, -2, 0, 2, 4], ylabel=r"residual [$\sigma$]", xticks=range(len(order)), xlim=a.get_xlim())
    ar.set_xticklabels([f"{short(f)} {wave[f] / (1 + g.z) / 1e4:.2f}" for f in order], rotation=90, fontsize=7.5)
    ar.xaxis.set_tick_params(top=False)
    for level in (-2, 0, 2):
        ar.axhline(level, color="0.6", lw=.6, ls="-" if level == 0 else ":")

    d, m, lam = g.derived_spec, g.derived_spec["mask"].astype(bool), g.spec["wavelength"]
    lo, hi = lam[m].min() - 10, lam[m].max() + 10
    k = (lam > lo) & (lam < hi)
    line = lambda y: np.where(m, y, np.nan)[k] * MICROJANSKY_SPEC  # noqa: E731
    b.plot(lam[k], line(d["observed"]), color="0.35", lw=.5)
    b.plot(lam[k], line(d["posterior_q50"]), color="tab:red", lw=.9)
    seen = line(d["observed"])
    if np.isfinite(seen).any():
        q = np.nanpercentile(seen, [.3, 99.7])
        b.set_ylim(q[0] - .12 * np.ptp(q), q[1] + .12 * np.ptp(q))
    b.set(xlim=(lo, hi))
    b.tick_params(labelbottom=False)
    width = max(3, int(round(15 * (1 + g.z) / np.median(np.diff(lam[k])))))  # 15 A rest
    br.plot(lam[k], np.where(m, d["pull"], np.nan)[k], color="0.72", lw=.4)
    br.plot(lam[k], smooth(d["pull"], m, width)[k], color="k", lw=1.1)
    if other:
        q = other.derived_spec
        near, mq = other.spec["wavelength"], q["mask"].astype(bool)
        br.plot(near, smooth(q["pull"], mq, width), color="tab:blue", lw=.8)
    br.set(ylim=(-5, 5), yticks=[-4, -2, 0, 2, 4], xlim=(lo, hi))
    for level in (-2, 0, 2):
        br.axhline(level, color="0.6", lw=.6, ls="-" if level == 0 else ":")
    sf.mark_absorption_features(b, g.z, show_labels=False)
    sf.mark_absorption_features(br, g.z, show_labels=False)
    top = b.secondary_xaxis("top", functions=(lambda x: x / (1 + g.z), lambda x: x * (1 + g.z)))
    b.tick_params(axis="x", which="both", top=False)
    top.tick_params(pad=1)
    b.text(1, 1.13, f"z {g.z:.3f}   S/N {g.catalogue_sn:.0f}", transform=b.transAxes, ha="right", fontsize=9)

    h = fig.add_subplot(grid[0, 2])
    for q, colour, *_ in fits:
        low, mid, high = history(q)
        h.stairs(high, q.sfh_edges_gyr, baseline=low, fill=True, color=colour, alpha=.2)
        h.stairs(mid, q.sfh_edges_gyr, color=colour, lw=1)
    h.axvline(Planck18.age(g.z).value, color="k", lw=.8, ls=":")
    h.set(yscale="log", ylim=(1e-4, 10), xlim=(0, g.sfh_edges_gyr[-1]), xticks=[0, 5, 10, 15])
    h.tick_params(labelsize=7, pad=2)
    h.set_title("SFR per mass [1/Gyr]", fontsize=7.5, pad=3)
    h.set_xlabel("lookback [Gyr]", fontsize=7.5, labelpad=1)
    h.text(0, -.62, "\n".join(f"age {np.median(q.mass_weighted_age_draws):.1f} Gyr" for q, *_ in fits), transform=h.transAxes, fontsize=8, va="top")


def sheet(job):
    path, members, start = job
    mpl.rcParams.update(sf.FIT_FIGURE_RCPARAMS)
    fig = plt.figure(figsize=(20, 3.35 * len(members) + .1))
    grid = fig.add_gridspec(len(members), 1, hspace=.42, left=.035, right=.995, top=1 - .4 / (3.35 * len(members)), bottom=.6 / (3.35 * len(members)))
    for i, (folder, compare) in enumerate(members):
        row(fig, grid[i], load_galaxy(folder), load_galaxy(compare) if compare else None, start + i)
    fig.savefig(path, dpi=100)
    plt.close(fig)


def find(runs, arm):
    """Fit folders by galaxy; a later run replaces an earlier one."""
    found = {}
    for run in runs:
        for p in sorted(Path(run).rglob("ceridwen_derived_outputs.h5")):
            if (arm is None or p.parts[-3] == arm) and (p.parent / "ceridwen_result.h5").exists():
                found[p.parent.name] = p.parent
    return found


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--name", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--arm")
    ap.add_argument("--compare", nargs="+", type=Path, default=[])
    ap.add_argument("--compare-arm")
    ap.add_argument("--only", type=Path, help="text file with the galaxies to draw, one per line")
    ap.add_argument("--per-sheet", type=int, default=6)
    ap.add_argument("--processes", type=int, default=2)
    a = ap.parse_args()
    fits = find(a.runs, a.arm)
    same = find(a.compare, a.compare_arm)  # the whole name first: the last part of an SDSS name is only the fibre number
    other = {k.split("-")[-1]: v for k, v in same.items()} | same
    (a.out / "sheets").mkdir(parents=True, exist_ok=True)
    with Pool(a.processes) as pool:
        rows, bands, binned = zip(*pool.imap(measure, fits.values(), chunksize=4))
        table = pd.DataFrame(rows)
        order = np.argsort(table.z.values, kind="stable")
        table = table.iloc[order].reset_index(drop=True)
        broken = [rules(r) for _, r in table.iterrows()]
        table["rules"] = ["; ".join(dict.fromkeys(k for k, _ in o)) for o in broken]
        table["measured"] = ["; ".join(v for _, v in o) for o in broken]
        table.round(4).to_csv(a.out / "galaxies.csv", index=False)
        pd.concat(bands).round(5).to_csv(a.out / "bands.csv", index=False)
        arrays = [np.array([binned[i][j] for i in order], dtype=np.float32) for j in range(4)]
        np.savez_compressed(a.out / "spectra.npz", target=table.target.values.astype(str), z=table.z, rest=REST, observed=OBSERVED,
                            rest_percent=arrays[0], rest_sigma=arrays[1], observed_percent=arrays[2], observed_sigma=arrays[3])
        only = a.only.read_text().split() if a.only else []
        drawn = table[table.target.isin(only) | table.target.str.split("-").str[-1].isin(only)] if a.only else table
        jobs, where = [], []
        for n, start in enumerate(range(0, len(drawn), a.per_sheet), 1):
            part = drawn.iloc[start:start + a.per_sheet]
            path = a.out / "sheets" / f"{a.name}-{n:03d}.png"
            jobs.append((path, [(Path(f), other.get(t, other.get(t.split("-")[-1]))) for f, t in zip(part.folder, part.target)], start + 1))
            where += [(path.name, start + 1 + i, t) for i, t in enumerate(part.target)]
        pd.DataFrame(where, columns=["sheet", "number", "target"]).to_csv(a.out / "sheets.csv", index=False)
        for _ in pool.imap_unordered(sheet, jobs):
            pass
    if not (a.out / "notes.csv").exists():
        pd.DataFrame(where, columns=["sheet", "number", "target"]).assign(photometry_ok="", spectrum_ok="", note="").to_csv(a.out / "notes.csv", index=False)
    print(f"{a.name}: {len(table)} galaxies, {len(jobs)} sheets, {sum(map(bool, broken))} break a number rule, {(~table.finite).sum()} with NaN predictions")
