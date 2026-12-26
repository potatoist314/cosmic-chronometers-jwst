"""scripts/clock_covariance.py on synthetic ages with a known clock value, scatter, slit-mask offsets and systematic."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import clock_covariance as cc  # noqa: E402

BINS = [.6, .7, .8, .9, 1.]
CONFIG = dict(galaxies="g.csv", pairs="p.csv", bins=BINS, seed=20261226, resamples=400, effects=[
    dict(name="known", title="", kind="paired", role="error"), dict(name="noise", title="", kind="paired", role="error"),
    dict(name="prior", title="", kind="reweighted", role="error", scale=.5)])


@pytest.fixture
def survey():
    rng = np.random.default_rng(20261226)
    z = np.sort(rng.uniform(.6, 1, 300))
    group = rng.integers(0, 25, 300)
    t = cc.Planck18.age(z).value
    return rng, z, group, t


def write(folder, survey, shift=0.):
    rng, z, group, t = np.random.default_rng(1), *survey[1:]
    y = 1.2 * t + .4 * rng.normal(size=25)[group] + 1.5 * rng.normal(size=300) + shift
    g = pd.DataFrame(dict(target=np.arange(300), z=z, group=group, age=y))
    g.to_csv(folder / "g.csv", index=False)
    pair = lambda name, change: g.assign(effect=name, before=y, after=y + change)  # noqa: E731
    pd.concat([pair("known", .5 * t + .3 * rng.normal(size=300)), pair("noise", 2 + rng.normal(size=300)),
               pair("prior", .4 * t)]).to_csv(folder / "p.csv", index=False)
    return cc.analyse(CONFIG, folder)


def test_matrices_and_sizes(tmp_path, survey):
    out = write(tmp_path, survey)
    assert set(out["matrices"]) == {"statistical", "known", "noise", "prior", "total"}
    for m in out["matrices"].values():
        assert np.allclose(m, m.T) and np.linalg.eigvalsh(m).min() > -1e-10
    assert np.allclose(out["matrices"]["total"], sum(v for k, v in out["matrices"].items() if k != "total"))
    size = out["budget"].set_index("name")["size"]
    assert size["known"] == pytest.approx(.5, abs=.1) and size["prior"] == pytest.approx(.2) and size["noise"] < .15


def test_constant_age_shift_changes_nothing(tmp_path, survey):
    a, b = write(tmp_path, survey), write(tmp_path, survey, 5.)
    assert np.allclose(a["clock"].drop(columns=["quantity", "fit"]), b["clock"].drop(columns=["quantity", "fit"]), equal_nan=True)


def test_straight_systematic_adds_in_quadrature_and_leaves_the_value(survey):
    rng, z, group, t = survey
    y = t + rng.normal(size=300)
    stat = np.diag(rng.uniform(1, 3, 300))
    value, variance = cc.gls(t, y, stat)
    with_effect = cc.gls(t, y, stat + np.outer(cc.trend(t, .3), cc.trend(t, .3)))
    assert with_effect == pytest.approx((value, variance + .3 ** 2))


def test_bins_keep_the_slope_of_exact_ages(survey):
    _, z, _, t = survey
    p = cc.averages(z, BINS)
    assert np.allclose(p.sum(1), 1)
    assert cc.gls(p @ t, p @ (.8 * t + 3), p @ p.T)[0] == pytest.approx(.8)


def test_unweighted_slope_matches_polyfit_and_its_resampling(survey):
    rng, _, group, t = survey
    y, w = t + rng.normal(size=300), cc.draws(300, rng, 5, group)
    again = [np.polyfit(np.repeat(t, k.astype(int)), np.repeat(y, k.astype(int)), 1)[0] for k in w]
    assert cc.line(t, y) == pytest.approx(np.polyfit(t, y, 1)[0]) and np.allclose(cc.line(t, y, weights=w), again)


def test_recovery_and_coverage(survey):
    """400 surveys with clock 1.2, slit-mask offsets of 0.6 Gyr and a systematic of 0.3 in the clock."""
    rng, _, group, t = survey
    got = []
    for _ in range(400):
        y = 1.2 * t + .6 * rng.normal(size=25)[group] + 1.5 * rng.normal(size=300) + cc.trend(t, .3 * rng.normal())
        s2, tau2, stat = cc.scatter(t, y, group)
        value, variance = cc.gls(t, y, stat + np.outer(cc.trend(t, .3), cc.trend(t, .3)))
        got.append((value, variance ** .5, s2 ** .5, tau2))
    value, error, s, tau2 = np.array(got).T
    assert value.mean() == pytest.approx(1.2, abs=3 * error.mean() / 20)
    assert s.mean() == pytest.approx(1.5, abs=.02) and tau2.mean() == pytest.approx(.36, abs=.04)
    inside = np.mean(np.abs(value - 1.2) < error)  # 68.3 per cent expected, 2.3 per cent sampling error
    assert .61 < inside < .75
