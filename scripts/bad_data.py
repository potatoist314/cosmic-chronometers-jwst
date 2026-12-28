"""Bad spectrum pixels and bad photometric bands, found from the data alone (no model)."""
import numpy as np


def bad_pixels(flux, error, good, window=31, n_sigma=8.0, fraction=0.3):
    """True for spikes and drops: over n_sigma errors and over `fraction` from the running median.

    The median covers the good pixels among `window` pixels centred on each pixel. The test repeats
    without the pixels already found until it finds no more; then one pixel on each side is added.
    """
    bad = np.zeros(len(flux), dtype=bool)
    while True:
        usable = np.where(good & ~bad, flux, np.nan)
        padded = np.pad(usable, window // 2, constant_values=np.nan)
        with np.errstate(all="ignore"):
            median = np.array([
                np.median(near[np.isfinite(near)]) if np.isfinite(near).any() else np.nan
                for near in np.lib.stride_tricks.sliding_window_view(padded, window)
            ])
            offset = np.abs(usable - median)
            found = (offset > n_sigma * error) & (offset > fraction * np.abs(median))
        if not found.any():
            break
        bad |= found
    return bad | np.r_[bad[1:], False] | np.r_[False, bad[:-1]]


def bad_bands(wavelength, flux, error, n_sigma=4.0, fraction=0.4):
    """True for a band without a finite flux and error, or far outside the range of its neighbours.

    The neighbours are the two nearest usable bands on each side in wavelength. The band must be over
    n_sigma joint errors and over `fraction` above the brightest or below the faintest of them.
    The first and last band have neighbours on one side only and are not tested.
    """
    bad = ~(np.isfinite(flux) & np.isfinite(error))
    order = np.flatnonzero(~bad)
    order = order[np.argsort(wavelength[order])]
    for position in range(1, len(order) - 1):
        band = order[position]
        near = np.r_[order[max(0, position - 2):position], order[position + 1:position + 3]]
        brightest, faintest = near[np.argmax(flux[near])], near[np.argmin(flux[near])]
        if flux[faintest] <= flux[band] <= flux[brightest]:
            continue
        limit = brightest if flux[band] > flux[brightest] else faintest
        offset = abs(flux[band] - flux[limit])
        bad[band] = offset > n_sigma * np.hypot(error[band], error[limit]) and offset > fraction * abs(flux[limit])
    return bad
