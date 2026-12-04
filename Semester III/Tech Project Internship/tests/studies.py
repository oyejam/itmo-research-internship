"""
studies.py - small supporting studies cited in the thesis. Each writes results/<name>.json.

  conditioning   condition number of the condensed Hessian and single-precision
                 Cholesky feasibility, per flight phase and deck distance
  retune         can heavier navigation weights replace the state constraints?
  faa            effect of the FAA amplitude on touchdown attitude and accuracy

Usage:  python tests/studies.py conditioning|retune|faa [--trials 30]
"""
import argparse
import json
import os
import sys
from multiprocessing import Pool

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "oracle"))
import mpc_oracle as O

RES = os.path.join(HERE, "..", "results")
N = 14


def conditioning():
    p = O.default_params(); p["mpc"]["N"] = N
    model = O.build_model(p); pred = O.build_prediction(model, p)
    GY = pred["GammaY"].astype(np.float32).astype(np.float64)
    R = 0.1
    ndu = N * 4
    out = []
    cases = [("GET_ALTITUDE", [1.0]), ("TRACKING", [1.0]),
             ("DESCENT", [0.0, 0.1, 0.5, 1.2, 3.0]), ("FLARE", [0.0, 0.1, 0.5, 1.2, 3.0])]
    for mode, ds in cases:
        for d in ds:
            q = np.diag(O.faa_weight(p, d, mode))
            w = np.tile(q, N)
            H = GY.T @ (w[:, None] * GY) + R * np.eye(ndu)
            ev = np.linalg.eigvalsh(H)
            try:
                np.linalg.cholesky(H.astype(np.float32)); f32 = True
            except np.linalg.LinAlgError:
                f32 = False
            out.append(dict(mode=mode, deck=d, cond=float(ev[-1] / ev[0]), single_precision_cholesky=f32))
    return out


_orig = O.faa_weight


def _wrapped(att, rate, vel):
    def fw(p, d, state):
        Q = _orig(p, d, state)
        q = np.diag(Q).copy()
        if state in ("GET_ALTITUDE", "APPROACH", "TRACKING", "TRACKING_STABLE"):
            q[3:5] *= att; q[9:12] *= rate; q[6:8] *= vel
        return np.diag(q)
    return fw


def _trial(args):
    kind, par, trial = args
    p = O.default_params(); p["mpc"]["N"] = N
    if kind == "retune":
        O.faa_weight = _wrapped(*par)
    else:
        for k in ("zAlpha", "attAlpha", "vzAlpha"):
            p["weights"]["faa"][k] *= par
    model = O.build_model(p); pred = O.build_prediction(model, p)
    rng = np.random.RandomState(trial)
    x0 = np.zeros(12); x0[0:3] = [-42 + 5 * rng.randn(), -18 + 3 * rng.randn(), 2.0]
    log = O.simulate(p, model, pred, x0, trial=trial, solver="condensed")
    X = log["x"]; m = O.touchdown_metrics(log)
    ok = bool(m["landed"] and m["positionDeviation"] < 1 and abs(m["verticalVelocity"]) < 1.2)
    return (ok, float(np.degrees(np.abs(X[:, 3:5]).max())), float(np.abs(X[:, 9:12]).max()),
            float(m["positionDeviation"]), abs(float(np.degrees(m["rollDeviation"]))), abs(float(m["verticalVelocity"])),
            float(m["touchdownTime"]))


def sweep(kind, grid, trials):
    out = []
    with Pool(20) as pool:
        for par in grid:
            r = pool.map(_trial, [(kind, par, t) for t in range(1, trials + 1)])
            ok = np.array([x[0] for x in r]); a = np.array([x[1:] for x in r])
            out.append(dict(param=list(par) if isinstance(par, tuple) else par, success=float(ok.mean()),
                            peak_tilt_median=float(np.median(a[:, 0])), peak_tilt_max=float(a[:, 0].max()),
                            peak_rate_max=float(a[:, 1].max()),
                            pos=float(a[ok, 2].mean()) if ok.any() else None,
                            touchdown_roll=float(a[ok, 3].mean()) if ok.any() else None,
                            vvert=float(a[ok, 4].mean()) if ok.any() else None,
                            t_td=float(a[ok, 5].mean()) if ok.any() else None))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("study", choices=["conditioning", "retune", "faa"])
    ap.add_argument("--trials", type=int, default=30)
    a = ap.parse_args()
    os.makedirs(RES, exist_ok=True)
    if a.study == "conditioning":
        res = conditioning()
    elif a.study == "retune":
        res = sweep("retune", [(1, 1, 1), (10, 1, 1), (100, 1, 1), (100, 100, 1), (1000, 100, 10),
                               (1000, 1000, 100), (10000, 1000, 100)], a.trials)
    else:
        res = sweep("faa", [1.0, 0.3, 0.1, 0.03, 0.01, 0.0], a.trials)
    with open(os.path.join(RES, a.study + ".json"), "w") as fh:
        json.dump(res, fh, indent=1)
    for r in res:
        print(r)
