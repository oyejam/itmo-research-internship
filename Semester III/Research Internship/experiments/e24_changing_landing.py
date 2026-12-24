"""
e24_changing_landing.py - Phase 6, part B (PHASE6_PROTOCOL.md, section 8): landings in a sea that changes, descriptive.

Arms F0, B1, P and C03 as defined in Phase 4 (catamaran, plant R5), cells R10 and F10 of part A (Hs 1.0 m and 3.0 m, ramp of 10 s from 15 s
after take-off). 300 landings per cell and arm, seeds 21000 to 21299, the same seeds for all arms, in three blocks of 100.

Output: results/phase6/partB/<arm>_<cell>_b<k>.json, one file per block, skipped if present, so the run can be resumed.
Usage:  python experiments/e24_changing_landing.py [workers]
"""
import json
import os
import sys
import time
from multiprocessing import Pool

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from _meta import _sha, meta
from e05_screen import base
from e12_screen3 import tuned
from e17_confirm4 import cell4
from landing.changing import changing_deck
from landing.closed_loop import run_landing
from landing.montecarlo import build_scenario

SEED0, BLOCK, NBLOCKS = 21000, 100, 3
SEAS = {1.0: 5.0, 3.0: 8.7}
CELLS = {"R10": (1.0, 3.0), "F10": (3.0, 1.0)}          # Hs of sea A and sea B
T_C, RAMP = 15.0, 10.0
ARMS = ("P", "C03", "B1", "F0")                          # the arms of the decision first
OUT = os.path.join(ROOT, "results", "phase6", "partB")
META_KW = dict(protocol="PHASE6_PROTOCOL.md", phase3=True)


def arm_cell(arm, hs, T):
    """The cell of the Phase 4 arm at any Hs (the sea of the cell is sea A; the arms do not depend on it otherwise)."""
    b = base(hs, SEAS[hs])
    common = dict(v_lim=T["v_lim"], v_floor=T["v_floor"], H_on=T["H_on"])
    ar = dict(kind="ar")
    if arm == "F0":
        return dict(b, forecaster="perfect")
    if arm == "B1":
        return dict(b, forecaster=ar)
    if arm == "P":
        return dict(b, forecaster=ar, uncertainty=dict(common, method="aci", alpha=0.10, gamma=T["gamma"]))
    if arm == "C03":
        return dict(b, forecaster=ar, uncertainty=dict(common, method="zero", v_lim=0.3))
    raise ValueError(arm)


def check_against_phase4(T):
    """The builder above must give exactly the Phase 4 cells where they exist (Hs 3.0)."""
    for arm in ARMS:
        a, b = json.loads(json.dumps(arm_cell(arm, 3.0, T))), json.loads(json.dumps(cell4(arm, 3.0, T, lam=None)))
        if a != b:
            raise SystemExit("arm %s differs from the Phase 4 cell: %r against %r" % (arm, a, b))


def job(args):
    cell, seed, hs_a, hs_b = args
    t0 = time.time()
    sc = build_scenario(cell, seed)
    sc.deck = changing_deck(seed, (hs_a, SEAS[hs_a]), (hs_b, SEAS[hs_b]), T_C, RAMP)
    r = run_landing(sc)
    out = dict(seed=int(seed), outcome=r["outcome"], steps=int(r["steps"]), mode_end=r["mode_end"],
               ok_paper=bool(r["ok_paper"]), ok_strict=bool(r["ok_strict"]), wall=time.time() - t0)
    if "metrics" in r:
        out["metrics"] = r["metrics"]
    if "cal" in r:
        out["cal"] = r["cal"]
    return out


def run(workers=18, block=BLOCK, nblocks=NBLOCKS, seed0=SEED0, outdir=OUT):
    T = tuned()
    check_against_phase4(T)
    os.makedirs(outdir, exist_ok=True)
    m = meta(**META_KW)
    m["changing_code_sha256"] = _sha([os.path.join(ROOT, "landing", "changing.py")])
    for k in range(nblocks):
        seeds = list(range(seed0 + k * block, seed0 + (k + 1) * block))
        for arm in ARMS:
            for cname, (hs_a, hs_b) in CELLS.items():
                path = os.path.join(outdir, "%s_%s_b%d.json" % (arm, cname, k))
                if os.path.exists(path):
                    print("%s exists, skipped" % os.path.basename(path), flush=True)
                    continue
                cell = arm_cell(arm, hs_a, T)
                t0 = time.time()
                with Pool(workers) as p:
                    res = p.map(job, [(cell, s, hs_a, hs_b) for s in seeds], chunksize=1)
                with open(path, "w") as f:
                    json.dump(dict(label="%s_%s_b%d" % (arm, cname, k), cell=cell, change=dict(hs_a=hs_a, hs_b=hs_b, t_c=T_C, ramp=RAMP),
                                   seeds=[seeds[0], seeds[-1]], meta=m, wall_s=time.time() - t0, landings=res), f)
                landed = sum(r["outcome"] == "landed" for r in res)
                print("%-12s landed %3d / %d  %.0f s" % (os.path.basename(path), landed, len(res), time.time() - t0), flush=True)


if __name__ == "__main__":
    run(workers=int(sys.argv[1]) if len(sys.argv) > 1 else 18)
