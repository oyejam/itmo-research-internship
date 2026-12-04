"""
gen_data.py - build the training set for the learned warm start.

The constrained controller (penalty method, converged solves) is run in closed
loop on randomised landings. At every step the solver's feature vector and the
optimal solution z* of that step are stored. To widen the state coverage, some
trials start further out and receive random kicks on velocity, attitude and rate.

Usage:  python ml/gen_data.py --first 1 --last 600 --out ml/data/expert.npz
"""
import argparse
import os
import sys
import time
from multiprocessing import Pool

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "oracle"))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import mpc_oracle as O
import fastlib as F
import netlib

EXPERT = dict(bits=64, ws=F.WS_SHIFT, rho=1e5, margin=0.7)
BUDGET = 4000

_ctx = {}
LEARNER = {}          # filled from the command line: net path, cap, tau


def _setup():
    if not _ctx:
        p = O.default_params()
        p["mpc"]["N"] = F.N
        model = O.build_model(p)
        _ctx.update(p=p, model=model, solver=F.Fast(private_copy=True, **EXPERT))
        if LEARNER:
            _ctx["net"] = netlib.Net(LEARNER["net"])
            _ctx["learner"] = F.Fast(64, F.WS_BEST, rho=1e5, margin=0.7, private_copy=True,
                                     best_tau=LEARNER["tau"])
    return _ctx["p"], _ctx["model"], _ctx["solver"]


def rollout(trial, perturb):
    p, model, solver = _setup()
    solver.reset()
    learner = _ctx.get("learner")
    if learner is not None:
        learner.reset()
    rng = np.random.RandomState(10_000 + trial)
    sc = rng.uniform(0.6, 1.8) if perturb else 1.0
    x = np.zeros(12)
    x[0:3] = [-42 + 5 * sc * rng.randn(), -18 + 3 * sc * rng.randn(), 2.0]
    if perturb:
        x[0:2] *= rng.uniform(0.5, 1.5)
    sm = O.StateMachine(p)
    uPrev = np.zeros(4)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(4)
    umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(4)
    feats, zs, modes, iters, zsh = [], [], [], [], []
    for k in range(p["sim"]["maxSteps"]):
        t = k * p["sim"]["dt"]
        usv = O.gerstner_usv(t, p, trial)
        mode = sm.update(t, x, usv)
        if mode == "LANDED":
            break
        dd = x[2] - usv["position"][2]
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, trial), mode, p).reshape(-1)
        solver.prepare(x, uPrev, ref, mode, dd)
        feats.append(solver.features())
        if learner is None:
            zsh.append(solver.shifted())
            du = solver.solve(BUDGET)
            zs.append(solver.get_z())
        else:
            learner.prepare(x, uPrev, ref, mode, dd)
            zsh.append(learner.shifted())
            du_e = solver.solve(BUDGET)                       # label: converged solution at this state
            zs.append(solver.get_z())
            learner.set_z0(_ctx["net"](learner.features(), learner.shifted()))
            du = learner.solve(LEARNER["cap"])                # action: truncated learned controller
        modes.append(F.MODE_CODE[mode])
        iters.append(solver.last_iters)
        uPrev = np.clip(uPrev + du, umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
        if perturb and rng.rand() < 0.02:
            x[6:9] += rng.randn(3) * np.array([1.5, 1.5, 0.6])
            x[3:5] += rng.randn(2) * 0.12
            x[9:12] += rng.randn(3) * 0.25
    return dict(trial=trial,
                feat=np.array(feats, np.float32), z=np.array(zs, np.float32), zs=np.array(zsh, np.float32),
                mode=np.array(modes, np.int8), iters=np.array(iters, np.int16))


def _init(learner):
    LEARNER.update(learner)


def work(args):
    trial, perturb = args
    return rollout(trial, perturb)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--last", type=int, default=600)
    ap.add_argument("--perturb_frac", type=float, default=0.5)
    ap.add_argument("--workers", type=int, default=20)
    ap.add_argument("--out", default=os.path.join(HERE, "data", "expert.npz"))
    ap.add_argument("--learner", default=None, help="net .npz: roll out the truncated learned controller")
    ap.add_argument("--cap", type=int, default=20)
    ap.add_argument("--tau", type=float, default=0.0)
    ap.add_argument("--seed_offset", type=int, default=0)
    a = ap.parse_args()
    if a.learner:
        LEARNER.update(net=a.learner, cap=a.cap, tau=a.tau)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    jobs = [(t, (t % 2 == 0) and (np.random.RandomState(t).rand() < a.perturb_frac * 2))
            for t in range(a.first, a.last + 1)]
    t0 = time.time()
    with Pool(a.workers, initializer=_init, initargs=(dict(LEARNER),)) as pool:
        res = pool.map(work, jobs, chunksize=2)
    feat = np.concatenate([r["feat"] for r in res])
    z = np.concatenate([r["z"] for r in res])
    mode = np.concatenate([r["mode"] for r in res])
    iters = np.concatenate([r["iters"] for r in res])
    trial = np.concatenate([np.full(len(r["z"]), r["trial"], np.int32) for r in res])
    zsh = np.concatenate([r["zs"] for r in res])
    np.savez_compressed(a.out, feat=feat, z=z, zs=zsh, mode=mode, iters=iters, trial=trial)
    print(f"{len(res)} trials, {len(z)} samples, {time.time() - t0:.0f} s -> {a.out}")
    print("share of samples with any saturated entry:",
          float((np.abs(z) > 0.349).any(axis=1).mean()))
    print("expert iterations: mean %.1f  p99 %.0f  max %d" % (iters.mean(), np.percentile(iters, 99), iters.max()))


if __name__ == "__main__":
    main()
