"""
e13_confirm3.py - Phase 3 confirmation cells (PHASE3_PROTOCOL.md, sections 7 and 9).

500 landings, seeds 3000 to 3499, catamaran, plant R5, Hs 2.0 and 3.0: arms C0, B2, B4 and P. The cells
are fixed by the protocol before the screening, not chosen from it. The arm P-M is not part of the
confirmation (the amendment of 3a: the regime deviation of the marginal version was below 0.05).
The references F0 and B1 are the Phase 2 confirmation cells on the same seeds.

If no arm is within 3 points of B1 at the tight level in screening at either sea, the protocol asks for
the confirmation of P only; pass "p_only" as the third argument for that case.

Output: results/phase3/confirm/<label>.json, one file per cell, skipped if present.
Usage:  python experiments/e13_confirm3.py [workers] [n_landings] [p_only]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e05_screen import run_labelled
from e12_screen3 import META_KW, cell_for, tuned

SEED0 = 3000


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 500
    arms = ("P",) if (len(sys.argv) > 3 and sys.argv[3] == "p_only") else ("C0", "B2", "B4", "P")
    seeds = list(range(SEED0, SEED0 + n))
    T = tuned()
    outdir = os.path.join(ROOT, "results", "phase3", "confirm")
    os.makedirs(outdir, exist_ok=True)
    for hs in (2.0, 3.0):
        for arm in arms:
            run_labelled("%s_Hs%.1f" % (arm, hs), cell_for(arm, hs, T), seeds, outdir, workers, meta_kw=META_KW)


if __name__ == "__main__":
    main()
