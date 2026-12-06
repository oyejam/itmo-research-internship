"""
e06_confirm.py - Phase 2 confirmation cells (PHASE2_PROTOCOL.md, section 7).

500 landings, seeds 3000 to 3499 (disjoint from the screening seeds 2000 to 2099), for F0,
R-hold and R-AR at Hs 2.0 and 3.0 (six cells), plus the synthetic level that was the first to
reach a 5 point difference in screening, in the sea where it first did so. That cell is read
from results/phase2/e07_screen.json, not chosen by hand.

Each cell goes to results/phase2/confirm/<label>.json and is skipped if its file exists.

Usage:  python experiments/e06_confirm.py [workers] [n_landings]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e05_screen import base, run_labelled
import e07_report

TP = {2.0: 7.0, 3.0: 8.7}
SEED0 = 3000


def cells():
    out = []
    for hs in (2.0, 3.0):
        out.append(("F0_Hs%.1f" % hs, dict(base(hs, TP[hs]), forecaster="perfect")))
        out.append(("hold_Hs%.1f" % hs, dict(base(hs, TP[hs]), forecaster=dict(kind="hold"))))
        out.append(("ar_Hs%.1f" % hs, dict(base(hs, TP[hs]), forecaster=dict(kind="ar"))))
    with open(os.path.join(ROOT, "results", "phase2", "e07_screen.json")) as f:
        screen = json.load(f)
    pick = e07_report.first_level_reaching_margin(screen["cells"])
    if pick is None:
        print("no synthetic level reached the margin in screening, no synthetic confirmation cell")
    else:
        label, rho, hs = pick
        print("synthetic confirmation cell from screening:", label)
        out.append((label, dict(base(hs, TP.get(hs, 5.0 if hs == 1.0 else 3.5)), forecaster=dict(kind="synthetic", rho=rho))))
    return out


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 500
    seeds = list(range(SEED0, SEED0 + n))
    outdir = os.path.join(ROOT, "results", "phase2", "confirm")
    os.makedirs(outdir, exist_ok=True)
    for label, cell in cells():
        run_labelled(label, cell, seeds, outdir, workers)


if __name__ == "__main__":
    main()
