"""
e02_uav.py - validation of the UAV models and the tracker (Phase 1, step 2).

1. hover Jacobian of the nonlinear vehicle against the paper's matrices
2. size of the linearisation error: nonlinear against linear model for random inputs
3. tracker: position step, wind rejection

Writes results/phase1/e02_uav.json and figures/phase1_uav_*.png
Run:  python experiments/e02_uav.py
"""
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
from landing.uav import NonlinearUav, UavParams, Wind, linear_model
from landing.tracker import Tracker, TrackerParams

OUT = os.path.join(ROOT, "results", "phase1")
FIG = os.path.join(ROOT, "figures")
os.makedirs(OUT, exist_ok=True)
os.makedirs(FIG, exist_ok=True)
res = {}
P = UavParams()


def flow(x, u, dt=1e-6):
    uav = NonlinearUav(P, rotor_lag=False, drag=False)
    uav.reset(x)
    uav.step(u, dt)
    return (uav.state12() - x) / dt


# 1. Jacobian -----------------------------------------------------------------------
Ac, Bc, A, B = linear_model(P, 0.1)
x0, u0, h = np.zeros(12), np.ones(4), 1e-5
J = np.column_stack([(flow(x0 + h * e, u0) - flow(x0 - h * e, u0)) / (2 * h) for e in np.eye(12)])
K = np.column_stack([(flow(x0, u0 + 1e-4 * e) - flow(x0, u0 - 1e-4 * e)) / 2e-4 for e in np.eye(4)])
res["jacobian"] = dict(max_abs_diff_A=float(np.abs(J - Ac).max()), max_abs_diff_B=float(np.abs(K - Bc).max()),
                       max_abs_A=float(np.abs(Ac).max()), max_abs_B=float(np.abs(Bc).max()))

# 2. linearisation error against input size ----------------------------------------
amps = [0.01, 0.02, 0.05, 0.1, 0.2, 0.35]
err = []
for amp in amps:
    rng = np.random.default_rng(0)
    uav = NonlinearUav(P, rotor_lag=False, drag=False)
    uav.reset(np.zeros(12))
    x = np.zeros(12)
    peak_tilt = 0.0
    for _ in range(10):
        u = 1.0 + amp * rng.standard_normal(4)
        for _ in range(10):
            uav.step(u, 0.01)
            peak_tilt = max(peak_tilt, np.abs(uav.state12()[3:5]).max())
        x = A @ x + B @ (u - 1.0)
    s = uav.state12()
    err.append(dict(amp=amp, peak_tilt_deg=float(np.degrees(peak_tilt)),
                    pos_err=float(np.linalg.norm(s[0:3] - x[0:3])), pos=float(np.linalg.norm(x[0:3])),
                    vel_err=float(np.linalg.norm(s[6:9] - x[6:9]))))
res["linearisation_error"] = err

# 3. tracker -----------------------------------------------------------------------
def run(ref_p, T, wind=None):
    uav = NonlinearUav(P)
    uav.reset(np.array([0.0, 0.0, 10.0] + [0.0] * 9))
    trk = Tracker(P, TrackerParams())
    ref = dict(p=np.array(ref_p, float), v=np.zeros(3), euler=np.zeros(3), euler_rate=np.zeros(3), az_ff=0.0)
    out = []
    for i in range(int(T / 0.01)):
        u = trk.command(uav.y, ref, 0.01)
        if wind is None:
            uav.step(u, 0.01)
        else:
            a, b, c = wind.triple(i)
            uav.step(u, 0.01, a, b, c)
        out.append(np.concatenate([uav.state12(), uav.y[13:17]]))
    return np.array(out)

st = run([0.5, 0.0, 10.5], 8.0)
wd = Wind(mean=(4.0, -2.0, 0.0), sigma=0.8, tau=2.0, dt=0.01, duration=40.0, seed=1)
wi = run([0.0, 0.0, 10.0], 40.0, wd)
tt = np.arange(len(st)) * 0.01
res["tracker"] = dict(
    step_x_overshoot_pct=float(100 * (st[:, 0].max() / 0.5 - 1)),
    step_x_rise90_s=float(tt[np.argmax(st[:, 0] > 0.45)]),
    step_z_overshoot_pct=float(100 * ((st[:, 2].max() - 10) / 0.5 - 1)),
    wind_position_rms_m=float(np.sqrt(np.mean((wi[:, 0:3] - np.array([0, 0, 10])) ** 2))),
    wind_max_tilt_deg=float(np.degrees(np.abs(wi[:, 3:5]).max())))
fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.2))
axs[0].plot(tt, st[:, 0], label="x")
axs[0].plot(tt, st[:, 2] - 10, label="z - 10")
axs[0].axhline(0.5, color="k", ls=":")
axs[0].set_xlabel("time (s)")
axs[0].set_ylabel("m")
axs[0].set_title("0.5 m steps")
axs[0].legend(fontsize=7)
axs[1].plot(tt, np.degrees(st[:, 3]), label="roll")
axs[1].plot(tt, np.degrees(st[:, 4]), label="pitch")
axs[1].set_title("attitude during the x step")
axs[1].set_xlabel("time (s)")
axs[1].set_ylabel("deg")
axs[1].legend(fontsize=7)
tw = np.arange(len(wi)) * 0.01
axs[2].plot(tw, wi[:, 0], label="x")
axs[2].plot(tw, wi[:, 1], label="y")
axs[2].plot(tw, wi[:, 2] - 10, label="z - 10")
axs[2].set_title("hover in wind 4.5 m/s, turbulence 0.8 m/s")
axs[2].set_xlabel("time (s)")
axs[2].set_ylabel("m")
axs[2].legend(fontsize=7)
for a in axs:
    a.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "phase1_uav_tracker.png"), dpi=160)
plt.close(fig)

with open(os.path.join(OUT, "e02_uav.json"), "w") as f:
    json.dump(res, f, indent=1)
print(json.dumps(res, indent=1))
