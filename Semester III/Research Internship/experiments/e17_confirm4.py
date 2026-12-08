"""
e17_confirm4.py - Phase 4 confirmation cells (PHASE4_PROTOCOL.md, sections 3 and 6). Run after e16_tune4.py.

Catamaran, plant R5. Nine arms:
    F0    perfect forecast, no constraint
    B1    R-AR, no constraint
    P     R-AR, adaptive conformal margin (the Phase 3 arm, lam 1)
    C03   R-AR, constant relative speed limit of 0.3 m/s, no uncertainty
    B1xy  R-AR for heave, roll, pitch; exact x, y, yaw; no constraint
    Ps    adaptive conformal margin scaled by lam
    B2s   Gaussian margin scaled by lam
    B4s   constant table of Phase 3 scaled by lam
    Pf    the same as Ps with a fixed level (gamma 0: the radius is the rolling empirical quantile at the 90 % level, no adaptation)
Hs 2.0 and 3.0 m: 500 landings, seeds 4000 to 4499 (the cells of the decisions). Hs 4.0 m: 200 landings, seeds 4000 to 4199 (descriptive).
The cells are fixed by the protocol before the tuning. All arms run on the same seeds within a sea.

Output: results/phase4/confirm/<label>.json, one file per cell, skipped if present.
Usage:  python experiments/e17_confirm4.py [workers] [n_landings] [n_landings_hs4]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e05_screen import base, run_labelled
from e12_screen3 import tuned

SEED0 = 4000
TP = {2.0: 7.0, 3.0: 8.7, 4.0: 10.0}
META_KW = dict(protocol="PHASE4_PROTOCOL.md", phase3=True)
ARMS = ("F0", "B1", "P", "C03", "B1xy", "Ps", "B2s", "B4s", "Pf")


def tuning():
    with open(os.path.join(ROOT, "results", "phase4", "tuning.json")) as f:
        return json.load(f)


def lam_chosen():
    return tuning()["lam"]


def b4_table(hs, T):
    if hs == 4.0:
        return tuning()["b4_table_hs4"]
    return T["b4_tables"][str(hs)]


def cell4(arm, hs, T, lam):
    b = base(hs, TP[hs])
    common = dict(v_lim=T["v_lim"], v_floor=T["v_floor"], H_on=T["H_on"])
    ar = dict(kind="ar")
    aci = dict(common, method="aci", alpha=0.10, gamma=T["gamma"])
    if arm == "F0":
        return dict(b, forecaster="perfect")
    if arm == "B1":
        return dict(b, forecaster=ar)
    if arm == "B1xy":
        return dict(b, forecaster=dict(kind="ar_xy"))
    if arm == "P":
        return dict(b, forecaster=ar, uncertainty=aci)
    if arm == "C03":
        assert T["v_floor"] == 0.3, "C03 is defined as a constant limit equal to the floor of Phase 3"
        return dict(b, forecaster=ar, uncertainty=dict(common, method="zero", v_lim=0.3))
    if arm == "Ps":
        return dict(b, forecaster=ar, uncertainty=dict(aci, lam=lam))
    if arm == "Pf":
        return dict(b, forecaster=ar, uncertainty=dict(aci, gamma=0.0, lam=lam))
    if arm == "B2s":
        return dict(b, forecaster=ar, uncertainty=dict(common, method="gauss", alpha=0.10, lam=lam))
    if arm == "B4s":
        return dict(b, forecaster=ar, uncertainty=dict(common, method="const", table=b4_table(hs, T), lam=lam))
    raise ValueError(arm)


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 500
    n4 = int(sys.argv[3]) if len(sys.argv) > 3 else 200
    T, lam = tuned(), lam_chosen()
    outdir = os.path.join(ROOT, "results", "phase4", "confirm")
    os.makedirs(outdir, exist_ok=True)
    for hs, m in ((2.0, n), (3.0, n), (4.0, n4)):
        seeds = list(range(SEED0, SEED0 + m))
        for arm in ARMS:
            run_labelled("%s_Hs%.1f" % (arm, hs), cell4(arm, hs, T, lam), seeds, outdir, workers, meta_kw=META_KW)


if __name__ == "__main__":
    main()
