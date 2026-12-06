"""
e12_screen3.py - Phase 3 screening cells (PHASE3_PROTOCOL.md, sections 6 and 7). Run after e11_tune.py.

Plant R5, B0 with the R-AR forecaster, seeds 2000 to 2099. Arms (section 6):
    C0   deck-relative speed limit, margin 0
    B2   Gaussian margin from the running error
    B4   constant margin (the table of e11, per sea)
    P    adaptive conformal margin
    PM   P with the Mondrian regimes (screening ablation only)
    Pvt  P with the tilt limit as well (4 degrees minus the radius, floor 1 degree)
Cells: all six at Hs 2.0 and 3.0 (target coverage 0.90); the frontier at Hs 3.0 (P and B2 at target
coverage 0.5, 0.7, 0.95, 0.99, B4 scaled to the mean margin of each P); C0, B2 and P on the monohull
at Hs 3.0. F0 and B1 are the Phase 2 cells on the same seeds and are not run again.

Output: results/phase3/screen/<label>.json, one file per cell, skipped if present.
Usage:  python experiments/e12_screen3.py [workers] [n_landings]
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e05_screen import base, run_labelled

TP = {2.0: 7.0, 3.0: 8.7}
ALPHAS = (0.5, 0.3, 0.05, 0.01)                  # the frontier, besides the main 0.10
META_KW = dict(protocol="PHASE3_PROTOCOL.md", phase3=True)


def tuned():
    with open(os.path.join(ROOT, "results", "phase3", "tuning.json")) as f:
        return json.load(f)


def unc_for(arm, hs, T, alpha=0.10, scale=1.0):
    common = dict(v_lim=T["v_lim"], v_floor=T["v_floor"], H_on=T["H_on"])
    P = dict(common, method="aci", alpha=alpha, gamma=T["gamma"])
    if arm == "C0":
        return dict(common, method="zero")
    if arm == "B2":
        return dict(common, method="gauss", alpha=alpha)
    if arm == "B4":
        return dict(common, method="const", table=T["b4_tables"][str(hs)], scale=scale)
    if arm == "P":
        return P
    if arm == "PM":
        return dict(P, mondrian=True)
    if arm == "Pvt":
        return dict(P, tilt=True, a_lim=float(np.deg2rad(4.0)), a_floor=float(np.deg2rad(1.0)))
    raise ValueError(arm)


def cell_for(arm, hs, T, vessel="catamaran", **kw):
    c = dict(base(hs, TP[hs]), forecaster=dict(kind="ar"), uncertainty=unc_for(arm, hs, T, **kw))
    c["vessel"] = vessel
    return c


def mean_radius_vz(path):
    """Landing-phase mean radius of the heave rate, averaged over the leads and the landings (weighted by steps)."""
    L = json.load(open(path))["landings"]
    num = sum(np.mean(np.array(x["cal"]["radius_landing_mean"])[:, 1]) * x["cal"]["landing_steps"] for x in L)
    den = sum(x["cal"]["landing_steps"] for x in L)
    return num / max(den, 1)


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    seeds = list(range(2000, 2000 + n))
    T = tuned()
    outdir = os.path.join(ROOT, "results", "phase3", "screen")
    os.makedirs(outdir, exist_ok=True)

    def go(label, cell):
        run_labelled(label, cell, seeds, outdir, workers, meta_kw=META_KW)

    for hs in (2.0, 3.0):
        for arm in ("C0", "B2", "B4", "P", "PM", "Pvt"):
            go("%s_Hs%.1f" % (arm, hs), cell_for(arm, hs, T))
    for a in ALPHAS:
        go("P_a%g_Hs3.0" % a, cell_for("P", 3.0, T, alpha=a))
        go("B2_a%g_Hs3.0" % a, cell_for("B2", 3.0, T, alpha=a))
    table_mean = float(np.mean(np.array(T["b4_tables"]["3.0"])[:, 1]))
    for a in ALPHAS:
        s = mean_radius_vz(os.path.join(outdir, "P_a%g_Hs3.0.json" % a)) / table_mean
        go("B4_a%g_Hs3.0" % a, cell_for("B4", 3.0, T, scale=float(s)))
    for arm in ("C0", "B2", "P"):
        go("%s_mono_Hs3.0" % arm, cell_for(arm, 3.0, T, vessel="monohull"))


if __name__ == "__main__":
    main()
