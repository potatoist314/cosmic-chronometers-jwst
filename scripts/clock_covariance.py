"""Statistical and systematic covariance of galaxy ages, and the clock value with both errors, for one survey.

    ceridwen/.venv/bin/python scripts/clock_covariance.py results/<folder>/survey.json

C is the slope of age against the age of the Universe (Planck 2018); B is the slope against -ln(1+z), in Gyr. Both have a
free intercept, so an age offset that is the same at every redshift changes neither.

The covariance of the ages, following Moresco et al. (2020, ApJ 898, 82) in form, is

    Cov = s^2 I + tau^2 (same group) + sum over effects of d d^T,     d_i = size * (t_i - mean t)

s is the scatter of the ages about the line and tau the part shared by a slit mask or plate, both from restricted maximum
likelihood. The scatter already holds the measurement error of each age. Each effect is one trend of age with cosmic time,
fully correlated between galaxies, and `size` is its 1 sigma in C.

survey.json names a galaxy table (target, z, age, optional group and sample columns), a table of ages of the same galaxy
under two analyses (effect, target, z, group, before, after) and the list of effects. Kinds of effect, with D the change of C:

    paired      two fits of the same galaxies; size = sqrt(D^2 - error^2), zero if the change is within its own noise
    reweighted  the same posterior samples under another prior, so no fit noise; size = |D|
    covariate   D from adding `column` as a second term of the line; size as for paired
    subset      D between the galaxies with `column` true and the whole sample; size as for paired
    split       D between the galaxies with `column` true and the others; size as for paired
    fraction    not measured; size = `fraction` * C

`scale` multiplies the size (0.5 where the two analyses are the two ends of a range). Only the role `error` enters the
total. Every other role is reported with the total it would give.
"""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from astropy.cosmology import Planck18
from scipy.optimize import minimize_scalar


def line(x, y, extra=None, weights=None):
    """Least-squares slope of y on x with a free intercept; one value per row of `weights` if given."""
    a = np.column_stack([np.ones(len(x)), x - np.mean(x)] + ([] if extra is None else [extra - np.mean(extra)]))
    if weights is None:
        return np.linalg.lstsq(a, y, rcond=None)[0][1]
    normal = np.einsum("bi,ij,ik->bjk", weights, a, a, optimize=True)
    return np.linalg.solve(normal, (weights @ (a * y[:, None]))[..., None])[:, 1, 0]


def draws(n, rng, resamples, group=None):
    """How often each galaxy enters each bootstrap resample; whole groups are drawn together."""
    if group is None:
        return rng.multinomial(n, np.full(n, 1 / n), resamples).astype(float)
    code, names = pd.factorize(group)
    m = len(names)
    return rng.multinomial(m, np.full(m, 1 / m), resamples).astype(float)[:, code]


def gls(x, y, cov):
    """Generalised least-squares slope and its variance."""
    a = np.column_stack([np.ones(len(x)), x - np.mean(x)])
    solved = np.linalg.solve(cov, a)
    variance = np.linalg.inv(a.T @ solved)
    return (variance @ (solved.T @ y))[1], variance[1, 1]


def ols_variance(x, cov):
    """Variance of the unweighted slope if the ages have covariance `cov`."""
    w = (x - np.mean(x)) / np.sum((x - np.mean(x)) ** 2)
    return w @ cov @ w


def scatter(x, y, group=None):
    """Variance of single ages and of the part shared by a group, by restricted maximum likelihood."""
    n = len(x)
    a = np.column_stack([np.ones(n), x - np.mean(x)])
    same = np.zeros((n, n)) if group is None else (np.asarray(group)[:, None] == np.asarray(group)).astype(float)

    def solve(ratio):
        cov = np.eye(n) + ratio * same
        solved = np.linalg.solve(cov, a)
        fisher = a.T @ solved
        r = y - a @ np.linalg.solve(fisher, solved.T @ y)
        s2 = r @ np.linalg.solve(cov, r) / (n - 2)
        return s2, np.linalg.slogdet(cov)[1] + np.linalg.slogdet(fisher)[1] + (n - 2) * np.log(s2)

    ratio = 0. if group is None else minimize_scalar(lambda q: solve(q)[1], bounds=(0, 2), method="bounded").x
    if ratio < 1e-4 or solve(ratio)[1] >= solve(0)[1]:
        ratio = 0.
    s2 = solve(ratio)[0]
    return s2, ratio * s2, s2 * (np.eye(n) + ratio * same)


def trend(x, size):
    """Age change of each galaxy for a 1 sigma systematic of `size` in C."""
    return size * (x - np.mean(x))


def averages(z, edges):
    """Matrix that turns galaxy ages into mean ages in redshift bins."""
    member = np.array([(z >= lo) & (z < hi) for lo, hi in zip(edges[:-1], edges[1:])], float)
    return member / member.sum(1, keepdims=True)


def measure(effect, sample, pairs, clock, rng, resamples):
    """Change of C and of B, their errors (the larger of galaxy and group resampling), and the size in C."""
    kind, scale = effect["kind"], effect.get("scale", 1)
    if kind == "fraction":
        return dict(n=0, change=np.nan, error=np.nan, change_B=np.nan, error_B=np.nan, size=effect["fraction"] * clock)
    if kind in ("paired", "reweighted"):
        d = pairs[pairs.effect == effect["name"]]
        z, group = d.z.to_numpy(), d.get("group")
        change = lambda x, w=None: line(x, (d.after - d.before).to_numpy(), weights=w)  # noqa: E731
    else:
        d, column = sample, sample[effect["column"]].to_numpy()
        z, group, y = d.z.to_numpy(), d.get("group"), d.age.to_numpy()
        if kind == "covariate":
            change = lambda x, w=None: line(x, y, column.astype(float), w) - line(x, y, weights=w)  # noqa: E731
        else:
            def change(x, w=None):
                w = np.ones((1, len(x))) if w is None else w
                out = line(x, y, weights=w * column) - line(x, y, weights=w * ~column if kind == "split" else w)
                return out if len(out) > 1 else out[0]
    ways = [draws(len(d), rng, resamples)]
    if group is not None and len(d) > 2 * group.nunique():
        ways.append(draws(len(d), rng, resamples, group))
    out = dict(n=len(d) if kind != "subset" else int(column.sum()))
    for name, x in (("", Planck18.age(z).value), ("_B", -np.log1p(z))):
        out["change" + name], out["error" + name] = change(x), max(np.std(change(x, w)) for w in ways)
    noise = 0 if kind == "reweighted" else out["error"]
    out["size"] = scale * np.sqrt(max(out["change"] ** 2 - noise ** 2, 0))
    return out


def analyse(config, folder):
    folder = Path(folder)
    rng, resamples = np.random.default_rng(config["seed"]), config["resamples"]
    g = pd.read_csv(folder / config["galaxies"])
    if "sample" in config:
        g = g[g[config["sample"]]].reset_index(drop=True)
    pairs = pd.read_csv(folder / config["pairs"]) if "pairs" in config else None
    z, y, group = g.z.to_numpy(), g.age.to_numpy(), g.get("group")
    axes = {"C": Planck18.age(z).value, "B": -np.log1p(z)}
    t = axes["C"]
    s2, tau2, stat = scatter(t, y, group)

    budget = pd.DataFrame([{**{k: e.get(k, "") for k in ("name", "title", "role", "kind")},
                            **measure(e, g, pairs, gls(t, y, stat)[0], rng, resamples)} for e in config["effects"]])
    enters = budget.role == "error"
    modes = {r["name"]: np.outer(trend(t, r["size"]), trend(t, r["size"])) for _, r in budget[enters].iterrows()}
    total = stat + sum(modes.values())

    p, clock = averages(z, config["bins"]), []
    for name, x in axes.items():
        for way in ("unweighted", "weighted", "weighted, redshift bins"):
            if way == "unweighted":
                value, v_stat, v_total = line(x, y), ols_variance(x, stat), ols_variance(x, total)
            elif way == "weighted":
                (_, v_stat), (value, v_total) = gls(x, y, stat), gls(x, y, total)
            else:
                (_, v_stat), (value, v_total) = (gls(p @ x, p @ y, p @ c @ p.T) for c in (stat, total))
            row = dict(quantity=name, fit=way, value=value, stat=v_stat ** .5, syst=max(v_total - v_stat, 0) ** .5, total=v_total ** .5)
            if way == "unweighted":
                row["stat_resampling_galaxies"] = np.std(line(x, y, weights=draws(len(y), rng, resamples)))
                if group is not None:
                    row["stat_resampling_groups"] = np.std(line(x, y, weights=draws(len(y), rng, resamples, group)))
            clock.append(row)
    clock = pd.DataFrame(clock)

    c = clock[(clock.quantity == "C") & (clock.fit == "weighted")].iloc[0]
    budget["total_if_switched"] = np.sqrt(np.maximum(c.total ** 2 + np.where(enters, -1, 1) * budget["size"] ** 2, 0))
    budget["largest_change_95"] = np.where(budget.kind == "fraction", np.nan, budget.change.abs() + 1.645 * budget.error)

    code = pd.DataFrame({"z_low": config["bins"][:-1], "z_high": config["bins"][1:], "n": (p > 0).sum(1), "z": p @ z,
                         "universe_age": p @ t, "age": p @ y})
    matrices = {k: p @ v @ p.T for k, v in {"statistical": stat, **modes, "total": total}.items()}
    code["stat"], code["total"] = (np.sqrt(np.diag(matrices[k])) for k in ("statistical", "total"))
    scatter_row = dict(n=len(y), groups=0 if group is None else group.nunique(), scatter=(s2 + tau2) ** .5, shared_by_group=tau2 ** .5,
                       correlation_in_group=tau2 / (s2 + tau2))
    return dict(budget=budget, clock=clock, bins=code, matrices=matrices, scatter=scatter_row)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("survey", type=Path)
    path = parser.parse_args().survey
    out = analyse(json.loads(path.read_text()), path.parent)
    for name in ("budget", "clock", "bins"):
        out[name].to_csv(path.parent / f"{name}.csv", index=False, float_format="%.4f")
    for name, m in out["matrices"].items():
        np.savetxt(path.parent / f"covariance_{name}.csv", m, "%.6f", ",", header="Gyr^2, bins of bins.csv")
    (path.parent / "scatter.json").write_text(json.dumps(out["scatter"], indent=1) + "\n")
    print(out["budget"].drop(columns="title").round(3).to_string(), out["clock"].round(3).to_string(), out["bins"].round(3).to_string(),
          out["scatter"], sep="\n\n")
