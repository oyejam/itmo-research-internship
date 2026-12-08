"""
e21_report_equivalence.py - analysis of Phase 5 (PHASE5_PROTOCOL.md, sections 5 and 6).

Joins the blocks of results/phase5 into the six cells, refuses to run if a block is missing or the hashes differ,
and writes results/phase5/e21_equivalence.json and .md with the primary reading and the secondary outcomes.

Usage: python experiments/e21_report_equivalence.py
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from landing import stats
import e14_report3 as e14
from e15_failure_causes import causes
from e20_equivalence import BLOCK, NBLOCKS, OUT, SEAS, SEED0
from _meta import meta

MARGIN = 0.03
TIME_RATIO = 1.10
ARMS = ("B1", "P", "C03")


def load(indir=OUT, block=BLOCK, nblocks=NBLOCKS, seed0=SEED0):
    cells, hashes = {}, set()
    for hs in SEAS:
        for arm in ARMS:
            lab = "%s_Hs%.1f" % (arm, hs)
            L = []
            for k in range(nblocks):
                path = os.path.join(indir, "%s_b%d.json" % (lab, k))
                if not os.path.exists(path):
                    raise SystemExit("block missing, no interim analysis: " + path)
                with open(path) as f:
                    d = json.load(f)
                hashes.add(tuple(d["meta"][x] for x in ("protocol_sha256", "phase3_code_sha256", "frozen_code_sha256")))
                L += d["landings"]
            if [r["seed"] for r in L] != list(range(seed0, seed0 + block * nblocks)):
                raise SystemExit("seeds of %s are not the planned ones" % lab)
            cells[lab] = L
    if len(hashes) != 1:
        raise SystemExit("the blocks were not run with the same protocol and code")
    return cells, hashes.pop()


def read_sea(r):
    """r: P minus C03 in failure rate (diff, ci). Negative means P is better."""
    lo, hi = r["ci"]
    if lo >= -MARGIN and hi <= MARGIN:
        if hi < 0:
            return "equivalent (P better by less than the margin)"
        if lo > 0:
            return "equivalent (C03 better by less than the margin)"
        return "equivalent"
    if r["diff"] <= -MARGIN and hi < 0:
        return "P better"
    if r["diff"] >= MARGIN and lo > 0:
        return "C03 better"
    return "inconclusive"


def read_overall(readings):
    if all(x.startswith("equivalent") for x in readings):
        return "equivalent: within 3 points in both seas"
    p, c = "P better" in readings, "C03 better" in readings
    if p and not c:
        return "the uncertainty has value: P better than the constant limit"
    if c and not p:
        return "a constant limit is better than the calibrated margin"
    return "inconclusive"


def contrast(x, y, level="tight"):
    """y minus x in failure rate."""
    r = stats.paired_failure_contrast(x, y, level)
    return dict(diff=r["diff"], ci=list(r["ci"]), p=r["p_mcnemar"], n=r["n"], only_y_fails=r["b_only"], only_x_fails=r["a_only"])


def share_reproduced(b1, p, c03, n_boot=10000, seed=0):
    """(fail(B1) - fail(C03)) / (fail(B1) - fail(P)) on the seeds free of approach tumbles in all three cells."""
    idx = [i for i in range(len(b1)) if all(stats.classify(x[i]) != "tumble" for x in (b1, p, c03))]
    fl = lambda L: np.array([0.0 if stats.meets(L[i], "tight") else 1.0 for i in idx])
    a, b, c = fl(b1), fl(p), fl(c03)
    num, den = a - c, a - b
    rng = np.random.default_rng(seed)
    boots = []
    for _ in range(n_boot):
        pick = rng.integers(0, len(idx), len(idx))
        d = den[pick].mean()
        if d != 0:
            boots.append(num[pick].mean() / d)
    share = float(num.mean() / den.mean()) if den.mean() != 0 else float("nan")
    ci = [float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))] if boots else [float("nan")] * 2
    return dict(share=share, ci=ci, n=len(idx))


def sweep(cells):
    out = []
    for hs in SEAS:
        for k in e14.KS:
            T = e14.TIGHT
            stats.LEVELS["sweep"] = dict(pos=T["pos"] * k, vn=T["vn"] * k, vh=T["vh"] * k, tilt=T["tilt"] * k)
            row = dict(hs=hs, k=k)
            for name, x, y in (("P_minus_C03", "C03", "P"), ("P_minus_B1", "B1", "P"), ("C03_minus_B1", "B1", "C03")):
                r = stats.paired_failure_contrast(cells["%s_Hs%.1f" % (x, hs)], cells["%s_Hs%.1f" % (y, hs)], "sweep", n_boot=2000)
                row[name] = dict(diff=r["diff"], ci=list(r["ci"]))
            out.append(row)
    stats.LEVELS.pop("sweep", None)
    return out


def analyse(cells):
    res = dict(cells={}, causes={}, primary={}, secondary={})
    for lab, L in cells.items():
        res["cells"][lab] = e14.describe(L)
        res["causes"][lab] = causes([r for r in L if r["outcome"] == "landed"])   # a tumble has no touchdown
    for hs in SEAS:
        key = "Hs%.1f" % hs
        b1, p, c03 = (cells["%s_%s" % (a, key)] for a in ARMS)
        r = contrast(c03, p)
        r["reading"] = read_sea(r)
        res["primary"][key] = r
        res["secondary"][key] = dict(
            C03_not_inferior=bool(r["ci"][0] > -MARGIN),
            P_minus_B1=contrast(b1, p), C03_minus_B1=contrast(b1, c03),
            share_of_gain_reproduced=share_reproduced(b1, p, c03),
            time_ratio_P_over_C03=e14.mean_time(p) / e14.mean_time(c03),
            standard_P_minus_C03=contrast(c03, p, "standard"))
    res["overall"] = read_overall([res["primary"]["Hs%.1f" % hs]["reading"] for hs in SEAS])
    res["C03_not_inferior_both"] = all(res["secondary"]["Hs%.1f" % hs]["C03_not_inferior"] for hs in SEAS)
    res["sweep"] = sweep(cells)
    return res


def points(r):
    return "%+.1f (%+.1f to %+.1f)" % (100 * r["diff"], 100 * r["ci"][0], 100 * r["ci"][1])


def markdown(res):
    n = sum(next(iter(res["cells"].values()))["counts"].values())
    L = ["# Phase 5: calibrated margin against a constant limit (%d paired landings per cell)" % n, "",
         "Differences are failure rates at the tight level in points; negative means the first arm is better.", "",
         "## Cells", "", "| Cell | tight % | standard % | time s | position fail | normal speed fail |", "|---|---|---|---|---|---|"]
    for lab, d in res["cells"].items():
        cz = res["causes"][lab]
        L.append("| %s | %.1f | %.1f | %.1f | %d | %d |" % (lab, 100 * d["success"]["tight"]["rate"],
                                                         100 * d["success"]["standard"]["rate"], d["time"], cz["pos"], cz["vn"]))
    L += ["", "## Primary: P minus C03, margin 3 points", "", "| Sea | difference (95 % interval) | McNemar p | reading |", "|---|---|---|---|"]
    for key, r in res["primary"].items():
        L.append("| %s | %s | %.3g | %s |" % (key, points(r), r["p"], r["reading"]))
    L += ["", "Overall: **%s**" % res["overall"], "", "## Secondary", "",
          "Constant limit not inferior to the calibrated margin in both seas: **%s**" % ("yes" if res["C03_not_inferior_both"] else "no"), "",
          "| Sea | P minus B1 | C03 minus B1 | share of the gain of P reproduced by C03 | time P / C03 | standard level, P minus C03 |",
          "|---|---|---|---|---|---|"]
    for key, s in res["secondary"].items():
        sh = s["share_of_gain_reproduced"]
        L.append("| %s | %s | %s | %.2f (%.2f to %.2f) | %.3f | %s |" % (
            key, points(s["P_minus_B1"]), points(s["C03_minus_B1"]), sh["share"], sh["ci"][0], sh["ci"][1],
            s["time_ratio_P_over_C03"], points(s["standard_P_minus_C03"])))
    L += ["", "## Threshold sweep", "", "| Hs | k | P minus C03 | P minus B1 | C03 minus B1 |", "|---|---|---|---|---|"]
    for r in res["sweep"]:
        L.append("| %.1f | %g | %s | %s | %s |" % (r["hs"], r["k"], points(r["P_minus_C03"]), points(r["P_minus_B1"]),
                                                   points(r["C03_minus_B1"])))
    return "\n".join(L) + "\n"


def main():
    cells, hashes = load()
    res = analyse(cells)
    res["meta"] = meta("PHASE5_PROTOCOL.md", True)
    res["run_hashes"] = dict(zip(("protocol_sha256", "phase3_code_sha256", "frozen_code_sha256"), hashes))
    with open(os.path.join(OUT, "e21_equivalence.json"), "w") as f:
        json.dump(res, f, indent=1)
    md = markdown(res)
    with open(os.path.join(OUT, "e21_equivalence.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)


if __name__ == "__main__":
    main()
