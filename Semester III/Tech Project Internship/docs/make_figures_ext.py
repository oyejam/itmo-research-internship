"""
make_figures_ext.py - figures for the constraint, real-time and learned warm-start chapters.

Reads the Monte Carlo dumps and summaries in results/ and the emulator summary in
results/emu/, and writes
  fig7_constraint_peaks.png    peak tilt and body rate per landing, four controllers
  fig8_tilt_timeseries.png     roll and pitch over one landing, three controllers
  fig9_ops_per_step.png        multiply-adds per step by solver variant
  fig10_iteration_tail.png     tail of the iteration count per step
  fig11_platform_time.png      per-step time on the three emulated cores
  fig12_budget_curves.png      landing success and tilt peak against iteration budget
  fig13_net_accuracy.png       warm-start network accuracy against width
  fig14_dagger_rounds.png      effect of the data-aggregation rounds
to docs/figures/ and thesis/figures/.

Run after tests/mc_eval.py (with --dump) and emu/analyze.py.
"""
import glob
import json
import os
import shutil
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RES = os.path.join(ROOT, "results")
FIG = os.path.join(HERE, "figures")
THESIS_FIG = os.path.join(ROOT, "thesis", "figures")
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, os.path.join(ROOT, "tests"))
os.makedirs(FIG, exist_ok=True)
os.makedirs(THESIS_FIG, exist_ok=True)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, name), dpi=140)
    plt.close(fig)
    if os.path.isdir(THESIS_FIG):
        shutil.copyfile(os.path.join(FIG, name), os.path.join(THESIS_FIG, name))


def dump(prefix, key):
    c = glob.glob(os.path.join(RES, f"{prefix}__{key}.npz"))
    if not c:
        raise FileNotFoundError(f"{prefix}__{key}.npz")
    return np.load(c[0])


def js(name):
    return json.load(open(os.path.join(RES, name + ".json")))


def fig7():
    ctl = [("paper QP\nN=20", "paper_QP__soft_constraints__N_20"),
           ("paper QP\nN=14", "paper_QP__soft_constraints__N_14"),
           ("condensed,\nno constraints", "condensed_QP__no_constraints__Sem_III_"),
           ("condensed +\npenalty", "condensed_QP___penalty__1e5__0_7_")]
    data = [dump("reference", k)["peak"] for _, k in ctl]
    fig, ax = plt.subplots(1, 2, figsize=(9, 4.2))
    for a, col, lim, lab in ((ax[0], 0, 45.0, "peak roll or pitch [deg]"), (ax[1], 3, 2.0, "peak body rate [rad/s]")):
        a.boxplot([d[:, col] for d in data], tick_labels=[c[0] for c in ctl], showfliers=True,
                  flierprops=dict(marker=".", markersize=3))
        a.axhline(lim, color="C3", ls="--", lw=1.3, label=f"limit {lim:g}")
        a.set_yscale("log")
        a.set_ylabel(lab)
        a.grid(alpha=0.3, which="both")
        a.legend(loc="upper left")
        a.tick_params(axis="x", labelsize=8)
    save(fig, "fig7_constraint_peaks.png")


def fig8():
    import mpc_oracle as O
    import fastlib as F
    p = O.default_params(); p["mpc"]["N"] = F.N
    model = O.build_model(p); pred = O.build_prediction(model, p)
    trial = 3003
    rng = np.random.RandomState(trial)
    x0 = np.zeros(12); x0[0:3] = [-42 + 5 * rng.randn(), -18 + 3 * rng.randn(), 2.0]

    def fly(solver):
        sm = O.StateMachine(p); x = x0.copy(); uPrev = np.zeros(4)
        umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(4); umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(4)
        solver.reset(); T, R = [], []
        for k in range(p["sim"]["maxSteps"]):
            t = k * 0.1
            usv = O.gerstner_usv(t, p, trial); mode = sm.update(t, x, usv)
            if mode == "LANDED":
                break
            dd = x[2] - usv["position"][2]
            ref = O.reference_trajectory(x, O.usv_prediction(t, p, trial), mode, p).reshape(-1)
            du = solver.step(x, uPrev, ref, mode, dd, 4000)
            uPrev = np.clip(uPrev + du, umin, umax)
            x = model["A"] @ x + model["B"] @ uPrev
            x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
            T.append(t); R.append(np.degrees(x[3:5]))
        return np.array(T), np.array(R)

    class Oracle:
        def reset(self): pass
        def step(self, x, u, ref, mode, dd, cap): return O.solve_full_soft_qp(p, pred, x, u, ref, mode, dd)

    runs = [("condensed, no constraints", F.Fast(64, F.WS_SHIFT), "C3"),
            ("condensed + penalty", F.Fast(64, F.WS_SHIFT, rho=1e5, margin=0.7), "C0"),
            ("paper QP (N=14)", Oracle(), "C2")]
    fig, ax = plt.subplots(2, 1, figsize=(8, 5.6), sharex=True)
    for name, s, c in runs:
        T, R = fly(s)
        for i, lab in enumerate(("roll", "pitch")):
            ax[i].plot(T, R[:, i], color=c, lw=1.1, label=name)
            ax[i].set_ylabel(f"{lab} [deg]")
    for a in ax:
        a.axhline(45, color="k", ls=":", lw=1); a.axhline(-45, color="k", ls=":", lw=1)
        a.set_yscale("symlog", linthresh=50); a.grid(alpha=0.3)
    ax[0].legend(loc="upper right", fontsize=8)
    ax[1].set_xlabel("time [s]")
    save(fig, "fig8_tilt_timeseries.png")


def fig9():
    w = js("warmstart"); c = js("constrained")
    items = [("baseline\n(form H)", w["baseline (form H, prev start)"]),
             ("structured", w["fast64 prev start"]),
             ("structured\n+ shift", w["fast64 shifted start"]),
             ("constrained\n(penalty)", c["penalty rho=1e+05 margin=0.7"])]
    x = np.arange(len(items))
    fig, ax = plt.subplots(figsize=(7.5, 4.3))
    ax.bar(x - 0.25, [d["mac_mean"] for _, d in items], 0.25, label="mean")
    ax.bar(x, [d["mac_p99"] for _, d in items], 0.25, label="99th percentile")
    ax.bar(x + 0.25, [d["mac_max"] for _, d in items], 0.25, label="maximum")
    ax.set_xticks(x); ax.set_xticklabels([n for n, _ in items])
    ax.set_yscale("log"); ax.set_ylabel("multiply-adds per step [thousands]")
    ax.grid(alpha=0.3, axis="y", which="both"); ax.legend()
    save(fig, "fig9_ops_per_step.png")


def fig10():
    sets = [("baseline", "warmstart", "baseline__form_H__prev_start_", "C7"),
            ("structured, shifted start", "warmstart", "fast64_shifted_start", "C0"),
            ("constrained, shifted start", "pdas", "constrained__primal_only", "C3")]
    fig, ax = plt.subplots(figsize=(7, 4.3))
    for name, pre, key, col in sets:
        it = dump(pre, key)["steps"][:, 1]
        v = np.sort(it)
        ax.plot(v, 1.0 - np.arange(1, len(v) + 1) / len(v) + 1e-6, color=col, label=name, lw=1.4)
    ax.set_xscale("log"); ax.set_yscale("log")
    ax.set_xlabel("active-set iterations in a step"); ax.set_ylabel("share of steps needing more")
    ax.grid(alpha=0.3, which="both"); ax.legend()
    save(fig, "fig10_iteration_tail.png")


def fig11():
    s = json.load(open(os.path.join(RES, "emu", "summary.json")))
    rows = s["rows"]
    groups = [("Cortex-M3\n72 MHz", "f103"), ("Cortex-M4F\n168 MHz", "f407"), ("Cortex-M7\n216 MHz", "f746")]
    variants = [("baseline", "baseline", "C7"), ("structured+shift", "fast64_shift", "C0"),
                ("constrained, full solve", "con64_shift", "C3"),
                ("constrained + net, 3 its", "con64_net256_c3", "C2")]
    fig, ax = plt.subplots(figsize=(9, 4.6))
    w = 0.2
    for j, (lab, v, col) in enumerate(variants):
        xs, ys, lo, hi = [], [], [], []
        for i, (_, t) in enumerate(groups):
            r = [r for r in rows if r["variant"] == v and r["target"] == t]
            if not r:
                continue
            r = r[0]
            mean, mx = r["mean_ms"], r["max_ms"]
            xs.append(i + (j - 1.5) * w)
            ys.append(mean)
            lo.append(0.0)
            hi.append(mx - mean)
        ax.bar(xs, ys, w, color=col, label=lab, yerr=[lo, hi], capsize=2, ecolor="0.35")
    ax.axhline(100, color="k", lw=1.5, ls="--", label="100 ms budget (10 Hz)")
    ax.set_yscale("log")
    ax.set_xticks(range(3)); ax.set_xticklabels([g[0] for g in groups])
    ax.set_ylabel("time per step [ms], mean with maximum")
    ax.grid(alpha=0.3, axis="y", which="both"); ax.legend(fontsize=8, loc="upper right")
    save(fig, "fig11_platform_time.png")


def fig12():
    d = js("learned_final")
    caps = [2, 5, 10, 20, 40, 100]
    def get(prefix):
        return [d[f"{prefix} cap={c}"] for c in caps]
    shift, net = get("shift  "), get("best-of-two")
    fig, ax = plt.subplots(1, 2, figsize=(9.5, 4.1))
    for rows, lab, col in ((shift, "shifted previous solution", "C7"), (net, "learned start (best of two)", "C0")):
        ax[0].plot(caps, [r["success"] * 100 for r in rows], "o-", color=col, label=lab)
        ax[1].plot(caps, [r["peak_rp_deg_p50"] for r in rows], "o-", color=col, label=lab)
    ax[0].set_ylabel("landings completed [%]"); ax[1].set_ylabel("median peak tilt per landing [deg]")
    ax[1].axhline(45, color="C3", ls="--", lw=1.2, label="tilt limit 45 deg")
    ax[1].set_yscale("log")
    for a in ax:
        a.set_xscale("log"); a.set_xlabel("inner iterations allowed per step"); a.grid(alpha=0.3, which="both")
    ax[0].legend(fontsize=8)
    save(fig, "fig12_budget_curves.png")


def fig13():
    s = json.load(open(os.path.join(ROOT, "ml", "runs", "r3", "summary.json")))
    names = list(s)
    fig, ax = plt.subplots(figsize=(7, 4.2))
    x = np.arange(len(names))
    ax.bar(x - 0.2, [s[n]["val_rmse"] for n in names], 0.4, label="all validation steps")
    ax.bar(x + 0.2, [s[n]["hard_rmse"] for n in names], 0.4, label="hard transition steps")
    ax.axhline(0.8558, color="C3", ls="--", lw=1.2, label="shifted previous solution, hard steps")
    ax.set_xticks(x); ax.set_xticklabels([f"{n}\n{s[n]['params'] // 1000}k par." for n in names])
    ax.set_ylabel("RMSE of the input increments (normalised)")
    ax.grid(alpha=0.3, axis="y"); ax.legend(fontsize=8)
    save(fig, "fig13_net_accuracy.png")


def fig14():
    rounds = [("expert data only", "learned_r1_256x2"), ("+ round 1", "learned_r2_256x2"), ("+ round 2", "learned_r3_256x2")]
    caps = [2, 5, 10, 20]
    fig, ax = plt.subplots(figsize=(7, 4.2))
    for (lab, f), col in zip(rounds, ("C7", "C1", "C0")):
        d = js(f)
        key = "best-of-two" if f != "learned_r1_256x2" else "net    "
        ys = []
        for c in caps:
            k = f"{key} cap={c}"
            ys.append(d[k]["success"] * 100 if k in d else np.nan)
        ax.plot(caps, ys, "o-", color=col, label=lab)
    ax.set_xscale("log"); ax.set_xlabel("inner iterations allowed per step")
    ax.set_ylabel("landings completed [%]"); ax.grid(alpha=0.3, which="both"); ax.legend()
    save(fig, "fig14_dagger_rounds.png")


if __name__ == "__main__":
    for fn in (fig7, fig8, fig9, fig10, fig11, fig12, fig13, fig14):
        try:
            fn()
            print("ok", fn.__name__)
        except Exception as e:      # keep going so one missing input does not block the rest
            print("skipped", fn.__name__, "->", repr(e)[:150])
