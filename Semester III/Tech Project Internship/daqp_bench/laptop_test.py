"""
laptop_test.py - does DAQP solve the QPs of this controller, and how does it compare?

Flies one randomised landing with the structured solver of this project in the loop. At every
step the condensed QP (H, f) is built by the oracle and handed to

    daqp64   DAQP in double precision, default tolerances
    daqp32   DAQP in single precision (the only variant that fits the 64 kB RAM of the board)

and the answers are compared with the structured solver (first move du0) and with each other
(full 56-vector). Writes results/daqp_laptop.json.

    python daqp_bench/laptop_test.py [--trial 3001] [--tol32 0]
"""
import argparse
import ctypes
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "oracle"))
import fastlib as F
import mpc_oracle as O
import pil_protocol as P

N, NU, NX = P.EMBED_N, 4, 12
NV = N * NU
NPACK = NV * (NV + 1) // 2
fp = ctypes.POINTER(ctypes.c_float)


def pack_lower(H):
    return np.ascontiguousarray(np.concatenate([H[i, :i + 1] for i in range(H.shape[0])]), np.float32)


def load(name):
    lib = ctypes.CDLL(os.path.join(HERE, "build", name))
    lib.daqp_wrap_solve.restype = ctypes.c_int
    lib.daqp_wrap_solve.argtypes = [fp, fp, ctypes.c_float, fp, ctypes.POINTER(ctypes.c_int)]
    lib.daqp_wrap_configure.argtypes = [ctypes.c_double] * 4 + [ctypes.c_int]
    return lib


def solve(lib, Hp, f, duMax):
    z = np.zeros(NV, np.float32)
    it = ctypes.c_int(0)
    t = time.perf_counter()
    flag = lib.daqp_wrap_solve(Hp.ctypes.data_as(fp), np.ascontiguousarray(f, np.float32).ctypes.data_as(fp),
                               ctypes.c_float(duMax), z.ctypes.data_as(fp), ctypes.byref(it))
    return z, flag, it.value, time.perf_counter() - t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trial", type=int, default=3001)
    ap.add_argument("--tol32", type=float, default=0.0, help="dual/zero tolerance for the single precision build (0 = default)")
    ap.add_argument("--max-steps", type=int, default=0)
    ap.add_argument("--warm", type=int, default=0, help="1: DAQP starts from the shifted active set of the last step")
    args = ap.parse_args()

    p = O.default_params(); p["mpc"]["N"] = N
    model = O.build_model(p); pred = O.build_prediction(model, p)
    duMax = float(p["uav"]["maxDeltaOmegaSq"])
    d64, d32 = load("daqp64.dll"), load("daqp32.dll")
    d64.daqp_wrap_configure(0, 0, 0, 0, 5000)
    d64.daqp_wrap_set_warm(args.warm)
    if args.tol32 > 0:
        d32.daqp_wrap_configure(1e-4, args.tol32, args.tol32, 1e-5, 5000)
    else:
        d32.daqp_wrap_configure(0, 0, 0, 0, 5000)

    sol = F.Fast(64, ws=F.WS_SHIFT, rho=0.0, margin=1.0, outer=12)
    sol.reset()
    rng = np.random.RandomState(args.trial)
    x = np.zeros(12); x[0:3] = [-42 + 5 * rng.randn(), -18 + 3 * rng.randn(), 2.0]
    sm = O.StateMachine(p)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(NU)
    umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(NU)
    uPrev = np.zeros(NU)
    rec = []
    for k in range(p["sim"]["maxSteps"]):
        t = k * p["sim"]["dt"]
        usv = O.gerstner_usv(t, p, args.trial)
        mode = sm.update(t, x, usv)
        if mode == "LANDED":
            break
        dd = x[2] - usv["position"][2]
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, args.trial), mode, p).reshape(-1)
        H, f, _ = O._qp_cost(p, pred, x, uPrev, ref, mode, dd)
        Hp = pack_lower(H)
        z64, fl64, it64, t64 = solve(d64, Hp, f, duMax)
        z32, fl32, it32, t32 = solve(d32, Hp, f, duMax)
        du = sol.step(x, uPrev, ref, mode, dd, 0)
        n_act = int(np.sum(np.abs(np.abs(z64) - duMax) < 1e-6 * duMax))
        rec.append(dict(k=k, mode=mode, fl64=fl64, fl32=fl32, it64=it64, it32=it32,
                        t64_ms=t64 * 1e3, t32_ms=t32 * 1e3, iters_fast=int(sol.last_iters),
                        d_fast64=float(np.abs(du - z64[:4]).max()),
                        d_32_64=float(np.abs(z32 - z64).max()),
                        d_32_64_du0=float(np.abs(z32[:4] - z64[:4]).max()),
                        n_active=n_act))
        uPrev = np.clip(uPrev + du, umin, umax)           # the loop follows the structured solver
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
        if args.max_steps and len(rec) >= args.max_steps:
            break

    a = lambda key: np.array([r[key] for r in rec], float)
    summ = dict(trial=args.trial, steps=len(rec),
                daqp64_optimal=int(np.sum(a("fl64") == 1)), daqp32_optimal=int(np.sum(a("fl32") == 1)),
                exit_flags64=sorted(set(int(v) for v in a("fl64"))), exit_flags32=sorted(set(int(v) for v in a("fl32"))),
                it64_mean=float(a("it64").mean()), it32_mean=float(a("it32").mean()),
                it_fast_mean=float(a("iters_fast").mean()),
                max_diff_fast_vs_daqp64_du0=float(a("d_fast64").max()),
                max_diff_daqp32_vs_64_full=float(a("d_32_64").max()),
                max_diff_daqp32_vs_64_du0=float(a("d_32_64_du0").max()),
                t64_ms_median=float(np.median(a("t64_ms"))), t32_ms_median=float(np.median(a("t32_ms"))),
                active_mean=float(a("n_active").mean()), active_max=int(a("n_active").max()))
    print(json.dumps(summ, indent=2))
    out = os.path.join(ROOT, "results", "daqp_laptop%s.json" % ("_warm" if args.warm else ""))
    with open(out, "w") as fh:
        json.dump(dict(summary=summ, steps=rec), fh, indent=1)
    print("written", out)


if __name__ == "__main__":
    main()
