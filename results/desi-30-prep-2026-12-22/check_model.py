"""Build the production model of experiment.json for each galaxy on the CPU: python check_model.py WORKTREE PART PARTS.

Writes model-check/<targetid>.npz: the pixel mask of the fit, ln L at the start point and at 20 prior
draws, the fast-path switch, the smallest total width of the C/N templates and the free line names.
"""
import json
import os
import sys
import time
import warnings
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT, part, parts = Path(sys.argv[1]).resolve(), int(sys.argv[2]), int(sys.argv[3])
os.chdir(ROOT)
sys.path[:0] = [str(ROOT), str(ROOT / "ceridwen"), str(ROOT / "external/sedpy_jax"), str(ROOT / "scripts")]
warnings.simplefilter("ignore")
import jax  # noqa: E402
import numpy as np  # noqa: E402

config = json.loads((HERE / "experiment.json").read_text())
(arm,) = config["arms"].values()
settings = {**config["settings"], **arm["settings"]}
settings.pop("sampler")
notebook = json.loads((ROOT / "notebooks/ceridwen_integrated_photometry_spectra.ipynb").read_text())
cells = ["".join(c["source"]) if c["cell_type"] == "code" else "" for c in notebook["cells"]]
output = HERE / "model-check"
output.mkdir(exist_ok=True)
for target in config["targets"][part::parts]:
    start = time.time()
    os.environ.update(CERIDWEN_RESULT_DIR=str(output / "tmp" / target), CERIDWEN_TARGET_ID=target, CERIDWEN_PLOTS="0")
    space = {}
    for index, source in enumerate(cells[:11]):
        if "SETTINGS = {" in source:
            source += f"\nSETTINGS.update({settings!r})\n"
        if index == 10:
            source = source[:source.index("model_parameter_block_text")]
        exec(compile(source, f"cell-{index}", "exec"), space)
    from ceridwen.sampler.runner import run_sampler
    model = space["joint_model"]
    capture = SimpleNamespace(run=lambda loglike, logprior, theta, key: loglike)
    loglike = jax.jit(run_sampler(model, space["joint_likelihood"], capture, jax.random.PRNGKey(0)))
    first = float(loglike(model.theta_init))
    keys = jax.random.split(jax.random.PRNGKey(20260832), 20)
    draws = []
    for key in keys:
        theta = dict(model.theta_init)
        for name, sub in zip(model.param_names, jax.random.split(key, len(model.param_names))):
            theta[name] = model.priors[name].sample(sub, np.shape(theta[name])) if name in model.priors else theta[name]
        draws.append(float(loglike(theta)))
    lines = space["emission_line_columns"]
    np.savez(output / f"{target}.npz", wave=space["spectrum_wave"], mask=space["spectrum_mask"], first=first, draws=draws,
             fastpath=space["joint_csp"].sfh_basis_fastpath, response_width=min(space["cn_response"].minimum_total_sigma.values()),
             lines=lines.names, free=list(model.param_names), pixels=int(np.sum(space["spectrum_mask"])))
    print(target, "fast" if space["joint_csp"].sfh_basis_fastpath else "SLOW", int(np.sum(space["spectrum_mask"])), round(first, 1),
          f"draws finite {np.isfinite(draws).sum()}/20", round(time.time() - start), "s", flush=True)
