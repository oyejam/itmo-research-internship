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


if __name__ == "__main__":
    os.makedirs(DST, exist_ok=True)
    phase2_confirm()
    print("done")
