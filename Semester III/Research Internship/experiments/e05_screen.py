"""
e05_screen.py - Phase 2 screening cells (PHASE2_PROTOCOL.md, sections 4 and 5).

Every cell is the Phase 1 plant R5 (nonlinear 6-DOF vehicle with tracker, rotor lag, drag,
wind of mean 2 m/s and turbulence 0.8 m/s) on the catamaran deck, controlled by B0 (the
paper MPC, horizon 20 unless the cell says otherwise), run for the seeds 2000 to 2099. Only
the forecaster of the deck motion changes between cells.

Stages (run in this order, the gate level is fixed from the first stage before the others
are looked at):
    f0      perfect forecast, the four seas
    rest    synthetic error levels, R-hold, R-AR, horizon cells
    secondary   the secondary plants of protocol section 2 (monohull, and R6 with measurement noise),
                F0, R-hold and R-AR at Hs 3.0, descriptive robustness cells

Each cell is written to its own file results/phase2/screen/<label>.json, with the protocol
and code hashes. A cell whose file exists is skipped, so an interrupted run can be resumed.

Usage:  python experiments/e05_screen.py f0|rest|secondary [workers] [n_landings]
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from landing.montecarlo import run_cell
from _meta import meta

SEAS = [(0.5, 3.5), (1.0, 5.0), (2.0, 7.0), (3.0, 8.7)]
RHOS = [0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2]
SYNTH_SEAS = [(1.0, 5.0), (3.0, 8.7)]
SEED0 = 2000


def base(hs, tp):
    """Plant R5 of Phase 1 on the catamaran."""
    return dict(plant="nonlinear", wind_mean=2.0, wind_sigma=0.8, vessel="catamaran", hs=hs, tp=tp)


def cells(stage):
    out = []
    if stage == "f0":
        for hs, tp in SEAS:
            out.append(("F0_Hs%.1f" % hs, dict(base(hs, tp), forecaster="perfect")))
    elif stage == "rest":
        for hs, tp in SYNTH_SEAS:
            for rho in RHOS:
                out.append(("S_rho%g_Hs%.1f" % (rho, hs), dict(base(hs, tp), forecaster=dict(kind="synthetic", rho=rho))))
        for hs, tp in SEAS:
            out.append(("hold_Hs%.1f" % hs, dict(base(hs, tp), forecaster=dict(kind="hold"))))
            out.append(("ar_Hs%.1f" % hs, dict(base(hs, tp), forecaster=dict(kind="ar"))))
        for n in (10, 30):
            out.append(("F0_N%d_Hs3.0" % n, dict(base(3.0, 8.7), forecaster="perfect", N=n)))
            out.append(("ar_N%d_Hs3.0" % n, dict(base(3.0, 8.7), forecaster=dict(kind="ar"), N=n)))
    elif stage == "secondary":
        noise = [0.03, float(np.deg2rad(0.25))]                  # the noise of rung R6
        for tag, extra in (("mono", dict(vessel="monohull")), ("R6", dict(meas_noise=noise))):
            for kind, fc in (("F0", "perfect"), ("hold", dict(kind="hold")), ("ar", dict(kind="ar"))):
                out.append(("%s_%s_Hs3.0" % (kind, tag), dict(base(3.0, 8.7), forecaster=fc, **extra)))
    else:
        raise SystemExit("stage must be f0, rest or secondary")
    return out


def run_labelled(label, cell, seeds, outdir, workers, meta_kw=None):
    path = os.path.join(outdir, label + ".json")
    if os.path.exists(path):
        print("%-22s exists, skipped" % label, flush=True)
        return
    t0 = time.time()
    res = run_cell(cell, seeds, workers)
    with open(path, "w") as f:
        json.dump(dict(label=label, cell=cell, seeds=[seeds[0], seeds[-1]], meta=meta(**(meta_kw or {})),
                       wall_s=time.time() - t0, landings=res), f)
    landed = sum(r["outcome"] == "landed" for r in res)
    print("%-22s landed %3d / %d  crash %2d  timeout %2d  %.0f s" % (
        label, landed, len(res), sum(r["outcome"] == "crash" for r in res),
        sum(r["outcome"] == "timeout" for r in res), time.time() - t0), flush=True)


def main():
    stage = sys.argv[1] if len(sys.argv) > 1 else "f0"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 18
    n = int(sys.argv[3]) if len(sys.argv) > 3 else 100
    seeds = list(range(SEED0, SEED0 + n))
    outdir = os.path.join(ROOT, "results", "phase2", "screen")
    os.makedirs(outdir, exist_ok=True)
    for label, cell in cells(stage):
        run_labelled(label, cell, seeds, outdir, workers)


if __name__ == "__main__":
    main()
