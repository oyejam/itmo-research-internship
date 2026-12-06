"""
e03_report.py - tables and figures from results/phase1/e03_ladder.json

Writes results/phase1/e03_table.md and figures/phase1_ladder.png
Run:  python experiments/e03_report.py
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

with open(os.path.join(ROOT, "results", "phase1", "e03_ladder.json")) as f:
    res = json.load(f)
cells = res["cells"]
n = res["n"]

NAMES = {
    "R0": "R0 linear plant, 3 Gerstner waves",
    "R1": "R1 linear plant, JONSWAP sea",
    "R2": "R2 nonlinear, ideal rotors, no drag",
    "R3": "R3 + rotor lag",
    "R4": "R4 + drag",
    "R5": "R5 + wind",
    "R6": "R6 + measurement noise",
    "H": "H  R2 without heading frame",
}
SEAS = [0.5, 1.0, 2.0, 3.0]


def label(rung, hs):
    return rung if rung == "R0" else f"{rung}_Hs{hs}"


rows = []
lines = ["| Rung | Hs (m) | Landed | Paper criteria | Strict criteria | Median position error (m) | Median tilt mismatch (deg) | Median speed along deck normal (m/s) | Mean time (s) |",
         "|---|---|---|---|---|---|---|---|---|"]
for rung in NAMES:
    for hs in ([None] if rung == "R0" else SEAS):
        c = cells.get(label(rung, hs))
        if c is None:
            continue
        s = c["summary"]
        pp, ps = s["ok_paper"], s["ok_strict"]
        lines.append("| %s | %s | %d/%d | %d/%d (%.0f to %.0f %%) | %d/%d (%.0f to %.0f %%) | %.3f | %.2f | %.2f | %.1f |" % (
            NAMES[rung], "-" if hs is None else hs, s["landed"], s["n"],
            pp["k"], s["n"], 100 * pp["ci"][0], 100 * pp["ci"][1],
            ps["k"], s["n"], 100 * ps["ci"][0], 100 * ps["ci"][1],
            s.get("pos_dev", {}).get("median", np.nan), np.degrees(s.get("tilt", {}).get("median", np.nan)),
            s.get("vn", {}).get("median", np.nan), s.get("time", np.nan)))
with open(os.path.join(ROOT, "results", "phase1", "e03_table.md"), "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))

fig, axs = plt.subplots(1, 2, figsize=(11, 3.8), sharey=True)
for ax, key, title in ((axs[0], "ok_paper", "paper criteria"), (axs[1], "ok_strict", "strict criteria")):
    for i, rung in enumerate(NAMES):
        if rung == "R0":
            continue
        xs, ys, lo, hi = [], [], [], []
        for j, hs in enumerate(SEAS):
            c = cells.get(label(rung, hs))
            if c is None:
                continue
            r = c["summary"][key]
            xs.append(j + 0.09 * (i - 3.5))
            ys.append(100 * r["rate"])
            lo.append(100 * (r["rate"] - r["ci"][0]))
            hi.append(100 * (r["ci"][1] - r["rate"]))
        if xs:
            ax.errorbar(xs, ys, yerr=[lo, hi], fmt="o", ms=4, capsize=2, label=NAMES[rung][:2].strip())
    c0 = cells.get("R0")
    if c0:
        ax.axhline(100 * c0["summary"][key]["rate"], color="k", ls=":", lw=0.8)
    ax.set_xticks(range(len(SEAS)))
    ax.set_xticklabels([f"Hs {h} m" for h in SEAS])
    ax.set_title(title)
    ax.set_ylim(80, 102)
    ax.grid(alpha=0.3)
axs[0].set_ylabel(f"success rate, % of {n} landings (95 % interval)")
axs[0].legend(fontsize=7, ncol=3)
fig.tight_layout()
fig.savefig(os.path.join(ROOT, "figures", "phase1_ladder.png"), dpi=160)
