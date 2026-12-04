"""
sil_closed_loop.py - software-in-the-loop closed-loop validation.

Runs the FULL landing mission with the plant/USV/state-machine/reference in
Python (the oracle) but the CONTROLLER = the compiled C++ MPC, called per step
via ctypes. This exercises the exact C++ code that will run on the STM32; the
only future change for PIL is swapping the ctypes call for a USB-serial exchange.

Compares landing metrics against:
  - the Python active-set oracle (same algorithm),
  - the paper-scale full daqp controller (accuracy reference).

Run (after building cpp/):
    python tests/sil_closed_loop.py
"""
import ctypes
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "oracle"))
import mpc_oracle as O

LIB = None
for name in ("libmpc.dll", "libmpc.dylib", "libmpc.so"):
    cand = os.path.join(HERE, "..", "cpp", "build", name)
    if os.path.exists(cand):
        LIB = ctypes.CDLL(cand); break
if LIB is None:
    sys.exit("build the C++ first: cd cpp && cmake -S . -B build && cmake --build build")

EMBED_N = 14                 # must match export_cpp_constants.EMBED_N / the build
NREF = EMBED_N * 12
LIB.mpc_condensed_step.restype = ctypes.c_int
LIB.mpc_condensed_step.argtypes = [
    ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float),
    ctypes.POINTER(ctypes.c_float), ctypes.c_int, ctypes.c_float,
    ctypes.POINTER(ctypes.c_float), ctypes.c_int]

MODE_CODE = {"GET_ALTITUDE": 0, "APPROACH": 1, "TRACKING": 2,
             "TRACKING_STABLE": 3, "DESCENT": 4, "FLARE": 5, "LANDED": 6}


def cpp_solver(p, pred, x, uPrev, ref, mode, deckDistance):
    xf = np.ascontiguousarray(x, np.float32)
    uf = np.ascontiguousarray(uPrev, np.float32)
    rf = np.ascontiguousarray(ref, np.float32)
    du = np.zeros(4, np.float32)
    fp = ctypes.POINTER(ctypes.c_float)
    LIB.mpc_condensed_step(xf.ctypes.data_as(fp), uf.ctypes.data_as(fp),
                           rf.ctypes.data_as(fp), MODE_CODE[mode],
                           ctypes.c_float(deckDistance), du.ctypes.data_as(fp), 600)
    return du.astype(float)


def simulate_with(solver, p, model, pred, x0, trial=1):
    nu = 4
    hover = model["hoverInput"]; uPrev = np.zeros(nu); x = x0.copy()
    sm = O.StateMachine(p)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(nu)
    umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(nu)
    lg = {k: [] for k in ("t", "x", "usv", "mode")}
    for step in range(p["sim"]["maxSteps"]):
        t = step * p["sim"]["dt"]
        usv = O.gerstner_usv(t, p, trial); mode = sm.update(t, x, usv)
        dd = x[2] - usv["position"][2]
        lg["t"].append(t); lg["x"].append(x.copy())
        lg["usv"].append(usv["fullState"].copy()); lg["mode"].append(mode)
        if mode == "LANDED":
            break
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, trial), mode, p).reshape(-1)
        du = solver(p, pred, x, uPrev, ref, mode, dd)
        uPrev = np.clip(uPrev + du, umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
    for k in lg:
        lg[k] = np.array(lg[k]) if k != "mode" else lg[k]
    return lg


def main():
    p = O.default_params(); p["mpc"]["N"] = EMBED_N     # board horizon
    model = O.build_model(p); pred = O.build_prediction(model, p)
    import scipy.io as sio
    x0 = np.atleast_2d(sio.loadmat(os.path.join(HERE, "..", "..", "..", "Semester II", "results",
         "single_trial_result.mat"), squeeze_me=True,
         struct_as_record=False)["result"].log.x).astype(float)[0].copy()

    runs = []
    for label, solver in [("C++ (compiled, ctypes)", cpp_solver),
                          ("Python active-set", O.solve_condensed_qp),
                          ("full daqp (paper-scale)", O.solve_full_soft_qp)]:
        t0 = time.time()
        lg = simulate_with(solver, p, model, pred, x0)
        m = O.touchdown_metrics(lg); m["wall"] = time.time() - t0
        runs.append((label, m))

    print(f"{'controller':26s}{'land':>5s}{'t[s]':>7s}{'posDev[m]':>11s}"
          f"{'vVel':>8s}{'roll[deg]':>10s}{'wall[s]':>9s}")
    for label, m in runs:
        print(f"{label:26s}{int(m['landed']):>5d}{m['touchdownTime']:>7.2f}"
              f"{m['positionDeviation']:>11.3f}{m['verticalVelocity']:>8.3f}"
              f"{np.degrees(m['rollDeviation']):>10.2f}{m['wall']:>9.2f}")

    cpp = runs[0][1]
    ok = cpp["landed"] and cpp["positionDeviation"] < 0.5
    print("\nRESULT:", "PASS - compiled C++ controller lands in closed loop."
          if ok else "FAIL - C++ controller did not land cleanly.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
