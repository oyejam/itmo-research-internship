"""
make_result_figures.py - report figures that are redrawn from the stored result files.

  fig_phase2_confirm.png   tight and standard success of F0, S (rho 0.2), R-AR and R-hold in the Phase 2 confirmation
  fig_phase2_horizon.png   not drawn (the horizon cells are a table in the report)

The Phase 3 figures come from experiments/e14_report3.py. Usage: python report/make_result_figures.py
"""
import json
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
DST = os.path.join(HERE, "figures")


def phase2_confirm():
    d = json.load(open(os.path.join(ROOT, "results", "phase2", "e07_confirm.json")))["cells"]
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, hs in zip(axs, (2.0, 3.0)):
        items = [("F0", "F0_Hs%.1f" % hs, "0.55"), ("S, rho 0.2", "S_rho0.2_Hs%.1f" % hs, "C2"),
                 ("R-AR", "ar_Hs%.1f" % hs, "C0"), ("R-hold", "hold_Hs%.1f" % hs, "C3")]
        names, vals, lo, hi, cols = [], [], [], [], []
        for name, label, col in items:
            if label not in d:
                continue
            s = d[label]["describe"]["success"]["tight"]
            names.append(name)
            vals.append(100 * s["rate"])
            lo.append(100 * (s["rate"] - s["ci"][0]))
            hi.append(100 * (s["ci"][1] - s["rate"]))
            cols.append(col)
        ax.bar(names, vals, yerr=[lo, hi], color=cols, capsize=3, width=0.6)
        ax.set_title("Hs %.1f m, 500 landings" % hs)
        ax.set_ylim(0, 105)
        ax.grid(axis="y", alpha=0.3)
    axs[0].set_ylabel("tight success (%), 95 % interval")
    fig.tight_layout()
    fig.savefig(os.path.join(DST, "fig_phase2_confirm.png"), dpi=160)
    plt.close(fig)


def phase6_coverage():
    """Coverage of the heave rate at a lead of 1 s over a sliding window of 10 s, 200 flights per cell and method (Phase 6, part A)."""
    import numpy as np
    sys_path = os.path.join(ROOT, "experiments")
    import sys
    sys.path.insert(0, sys_path)
    sys.path.insert(0, ROOT)
    from e22_changing_coverage import CELLS, NBLOCKS, T_C
    src = os.path.join(ROOT, "results", "phase6", "partA")
    arms = (("P", "adaptive (P)", "C0", "-"), ("B2", "Gaussian (B2)", "C1", "--"), ("Pf", "fixed level (Pf)", "C2", ":"),
            ("B4old", "table of the old sea (B4old)", "0.45", "-."))
    win = 10
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.9), sharey=True)
    for ax, cell, title in zip(axs, ("R10", "F10"), ("calm to rough (R10)", "rough to calm (F10)")):
        ramp = CELLS[cell][2]
        ax.axvspan(T_C, T_C + ramp, color="0.88", label="change of sea")
        ax.axhspan(0.85, 0.95, color="C2", alpha=0.10, label="0.85 to 0.95")
        for m, name, col, ls in arms:
            sc = ms = 0
            for k in range(NBLOCKS):
                with np.load(os.path.join(src, "%s_%s_b%d.npz" % (cell, m, k))) as z:
                    sc = sc + z["ts_sc"][:, 1, :].sum(axis=0).astype(float)
                    ms = ms + z["ts_miss"][:, 1, :].sum(axis=0).astype(float)
            cs, cm = np.concatenate([[0.0], np.cumsum(sc)]), np.concatenate([[0.0], np.cumsum(ms)])
            ends = np.arange(win, 151)
            cov = 1.0 - (cm[ends] - cm[ends - win]) / np.maximum(cs[ends] - cs[ends - win], 1.0)
            ax.plot(ends, cov, ls, color=col, lw=1.6, label=name)
        ax.axhline(0.90, color="k", lw=0.8)
        ax.set_title(title)
        ax.set_xlabel("time since take-off of the flight (s)")
        ax.set_xlim(0, 150)
        ax.set_ylim(0.3, 1.02)
        ax.grid(alpha=0.3)
    axs[0].set_ylabel("coverage, heave rate, lead 1 s")
    axs[1].legend(loc="lower right", fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(DST, "fig_phase6_coverage.png"), dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    os.makedirs(DST, exist_ok=True)
    phase2_confirm()
    phase6_coverage()
    print("done")
