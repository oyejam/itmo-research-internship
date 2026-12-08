"""
e16_tune4.py - Phase 4 tuning (PHASE4_PROTOCOL.md, section 5). Done once, on the tuning seeds only (6300 to 6329).

B1 (R-AR, no constraint) and arm Ps (adaptive conformal margin scaled by lam) on the catamaran at Hs 3.0, for lam in
{0.1, 0.2, 0.3}; the other settings of the margin are those of Phase 3 (results/phase3/tuning.json). Choose the lam with the
highest tight-level success among those whose mean landing time is at most 15 % above that of B1 (relaxed to 25 % if none
qualifies; the relaxation is printed and must be logged). Ties go to the shorter landing time.

The table of arm B4s at Hs 4.0 m (the sea that Phase 3 did not have) is the landing-phase mean radius of arm P of Phase 3 (lam 1) on the
same tuning seeds at Hs 4.0 m, built the same way as the tables of Phase 3. It is stored with the choice of lam.

Output: results/phase4/tuning/<cell>.json, results/phase4/tuning.json (the choice)
Usage:  python experiments/e16_tune4.py [workers]
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from landing import stats
from landing.montecarlo import run_cell
from e05_screen import base
from e12_screen3 import tuned
from _meta import meta

SEEDS = list(range(6300, 6330))
LAMS = (0.1, 0.2, 0.3)
OUT = os.path.join(ROOT, "results", "phase4", "tuning")
META_KW = ("PHASE4_PROTOCOL.md", True)


TP = {2.0: 7.0, 3.0: 8.7, 4.0: 10.0}


def ps_cell(T, lam, hs=3.0):
    unc = dict(method="aci", alpha=0.10, gamma=T["gamma"], v_lim=T["v_lim"], v_floor=T["v_floor"], H_on=T["H_on"], lam=lam)
    return dict(base(hs, TP[hs]), forecaster=dict(kind="ar"), uncertainty=unc)


def run(label, cell, workers):
    path = os.path.join(OUT, label + ".json")
    if os.path.exists(path):
        return json.load(open(path))["landings"]
    t0 = time.time()
    res = run_cell(cell, SEEDS, workers)
    with open(path, "w") as f:
        json.dump(dict(label=label, cell=cell, seeds=[SEEDS[0], SEEDS[-1]], meta=meta(*META_KW),
                       wall_s=time.time() - t0, landings=res), f)
    return res


def score(landings):
    tight = stats.success_rate(landings, "tight")["rate"]
    t = [r["steps"] * 0.1 for r in landings if r["outcome"] == "landed"]
    return tight, float(np.mean(t)) if t else float("inf")


def choose(rows, t_b1, limit):
    ok = [r for r in rows if r["time"] <= limit * t_b1]
    if not ok:
        return None
    return sorted(ok, key=lambda r: (-r["tight"], r["time"]))[0]


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    os.makedirs(OUT, exist_ok=True)
    T = tuned()
    b1 = run("B1_Hs3.0", dict(base(3.0, 8.7), forecaster=dict(kind="ar")), workers)
    tight_b1, t_b1 = score(b1)
    print("B1 on the tuning seeds: tight %.2f, mean landing time %.1f s" % (tight_b1, t_b1), flush=True)
    rows = []
    for lam in LAMS:
        r = run("Ps_lam%g_Hs3.0" % lam, ps_cell(T, lam), workers)
        tight, t = score(r)
        fs = np.mean([x["cal"]["floor_share"][9] for x in r if x.get("cal") and "floor_share" in x["cal"]])
        rows.append(dict(lam=lam, tight=tight, time=t, floor_share_1s=float(fs)))
        print("lam %.1f  tight %.2f  time %.1f s  share at the floor at 1 s %.2f" % (lam, tight, t, fs), flush=True)
    relaxed = False
    pick = choose(rows, t_b1, 1.15)
    if pick is None:
        relaxed = True
        pick = choose(rows, t_b1, 1.25)
        print("NO LAM WITHIN 15 %: the limit is relaxed to 25 % (to be logged in the protocol)", flush=True)
    if pick is None:
        raise SystemExit("no lam within 25 % either: stop and look at the landings")
    print("chosen lam %g" % pick["lam"], flush=True)
    # the B4s table at Hs 4.0: landing-phase mean radius of P (lam 1) on the tuning seeds
    r4 = run("P_lam1_Hs4.0", ps_cell(T, 1.0, 4.0), workers)
    num, den = np.zeros((20, 4)), 0
    for x in r4:
        cc = x["cal"]
        num += np.array(cc["radius_landing_mean"]) * cc["landing_steps"]
        den += cc["landing_steps"]
    table4 = (num / max(den, 1)).tolist()
    print("Hs 4.0  B4 table, mean landing-phase radius of vz: lead 0.1 s %.3f, 1 s %.3f, 2 s %.3f" % (
        table4[0][1], table4[9][1], table4[19][1]), flush=True)
    out = dict(meta=meta(*META_KW), seeds=[SEEDS[0], SEEDS[-1]], b1=dict(tight=tight_b1, time=t_b1), grid=rows,
               relaxed_to_25_percent=relaxed, lam=pick["lam"], b4_table_hs4=table4)
    with open(os.path.join(ROOT, "results", "phase4", "tuning.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
