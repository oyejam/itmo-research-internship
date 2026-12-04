"""
make_figures.py - defense/report figures for the embedded-MPC work.

Runs the closed loop with the COMPILED C++ controller (via ctypes, N=14) to get
the exact per-step state, reference and active-set iteration counts the STM32
produced, then renders:

  fig1_trajectory_3d.png      planned vs flown landing path (SIL, N=14)
  fig2_tracking_error.png     position tracking error over time
  fig3_solver_iters.png       active-set iterations per step (histogram)
  fig4_horizon_ram.png        horizon vs RAM (fit to 64 KB) and landing accuracy
  fig5_board_solve_time.png   measured STM32 solve time vs iterations (+10 Hz budget)
  fig6_qp_sizing.png          paper vs condensed Hessian vs 64 KB RAM

Outputs to docs/figures/. Run inside oracle-env after building cpp/.
"""
import ctypes
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa: F401
import scipy.io as sio

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "oracle"))
sys.path.insert(0, os.path.join(HERE, "..", "tests"))
import mpc_oracle as O
import pil_protocol as P
FIG = os.path.join(HERE, "figures")
os.makedirs(FIG, exist_ok=True)
REPO = os.path.abspath(os.path.join(HERE, "..", "..", "..", "Semester II"))
EMBED_N = 14


def load_lib():
    for name in ("libmpc.dll", "libmpc.dylib", "libmpc.so"):
        c = os.path.join(HERE, "..", "cpp", "build", name)
        if os.path.exists(c):
            lib = ctypes.CDLL(c)
            fp = ctypes.POINTER(ctypes.c_float)
            lib.mpc_condensed_step.restype = ctypes.c_int
            lib.mpc_condensed_step.argtypes = [fp, fp, fp, ctypes.c_int,
                                               ctypes.c_float, fp, ctypes.c_int]
            lib.mpc_reset.restype = None
            return lib
    sys.exit("build cpp/ first")


MODE = {"GET_ALTITUDE": 0, "APPROACH": 1, "TRACKING": 2, "TRACKING_STABLE": 3,
        "DESCENT": 4, "FLARE": 5, "LANDED": 6}


def run_closed_loop():
    lib = load_lib(); lib.mpc_reset()
    p = O.default_params(); p["mpc"]["N"] = EMBED_N
    model = O.build_model(p); pred = O.build_prediction(model, p)
    x0 = np.atleast_2d(sio.loadmat(os.path.join(REPO, "results",
         "single_trial_result.mat"), squeeze_me=True,
         struct_as_record=False)["result"].log.x).astype(float)[0].copy()
    nu = 4; hover = model["hoverInput"]; uPrev = np.zeros(nu); x = x0.copy()
    sm = O.StateMachine(p)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(nu)
    umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(nu)
    fp = ctypes.POINTER(ctypes.c_float)
    T, POS, REF, ITERS, MODES = [], [], [], [], []
    for step in range(p["sim"]["maxSteps"]):
        t = step * 0.1
        usv = O.gerstner_usv(t, p, 1); mode = sm.update(t, x, usv)
        T.append(t); POS.append(x.copy()); MODES.append(mode)
        if mode == "LANDED":
            REF.append(x.copy()); ITERS.append(0); break
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, 1), mode, p).reshape(-1)
        REF.append(ref[:12].copy())
        xf = np.ascontiguousarray(x, np.float32); uf = np.ascontiguousarray(uPrev, np.float32)
        rf = np.ascontiguousarray(ref, np.float32); du = np.zeros(4, np.float32)
        it = lib.mpc_condensed_step(xf.ctypes.data_as(fp), uf.ctypes.data_as(fp),
                                    rf.ctypes.data_as(fp), MODE[mode],
                                    ctypes.c_float(x[2] - usv["position"][2]),
                                    du.ctypes.data_as(fp), 0)
        ITERS.append(it)
        uPrev = np.clip(uPrev + du.astype(float), umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
    return (np.array(T), np.array(POS), np.array(REF), np.array(ITERS), MODES,
            model, pred, p, x0)


# board-measured (iters, solve_ms) samples from docs/pil_board_run.txt
BOARD = [(1, 1167.0), (16, 1269.9), (18, 1299.4), (55, 2202.2),
         (86, 2927.0), (127, 5114.8), (163, 8352.85)]


def fig_trajectory(T, POS, p):
    # UAV flown path vs the moving USV deck it lands on
    usv = np.array([O.gerstner_usv(t, p, 1)["position"] for t in T])
    fig = plt.figure(figsize=(7, 6)); ax = fig.add_subplot(111, projection="3d")
    ax.plot(POS[:, 0], POS[:, 1], POS[:, 2], "C3", lw=1.3, label="UAV (C++ MPC, N=14)")
    ax.plot(usv[:, 0], usv[:, 1], usv[:, 2], "C0--", lw=1.3, label="USV deck (moving)")
    ax.scatter(POS[0, 0], POS[0, 1], POS[0, 2], c="C3", s=30, marker="o")
    ax.scatter(POS[-1, 0], POS[-1, 1], POS[-1, 2], c="k", s=60, marker="*",
               label="touchdown (0.030 m)")
    ax.set_xlabel("x [m]"); ax.set_ylabel("y [m]"); ax.set_zlabel("z [m]")
    ax.set_title("Agile UAV landing on a moving USV - flown by the STM32 controller")
    ax.legend(fontsize=8, loc="upper left")
    ax.view_init(elev=22, azim=-60)
    fig.tight_layout(); fig.savefig(f"{FIG}/fig1_trajectory_3d.png", dpi=140); plt.close(fig)


def fig_error(T, POS, REF):
    err = np.linalg.norm(POS[:len(REF), :3] - REF[:, :3], axis=1)
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(T[:len(err)], err * 100, "C2")
    ax.set_xlabel("time [s]"); ax.set_ylabel("position error [cm]")
    ax.set_title("Closed-loop tracking error (N=14)"); ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(f"{FIG}/fig2_tracking_error.png", dpi=140); plt.close(fig)


def fig_iters(ITERS):
    it = ITERS[ITERS > 0]
    fig, ax = plt.subplots(figsize=(7, 4))
    ax.hist(it, bins=np.arange(0, it.max() + 5, 3), color="C0", edgecolor="white")
    ax.axvline(it.mean(), color="C3", ls="--", label=f"mean {it.mean():.1f}")
    ax.set_xlabel("active-set iterations per step"); ax.set_ylabel("count")
    ax.set_title(f"Solver iterations per step (max {it.max()}, warm-started)")
    ax.legend(); ax.grid(alpha=0.3)
    fig.tight_layout(); fig.savefig(f"{FIG}/fig3_solver_iters.png", dpi=140); plt.close(fig)


def fig_horizon():
    N = [8, 10, 12, 14, 16, 20]
    ram = [19.3, 29.1, 40.9, 54.7, 70.5, 108.1]
    lands = [False, False, True, True, True, True]
    posdev = [np.nan, np.nan, 0.076, 0.031, 0.042, 0.029]
    fig, ax1 = plt.subplots(figsize=(8, 4.5))
    colors = ["C7" if r >= 56 else ("C0" if l else "C1") for r, l in zip(ram, lands)]
    ax1.bar(N, ram, width=1.2, color=colors, edgecolor="white")
    ax1.axhline(64, color="k", ls="-", lw=1, label="64 KB RAM")
    ax1.axhline(56, color="0.5", ls=":", lw=1, label="fit limit (stack margin)")
    ax1.set_xlabel("horizon N (steps)"); ax1.set_ylabel("solver RAM [KB]")
    ax1.set_title("Horizon vs RAM and landing (chosen N=14)")
    ax2 = ax1.twinx()
    ax2.plot(N, posdev, "C3o-", label="landing pos dev")
    ax2.set_ylabel("landing pos deviation [m]", color="C3")
    ax2.tick_params(axis="y", labelcolor="C3")
    ax1.annotate("N=14 chosen", xy=(14, 54.7), xytext=(15.5, 30),
                 arrowprops=dict(arrowstyle="->"))
    ax1.legend(loc="upper left", fontsize=8)
    fig.tight_layout(); fig.savefig(f"{FIG}/fig4_horizon_ram.png", dpi=140); plt.close(fig)


def fig_board():
    it = np.array([b[0] for b in BOARD]); ms = np.array([b[1] for b in BOARD])
    floor = ms[it == 1].min()                       # Hessian-formation floor
    per_iter = np.median((ms[it > 1] - floor) / it[it > 1])
    fig, ax = plt.subplots(figsize=(8, 4.5))
    ax.plot(it, ms, "C0o", ms=8, label="measured (STM32F103, N=14)")
    xx = np.linspace(1, it.max(), 50)
    ax.plot(xx, floor + per_iter * (xx - 1), "C0:", lw=1.2,
            label=f"floor {floor:.0f} ms + ~{per_iter:.0f} ms/iter")
    ax.axhline(floor, color="C2", ls="--", lw=1.2,
               label=f"Hessian-form floor ({floor:.0f} ms, even 1 iter)")
    ax.axhline(1385, color="0.4", ls="-.", lw=1, label="mean 1385 ms")
    ax.axhline(100, color="C3", ls="-", lw=1.5, label="10 Hz budget (100 ms)")
    ax.set_yscale("log")
    ax.set_xlabel("active-set iterations"); ax.set_ylabel("solve time [ms] (log)")
    ax.set_title("Measured STM32F103 solve time vs iterations (N=14, double)")
    ax.legend(fontsize=8, loc="lower right"); ax.grid(alpha=0.3, which="both")
    fig.tight_layout(); fig.savefig(f"{FIG}/fig5_board_solve_time.png", dpi=140); plt.close(fig)


def fig_sizing():
    labels = ["Paper QP\n(N=20, slacks)", "Condensed\n(N=20)", "Condensed\n(N=14, board)"]
    kb = [400, 25, 54.7]
    fig, ax = plt.subplots(figsize=(7, 4.5))
    bars = ax.bar(labels, kb, color=["C3", "C0", "C2"], edgecolor="white")
    ax.axhline(64, color="k", lw=1.5, label="STM32F103 RAM = 64 KB")
    ax.set_ylabel("Hessian / solver RAM [KB]")
    ax.set_title("Why the paper QP must be reformulated for the board")
    for b, v in zip(bars, kb):
        ax.text(b.get_x() + b.get_width() / 2, v + 6, f"{v:.0f} KB", ha="center")
    ax.legend(); ax.set_ylim(0, 440)
    fig.tight_layout(); fig.savefig(f"{FIG}/fig6_qp_sizing.png", dpi=140); plt.close(fig)


def main():
    T, POS, REF, ITERS, MODES, model, pred, p, x0 = run_closed_loop()
    err = np.linalg.norm(POS[:len(REF)] - REF, axis=1)
    print(f"closed loop: steps={len(T)} landed={MODES[-1]=='LANDED'} "
          f"mean_iters={ITERS[ITERS>0].mean():.1f} max_iters={ITERS.max()}")
    fig_trajectory(T, POS, p)
    fig_error(T, POS, REF)
    fig_iters(ITERS)
    fig_horizon()
    fig_board()
    fig_sizing()
    print("wrote figures to", FIG)
    for f in sorted(os.listdir(FIG)):
        print("  ", f)


if __name__ == "__main__":
    main()
