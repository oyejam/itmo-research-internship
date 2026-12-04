"""
validate_against_matlab.py - prove the Python oracle matches genuine MATLAB.

Loads the committed MATLAB result (results/single_trial_result.mat, trial=1) and:

  1. ONE-STEP REPLAY: at every logged step it feeds the logged state, previous
     input, mode and deck distance into the oracle's *full soft QP* controller and
     checks that the resulting next input reproduces the logged MATLAB input.
     This isolates the controller port from integration drift.

  2. CLOSED-LOOP METRICS: runs the oracle closed loop from the logged initial
     state and compares touchdown metrics to MATLAB.

  3. QP SIZING: prints the paper-scale vs embedded-scale QP memory, confirming
     why the full problem cannot fit the STM32F103 and the condensed one can.

Run:
    python oracle/validate_against_matlab.py
"""
import os
import sys

import numpy as np
import scipy.io as sio

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mpc_oracle as O

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", "Semester II"))
MAT = os.path.join(REPO, "results", "single_trial_result.mat")
TRIAL = 1


def load_log():
    m = sio.loadmat(MAT, squeeze_me=True, struct_as_record=False)
    log = m["result"].log
    modes = [str(s) for s in np.atleast_1d(log.mode)]
    return dict(t=np.atleast_1d(log.t).astype(float),
                x=np.atleast_2d(log.x).astype(float),
                u=np.atleast_2d(log.u).astype(float),
                usv=np.atleast_2d(log.usv).astype(float),
                mode=modes,
                deckDistance=np.atleast_1d(log.deckDistance).astype(float)), m


def check_usv_trial(p, log):
    """Confirm the deterministic Gerstner USV (trial=1) matches the logged USV."""
    err = 0.0
    for k in range(0, len(log["t"]), 25):
        usv = O.gerstner_usv(log["t"][k], p, TRIAL)["fullState"]
        err = max(err, np.max(np.abs(usv - log["usv"][k])))
    return err


def one_step_replay(p, model, pred, log):
    hover = model["hoverInput"]
    umin = (p["uav"]["minOmegaSq"] - p["uav"]["hoverOmegaSq"]) * np.ones(4)
    umax = (p["uav"]["maxOmegaSq"] - p["uav"]["hoverOmegaSq"]) * np.ones(4)

    n = len(log["t"]) - 1
    du_err = []
    for k in range(n):
        mode = log["mode"][k]
        if mode == "LANDED":
            break
        x = log["x"][k]
        uPrev = log["u"][k] - hover
        deck = log["deckDistance"][k]
        usvPred = O.usv_prediction(log["t"][k], p, TRIAL)
        ref = O.reference_trajectory(x, usvPred, mode, p)
        du = O.solve_full_soft_qp(p, pred, x, uPrev, ref, mode, deck)
        u_next_pred = np.clip(uPrev + du, umin, umax) + hover
        du_err.append(np.max(np.abs(u_next_pred - log["u"][k + 1])))
    return np.array(du_err)


def qp_sizing(p):
    N, nx, nu = p["mpc"]["N"], 12, 4
    ndu, ns = N * nu, N * nx
    full_dim = ndu + ns
    full_H = full_dim ** 2
    aineq_rows = 2 * ndu + 2 * N * nu + 2 * ns + ns
    aineq = aineq_rows * full_dim
    cond_dim = ndu
    cond_H = cond_dim ** 2

    def kb(nfloats, bytes_=4):
        return nfloats * bytes_ / 1024.0

    print("\n=== QP SIZING (why the paper-scale QP does not fit the STM32F103) ===")
    print(f"  horizon N = {N}, states = {nx}, inputs = {nu}")
    print(f"  PAPER-FAITHFUL soft QP:")
    print(f"    decision vars = dU({ndu}) + slack({ns}) = {full_dim}")
    print(f"    Hessian {full_dim}x{full_dim} = {full_H} floats  = {kb(full_H):.0f} KB (float32)")
    print(f"    Aineq {aineq_rows}x{full_dim} = {aineq} floats  = {kb(aineq):.0f} KB (float32)")
    print(f"  CONDENSED embedded QP (no slacks):")
    print(f"    decision vars = dU({cond_dim})")
    print(f"    Hessian {cond_dim}x{cond_dim} = {cond_H} floats  = {kb(cond_H):.1f} KB (float32)")
    print(f"  STM32F103ZET6 RAM budget:            64 KB")
    print(f"  -> paper Hessian is {kb(full_H)/64:.1f}x the board RAM; "
          f"condensed Hessian is {kb(cond_H)/64:.2f}x.")


def main():
    p = O.default_params()
    model = O.build_model(p)
    pred = O.build_prediction(model, p)
    log, _ = load_log()

    print("=== Oracle vs MATLAB (single_trial_result.mat, trial=1) ===")
    print(f"  logged steps: {len(log['t'])}, final mode: {log['mode'][-1]}, "
          f"touchdown t = {log['t'][-1]:.1f} s")

    usv_err = check_usv_trial(p, log)
    print(f"\n[1] USV determinism check (Gerstner, trial=1):")
    print(f"    max |usv_oracle - usv_matlab| = {usv_err:.2e}  "
          f"({'PASS' if usv_err < 1e-6 else 'FAIL'})")

    print(f"\n[2] One-step controller replay (oracle full QP vs MATLAB per step):")
    du_err = one_step_replay(p, model, pred, log)
    print(f"    steps checked : {len(du_err)}")
    print(f"    mean |Δu|     : {du_err.mean():.3e}")
    print(f"    median |Δu|   : {np.median(du_err):.3e}")
    print(f"    max  |Δu|     : {du_err.max():.3e}")
    print(f"    (input units are normalised rotor-speed^2; hover = 1.0 per motor)")
    ok = np.median(du_err) < 1e-2
    print(f"    -> {'PASS' if ok else 'REVIEW'}: oracle reproduces MATLAB control "
          f"to ~{np.median(du_err):.1e} (median).")

    print(f"\n[3] Closed-loop metrics (oracle full QP from logged x0):")
    x0 = log["x"][0].copy()
    olog = O.simulate(p, model, pred, x0, trial=TRIAL, solver="full")
    om = O.touchdown_metrics(olog)
    print(f"    {'metric':22s} {'MATLAB':>12s} {'oracle':>12s}")
    mat_final = dict(
        positionDeviation=np.linalg.norm(log['x'][-1][0:2] - log['usv'][-1][0:2]),
        touchdownTime=log['t'][-1])
    print(f"    {'landed':22s} {'1':>12s} {str(int(om['landed'])):>12s}")
    print(f"    {'touchdown time [s]':22s} {mat_final['touchdownTime']:>12.2f} "
          f"{om['touchdownTime']:>12.2f}")
    print(f"    {'pos deviation [m]':22s} {mat_final['positionDeviation']:>12.3f} "
          f"{om['positionDeviation']:>12.3f}")

    qp_sizing(p)

    print("\nDONE.")
    return 0 if ok and usv_err < 1e-6 else 1


if __name__ == "__main__":
    sys.exit(main())
