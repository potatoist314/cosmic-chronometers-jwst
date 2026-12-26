"""Look at every input spectrum before the fits: numbers and sheets.

    ceridwen/.venv/bin/python results/desi-full-2026-12-26/check_inputs.py [--sheets]

Each spectrum (3520-5345 A rest, fit masks) is compared with the best of the 30 posterior median models of the
pilot, times a polynomial of order 10, at shifts of -1500 to 1500 km/s. Errors get a 2 % floor. Writes
inputs.csv and input-sheets/ (eight galaxies each, in order of redshift; black data, red template, residual below).
"""
import argparse
from pathlib import Path

import h5py
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from astropy.io import fits
from scipy.ndimage import median_filter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
LOW, HIGH = 3520.0, 5345.0
MASKED = [(3915.1, 3954.5), (3946.8, 3993.2), (4206.8, 4249.1)]
LINES = {"o2": (3722, 3735), "ne3": (3863, 3877), "hdelta": (4096, 4110), "hgamma": (4335, 4349), "hbeta": (4855, 4871), "o3": (5000, 5017)}
SHIFTS = np.arange(-1500, 1501, 100.0)
GRID = np.exp(np.arange(np.log(3480), np.log(5390), 1e-4))


def templates():
    out = []
    for path in sorted((ROOT / "results/desi-30-prep-2026-12-22").glob("run-*/fits/*/*/ceridwen_derived_outputs.h5")):
        with h5py.File(path) as f:
            rest = f["spectrum/wavelength"][:] / (1 + f.attrs["redshift"])
            out.append(np.interp(GRID, rest, f["spectrum/posterior_q50"][:] / f["spectrum/wavelength"][:] ** 2))
    return np.array(out)


def spectrum(row):
    data = fits.getdata(ROOT / f"data/processed/desi_dr1/{row.targetid}.fits", "SPECTRUM")
    wave = data["WAVE"].astype(float)
    rest = wave / (1 + row.z)
    inside = (rest >= LOW) & (rest <= HIGH)
    used = inside & data["VALID"].astype(bool) & ~((wave > 7592.09) & (wave < 7662.11))
    for low, high in MASKED:
        used &= ~((rest > low) & (rest < high))
    return wave[inside], rest[inside], data["FLUX"][inside].astype(float), data["ERROR"][inside].astype(float), used[inside], data["VALID"][inside].astype(bool)


def compare(rest, flux, error, used, library):
    x = 2 * (rest - LOW) / (HIGH - LOW) - 1
    basis = np.polynomial.chebyshev.chebvander(x, 10)
    line_free = used.copy()
    for low, high in LINES.values():
        line_free &= ~((rest > low) & (rest < high))
    total = np.hypot(error, 0.02 * np.abs(median_filter(flux, 51)))
    best = (np.inf,)
    clip = line_free
    for _ in range(2):  # the second pass leaves out pixels beyond 6 sigma
        best = (np.inf,)
        for number, template in enumerate(library):
            for shift in SHIFTS if _ else SHIFTS[::3]:
                model = np.interp(rest * (1 - shift / 299792.458), GRID, template)
                design = (basis * model[:, None])[clip] / total[clip, None]
                target = flux[clip] / total[clip]
                coefficient = np.linalg.solve(design.T @ design + 1e-9 * np.eye(11) * np.trace(design.T @ design), design.T @ target)
                chi2 = np.mean((target - design @ coefficient) ** 2)
                if chi2 < best[0]:
                    best = (chi2, shift, number, model * (basis @ coefficient))
        clip = line_free & (np.abs(flux - best[3]) < 6 * total)
    return best, total


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sheets", action="store_true")
    args = parser.parse_args()
    rows = pd.read_csv(HERE / "candidates.csv")
    rows = rows[rows.sigma > 0].sort_values("z").reset_index(drop=True)
    summary = pd.read_csv(ROOT / "data/processed/desi_dr1/summary.csv").set_index("targetid")
    library, records, shown = templates(), [], []
    (HERE / "input-sheets").mkdir(exist_ok=True)
    for row in rows.itertuples():
        wave, rest, flux, error, used, valid = spectrum(row)
        (chi2, shift, number, model), total = compare(rest, flux, error, used, library)
        pull = np.where(used, (flux - model) / total, np.nan)
        lines = np.zeros_like(used)
        for low, high in LINES.values():
            lines |= (rest > low) & (rest < high)
        off = np.where(lines, np.nan, pull)
        worst = np.nanargmax(np.abs(off))
        smooth = pd.Series(pull).rolling(int(15 * (1 + row.z) / 0.8), center=True, min_periods=5).mean().to_numpy()
        record = dict(number=row.Index + 1, targetid=row.targetid, z=row.z, sn=row.snr_wide, sigma=row.sigma, chi2=chi2, shift_kms=shift, template=number,
                      bad_pixels=int((~valid).sum()), longest_bad_run=int(max((len(s) for s in "".join("1" if v else "0" for v in ~valid).split("0")), default=0)),
                      over_5_sigma=int((np.abs(off) > 5).sum()), over_8_sigma=int((np.abs(off) > 8).sum()), worst_sigma=off[worst], worst_rest=rest[worst], worst_observed=wave[worst],
                      worst_15A=smooth[np.nanargmax(np.abs(smooth))], worst_15A_rest=rest[np.nanargmax(np.abs(smooth))],
                      negative=int((flux[used] < -3 * error[used]).sum()))
        for name, (low, high) in LINES.items():
            k = used & (rest > low) & (rest < high)
            record[name + "_ew"] = float(-np.sum((1 - flux / model)[k]) * 0.8 / (1 + row.z)) if k.sum() > 5 else np.nan
            record[name + "_sn"] = float(np.sum((flux - model)[k]) / np.sqrt(np.sum(total[k] ** 2))) if k.sum() > 5 else np.nan
        record |= {c: summary.loc[row.targetid, c] for c in ("aperture_scale", "synthetic_over_model_g", "synthetic_over_model_i", "sigma_fastspecfit", "median_lsf_sigma_kms")}
        records.append(record)
        shown.append((record, rest, np.where(used, flux, np.nan), model, pull, smooth))
        if args.sheets and (len(shown) == 8 or row.Index == len(rows) - 1):
            figure, axes = plt.subplots(8, 2, figsize=(20, 20), gridspec_kw=dict(width_ratios=[1, 1]))
            for i, (r, x, y, m, p, s) in enumerate(shown):
                for ax, half in zip(axes[i], ((3515, 4400), (4400, 5350))):
                    k = (x > half[0]) & (x < half[1])
                    scale = np.nanmedian(y)
                    ax.plot(x[k], y[k] / scale, color="0.25", lw=0.6)
                    ax.plot(x[k], m[k] / scale, color="tab:red", lw=0.8)
                    low, high = np.nanpercentile(m[k] / scale, [0, 100])
                    room = high - low
                    ax.plot(x[k], low - 0.45 * room + 0.05 * room * np.clip(p[k], -6, 6), color="0.7", lw=0.4)
                    ax.plot(x[k], low - 0.45 * room + 0.05 * room * np.clip(s[k], -6, 6), color="k", lw=0.9)
                    ax.axhline(low - 0.45 * room, color="tab:blue", lw=0.5)
                    ax.set(xlim=half, ylim=(low - 0.85 * room, high + 0.35 * room))
                    ax.tick_params(labelsize=7, pad=1)
                axes[i, 0].set_title(f"{r['number']}.  {r['targetid']}   z {r['z']:.3f}   S/N {r['sn']:.0f}   chi2 {r['chi2']:.2f}   shift {r['shift_kms']:.0f} km/s", fontsize=9, loc="left", pad=2)
                axes[i, 1].set_title(f"worst pixel {r['worst_sigma']:+.0f} sigma at {r['worst_rest']:.0f} rest, {r['worst_observed']:.0f} observed;  [O II] EW {r['o2_ew']:.1f}, [O III] {r['o3_ew']:.1f}, Hb {r['hbeta_ew']:.1f}", fontsize=9, loc="left", pad=2)
            for ax in axes[len(shown):].flat:
                ax.axis("off")
            figure.tight_layout(h_pad=0.4, w_pad=0.5)
            figure.savefig(HERE / f"input-sheets/inputs-{(row.Index // 8) + 1:03d}.png", dpi=80)
            plt.close(figure)
        if len(shown) == 8:
            shown = []
        if row.Index % 50 == 0:
            print(row.Index, flush=True)
    pd.DataFrame(records).round(3).to_csv(HERE / "inputs.csv", index=False)


if __name__ == "__main__":
    main()
