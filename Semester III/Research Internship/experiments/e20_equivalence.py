"""
e20_equivalence.py - Phase 5 runs (PHASE5_PROTOCOL.md, sections 2 and 3).

Arms B1, P and C03 of Phase 4, catamaran, plant R5, Hs 2.0 and 3.0 m, 2500 landings per cell on seeds 10000 to 12499,
in blocks of 500 seeds. The arms of the decision (P, C03) are run first. No parameter is tuned.

Output: results/phase5/<arm>_Hs<x>_b<k>.json, one file per block, skipped if present, so the run can be resumed.
Usage:  python experiments/e20_equivalence.py [workers]
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e05_screen import run_labelled
from e12_screen3 import tuned
from e17_confirm4 import cell4

SEED0 = 10000
BLOCK = 500
NBLOCKS = 5
SEAS = (2.0, 3.0)
ORDER = (("P", "C03"), ("B1",))          # the arms of the decision first
OUT = os.path.join(ROOT, "results", "phase5")
META_KW = dict(protocol="PHASE5_PROTOCOL.md", phase3=True)


def cell5(arm, hs, T):
    """The cell of the Phase 4 arm, checked against the definition stored with the Phase 4 results."""
    cell = cell4(arm, hs, T, lam=None)          # B1, P and C03 do not use lam
    with open(os.path.join(ROOT, "results", "phase4", "confirm", "%s_Hs%.1f.json" % (arm, hs))) as f:
        stored = json.load(f)["cell"]
    if json.loads(json.dumps(cell)) != stored:
        raise SystemExit("cell %s Hs %.1f differs from the one of Phase 4: %r against %r" % (arm, hs, cell, stored))
    return cell


def run(workers=18, block=BLOCK, nblocks=NBLOCKS, seed0=SEED0, outdir=OUT):
    T = tuned()
    cells = {(a, hs): cell5(a, hs, T) for group in ORDER for a in group for hs in SEAS}   # all checked before any landing
    os.makedirs(outdir, exist_ok=True)
    for group in ORDER:
        for k in range(nblocks):
            seeds = list(range(seed0 + k * block, seed0 + (k + 1) * block))
            for hs in SEAS:
                for arm in group:
                    run_labelled("%s_Hs%.1f_b%d" % (arm, hs, k), cells[(arm, hs)], seeds, outdir, workers, meta_kw=META_KW)


if __name__ == "__main__":
    run(workers=int(sys.argv[1]) if len(sys.argv) > 1 else 18)
