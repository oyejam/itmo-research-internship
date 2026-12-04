"""
make_figures_board.py - figures for the board measurements (thesis Section 5.6.7).

Needs results/board/*.csv (board runs), results/emu/<variant>_f103.json and
results/board_summary.json (docs/make_board_summary.py). Writes
  fig15_board_step_time.png     solve time of every step on the board, by mission phase, three firmwares
  fig16_board_vs_emulator.png   emulator against board, step by step (steps 1 to 129)
  fig17_time_vs_iterations.png  solve time against active-set iterations, with the fitted cost model
to docs/figures/ and thesis/figures/.
"""
import csv
import json
import os
import shutil

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
RES = os.path.join(ROOT, "results")
FIG = os.path.join(HERE, "figures")
THESIS_FIG = os.path.join(ROOT, "thesis", "figures")
os.makedirs(FIG, exist_ok=True)
os.makedirs(THESIS_FIG, exist_ok=True)
HZ = 72e6
DT = 0.1
BUDGET = 100.0
NAMES = {"baseline": "original solver", "fast": "structured solver", "con": "constrained solver"}
MODES = ["GET_ALTITUDE", "APPROACH", "TRACKING", "TRACKING_STABLE", "DESCENT", "FLARE"]
MODE_COL = dict(zip(MODES, ["#7f7f7f", "#1f77b4", "#2ca02c", "#17becf", "#ff7f0e", "#d62728"]))


def save(fig, name):
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, name), dpi=140)
    plt.close(fig)
    shutil.copyfile(os.path.join(FIG, name), os.path.join(THESIS_FIG, name))


STEM = {"baseline": "baseline", "fast": "fast", "con": "constrained"}   # file names: "con" is a reserved device name on Windows


def load(name):
    with open(os.path.join(RES, "board", STEM[name] + ".csv"), newline="") as fh:
        rows = list(csv.DictReader(fh))
    return (np.array([r["mode"] for r in rows]), np.array([float(r["solve_ms"]) for r in rows]),
            np.array([int(r["iters"]) for r in rows]))


def fig15():
    fig, ax = plt.subplots(3, 1, figsize=(8.2, 6.6), sharey=True)
    for a, name in zip(ax, ("baseline", "fast", "con")):
        mode, ms, _ = load(name)
        t = np.arange(len(ms)) * DT
        for m in MODES:
            s = mode == m
            if s.any():
                a.scatter(t[s], ms[s], s=7, color=MODE_COL[m], label=m.replace("_", " ").lower())
        a.axhline(BUDGET, color="k", ls="--", lw=1.1, label="100 ms budget")
        a.set_yscale("log")
        a.set_ylim(30, 4e4)
        a.set_ylabel("solve time [ms]")
        a.set_title(f"{NAMES[name]}: {np.sum(ms < BUDGET)} of {len(ms)} steps inside 100 ms", fontsize=10, loc="left")
        a.grid(True, which="both", alpha=0.25)
    ax[-1].set_xlabel("mission time [s]")
    h, l = ax[0].get_legend_handles_labels()
    h2, l2 = ax[-1].get_legend_handles_labels()
    seen = dict(zip(l + l2, h + h2))
    fig.legend(seen.values(), seen.keys(), loc="lower center", ncol=7, fontsize=7.5, markerscale=1.8, frameon=False)
    fig.subplots_adjust(bottom=0.1)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(os.path.join(FIG, "fig15_board_step_time.png"), dpi=140)
    plt.close(fig)
    shutil.copyfile(os.path.join(FIG, "fig15_board_step_time.png"), os.path.join(THESIS_FIG, "fig15_board_step_time.png"))


def fig16(summary):
    kappa = summary["kappa_m3"]
    fig, ax = plt.subplots(1, 3, figsize=(10.5, 3.9))
    for a, name in zip(ax, ("baseline", "fast", "con")):
        e = summary["runs"][name]["emulator"]
        rows = json.load(open(os.path.join(RES, "emu", f"{e['variant']}_f103.json")))["rows"]
        ems = np.array([r[3] for r in rows], float) / HZ * 1e3 * kappa
        _, ms, _ = load(name)
        k = min(len(ems), len(ms) - 1)
        b = ms[1:1 + k]
        a.scatter(ems[:k], b, s=9, color="C0", alpha=0.8)
        lo, hi = min(ems[:k].min(), b.min()) * 0.8, max(ems[:k].max(), b.max()) * 1.25
        a.plot([lo, hi], [lo, hi], color="k", lw=1, label="board = emulator")
        a.set_xscale("log")
        a.set_yscale("log")
        a.set_xlim(lo, hi)
        a.set_ylim(lo, hi)
        for axis in (a.xaxis, a.yaxis):
            axis.set_minor_formatter(matplotlib.ticker.NullFormatter())
            axis.set_major_locator(matplotlib.ticker.LogLocator(base=10, numticks=6))
        a.set_xlabel("emulator [ms]")
        a.set_title(f"{NAMES[name]}\nmean ratio {e['ratio']:.2f}, median error {100 * e['median_abs_rel_err']:.0f} %",
                    fontsize=9)
        a.grid(True, which="both", alpha=0.25)
    ax[0].set_ylabel("board [ms]")
    ax[0].legend(fontsize=8, loc="upper left")
    save(fig, "fig16_board_vs_emulator.png")


def fig17(summary):
    fig, ax = plt.subplots(figsize=(7.2, 4.6))
    cols = {"baseline": "C0", "fast": "C1", "con": "C2"}
    for name in ("baseline", "fast", "con"):
        _, ms, it = load(name)
        f = summary["runs"][name]["fit"]
        ax.scatter(it, ms, s=8, color=cols[name], alpha=0.55)
        xs = np.logspace(0, np.log10(it.max()), 200)         # a straight line in linear axes is curved in log axes
        ax.plot(xs, f["fixed_ms"] + f["per_iter_ms"] * xs, color=cols[name], lw=1.6,
                label=f"{NAMES[name]}: {f['fixed_ms']:.0f} ms + {f['per_iter_ms']:.1f} ms per iteration")
    ax.axhline(BUDGET, color="k", ls="--", lw=1.1)
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("active-set iterations in the step")
    ax.set_ylabel("solve time on the board [ms]")
    ax.grid(True, which="both", alpha=0.25)
    ax.legend(fontsize=8, loc="upper left")
    save(fig, "fig17_time_vs_iterations.png")


if __name__ == "__main__":
    summary = json.load(open(os.path.join(RES, "board_summary.json")))
    fig15()
    fig16(summary)
    fig17(summary)
    print("figures written")
