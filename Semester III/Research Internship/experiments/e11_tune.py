"""
e11_tune.py - Phase 3 tuning (PHASE3_PROTOCOL.md, section 8). Done once, on the tuning seeds only
(6000 to 6029). It never reads the screening or confirmation seeds.

1. B1 (no constraint) and arm P (adaptive conformal margin, gamma 0.01) on the catamaran at Hs 3.0, for
   v_floor in {0.1, 0.2, 0.3} m/s and H_on in {2, 3, 4} m: choose the pair with the highest tight-level
   success among those whose mean landing time is at most 15 % above that of B1 (relaxed to 25 % if
   none qualifies; the relaxation is printed and must be logged). Ties go to the shorter landing time.
2. gamma in {0.005, 0.01, 0.02} for P at the chosen pair, same rule.
3. P at the chosen setting at Hs 2.0 and 3.0: the landing-phase mean radius of every channel and lead
   is the table of arm B4 for that sea.

Output: results/phase3/tuning/<cell>.json (landings of every cell), results/phase3/tuning.json (the choice)
Usage:  python experiments/e11_tune.py [workers]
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
from _meta import meta

SEEDS = list(range(6000, 6030))
V_LIM = 0.5                       # the normal speed limit of the tight level
FLOORS, H_ONS, GAMMAS = (0.1, 0.2, 0.3), (2.0, 3.0, 4.0), (0.005, 0.01, 0.02)
TP = {2.0: 7.0, 3.0: 8.7}
OUT = os.path.join(ROOT, "results", "phase3", "tuning")


def p_cell(hs, floor, h_on, gamma, alpha=0.10):
    unc = dict(method="aci", alpha=alpha, gamma=gamma, v_lim=V_LIM, v_floor=floor, H_on=h_on)
    return dict(base(hs, TP[hs]), forecaster=dict(kind="ar"), uncertainty=unc)


def run(label, cell, workers):
    path = os.path.join(OUT, label + ".json")
    if os.path.exists(path):
        return json.load(open(path))["landings"]
    t0 = time.time()
    res = run_cell(cell, SEEDS, workers)
    with open(path, "w") as f:
        json.dump(dict(label=label, cell=cell, seeds=[SEEDS[0], SEEDS[-1]], meta=meta("PHASE3_PROTOCOL.md", True),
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
    b1 = run("B1_Hs3.0", dict(base(3.0, 8.7), forecaster=dict(kind="ar")), workers)
    tight_b1, t_b1 = score(b1)
    print("B1 on the tuning seeds: tight %.2f, mean landing time %.1f s" % (tight_b1, t_b1), flush=True)

    rows = []
    for floor in FLOORS:
        for h_on in H_ONS:
            r = run("P_f%g_H%g_g0.01_Hs3.0" % (floor, h_on), p_cell(3.0, floor, h_on, 0.01), workers)
            tight, t = score(r)
            rows.append(dict(floor=floor, H_on=h_on, tight=tight, time=t))
            print("floor %.1f H_on %.0f  tight %.2f  time %.1f s" % (floor, h_on, tight, t), flush=True)
    relaxed = False
    pick = choose(rows, t_b1, 1.15)
    if pick is None:
        relaxed = True
        pick = choose(rows, t_b1, 1.25)
        print("NO PAIR WITHIN 15 %: the limit is relaxed to 25 % (to be logged in the protocol)", flush=True)
    if pick is None:
        raise SystemExit("no pair within 25 % either: stop and look at the landings")
    print("chosen floor %.1f H_on %.0f" % (pick["floor"], pick["H_on"]), flush=True)

    grows = []
    for g in GAMMAS:
        r = run("P_f%g_H%g_g%g_Hs3.0" % (pick["floor"], pick["H_on"], g), p_cell(3.0, pick["floor"], pick["H_on"], g), workers)
        tight, t = score(r)
        grows.append(dict(gamma=g, tight=tight, time=t))
        print("gamma %g  tight %.2f  time %.1f s" % (g, tight, t), flush=True)
    gpick = choose(grows, t_b1, 1.25 if relaxed else 1.15)
    print("chosen gamma %g" % gpick["gamma"], flush=True)

    tables = {}
    for hs in (2.0, 3.0):
        r = run("P_chosen_Hs%.1f" % hs, p_cell(hs, pick["floor"], pick["H_on"], gpick["gamma"]), workers)
        num, den = np.zeros((20, 4)), 0
        for x in r:
            c = x["cal"]
            num += np.array(c["radius_landing_mean"]) * c["landing_steps"]
            den += c["landing_steps"]
        tables[str(hs)] = (num / max(den, 1)).tolist()
        print("Hs %.1f  B4 table, mean landing-phase radius of vz: lead 0.1 s %.3f, 1 s %.3f, 2 s %.3f" % (
            hs, tables[str(hs)][0][1], tables[str(hs)][9][1], tables[str(hs)][19][1]), flush=True)

    out = dict(meta=meta("PHASE3_PROTOCOL.md", True), seeds=[SEEDS[0], SEEDS[-1]], v_lim=V_LIM, b1=dict(tight=tight_b1, time=t_b1),
               grid=rows, relaxed_to_25_percent=relaxed, v_floor=pick["floor"], H_on=pick["H_on"], gamma_grid=grows,
               gamma=gpick["gamma"], b4_tables=tables)
    with open(os.path.join(ROOT, "results", "phase3", "tuning.json"), "w") as f:
        json.dump(out, f, indent=1)


if __name__ == "__main__":
    main()
