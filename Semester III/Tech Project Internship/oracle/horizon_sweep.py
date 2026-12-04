"""
horizon_sweep.py - choose the MPC horizon N for the STM32F103ZET6 (64 KB RAM).

For each candidate N it (a) computes the exact static-RAM footprint of the C++
solver's double-precision buffers, and (b) runs the full active-set closed loop
(the same algorithm the C++ runs) and reports landing quality. We pick the
largest N that fits RAM with margin AND lands well.
"""
import os
import sys
import time

import numpy as np
import scipy.io as sio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpc_oracle as O

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "Semester II"))
RAM_BUDGET_KB = 64.0


def static_ram_bytes(N, real=8):
    """Match the static buffers in cpp/src/mpc.cpp (real = 8 bytes = double)."""
    NDU, NREF, NXA = 4 * N, 12 * N, 16
    b = 0
    b += NDU * NDU * real          # Hmat
    b += NDU * NDU * real          # Hff
    b += NXA * real                # xa0
    b += 2 * NREF * real           # w, e
    b += 6 * NDU * real            # f, z, gvec, pstep, rhs, psol
    b += NDU * 4                   # free_idx (int)
    b += 2 * NDU                   # Wlo, Whi (char)
    return b


def flash_bytes(N):
    """Dominant flash constants (float): GammaY, PhiY, Mu, PhiU, A, B."""
    NDU, NREF, NXA = 4 * N, 12 * N, 16
    floats = NREF * NDU + NREF * NXA + NDU * NDU + NDU * NXA + 144 + 48
    return floats * 4


def run_closed_loop(N):
    p = O.default_params()
    p["mpc"]["N"] = N
    model = O.build_model(p)
    pred = O.build_prediction(model, p)
    x0 = np.atleast_2d(sio.loadmat(os.path.join(REPO, "results",
         "single_trial_result.mat"), squeeze_me=True,
         struct_as_record=False)["result"].log.x).astype(float)[0].copy()
    nu = 4
    hover = model["hoverInput"]; uPrev = np.zeros(nu); x = x0.copy()
    sm = O.StateMachine(p)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(nu)
    umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(nu)
    lg = {k: [] for k in ("t", "x", "usv", "mode")}
    t0 = time.time()
    for step in range(p["sim"]["maxSteps"]):
        t = step * p["sim"]["dt"]
        usv = O.gerstner_usv(t, p, 1); mode = sm.update(t, x, usv)
        lg["t"].append(t); lg["x"].append(x.copy())
        lg["usv"].append(usv["fullState"].copy()); lg["mode"].append(mode)
        if mode == "LANDED":
            break
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, 1), mode, p).reshape(-1)
        du = O.solve_condensed_qp(p, pred, x, uPrev, ref, mode,
                                  x[2] - usv["position"][2])
        uPrev = np.clip(uPrev + du, umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
    for k in lg:
        lg[k] = np.array(lg[k]) if k != "mode" else lg[k]
    m = O.touchdown_metrics(lg); m["wall"] = time.time() - t0
    return m


def main():
    print(f"{'N':>3s}{'horizon[s]':>11s}{'RAM[KB]':>9s}{'fits64?':>8s}"
          f"{'flash[KB]':>10s}{'land':>5s}{'t[s]':>7s}{'posDev[m]':>11s}{'roll[deg]':>10s}")
    best = None
    for N in [8, 10, 12, 14, 16, 20]:
        ram = static_ram_bytes(N) / 1024.0
        fits = ram < RAM_BUDGET_KB - 8.0     # keep >=8 KB for stack/other
        fl = flash_bytes(N) / 1024.0
        m = run_closed_loop(N)
        lands = m["landed"] and m["positionDeviation"] < 0.5
        print(f"{N:>3d}{N*0.1:>11.1f}{ram:>9.1f}{str(fits):>8s}{fl:>10.1f}"
              f"{int(m['landed']):>5d}{m['touchdownTime']:>7.1f}"
              f"{m['positionDeviation']:>11.3f}{np.degrees(m['rollDeviation']):>10.2f}")
        if fits and lands and best is None:
            best = N  # smallest fitting N that lands; we override below for largest
    # choose the LARGEST N that both fits and lands
    chosen = None
    for N in [16, 14, 12, 10, 8]:
        if static_ram_bytes(N) / 1024.0 < RAM_BUDGET_KB - 8.0:
            m = run_closed_loop(N)
            if m["landed"] and m["positionDeviation"] < 0.5:
                chosen = N; break
    print(f"\nRecommended horizon: N = {chosen} "
          f"(RAM {static_ram_bytes(chosen)/1024.0:.1f} KB, "
          f"horizon {chosen*0.1:.1f} s)")
    return chosen


if __name__ == "__main__":
    main()
