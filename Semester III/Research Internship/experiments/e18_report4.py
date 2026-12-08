"""
e18_report4.py - analysis of the Phase 4 confirmation cells (PHASE4_PROTOCOL.md, sections 7 and 8).

Reads results/phase4/confirm (nine arms; Hs 2.0 and 3.0 m with 500 landings are the cells of the decisions, Hs 4.0 m with 200 is descriptive) and writes results/phase4/e18_confirm.json and .md. For every cell:
outcome counts, success at the three levels, mean landing time, touchdown metrics, failures by limit, the share of margin
steps at the floor at the leads of 0.5, 1.0 and 2.0 s. Paired contrasts (failure rate at the tight level, y minus x, so a
negative value means y is better): P against B1 and C03; Ps against B2s, B4s, C03, Pf and P; B1xy against B1 and F0.
The decision rules Q1 to Q3 and Q5 of section 8 are applied to the two decision seas and printed with the numbers they rest on; the
same readings at Hs 4.0 m are given as descriptive.

Usage: python experiments/e18_report4.py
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
from _meta import meta

EQUIV = 0.03                 # plus or minus 3 points
DIAG_SHARE = 0.50            # Q3 diagnostic: share of steps at the floor at the lead of 1.0 s
TIME_RATIO = 1.10
SEAS = (2.0, 3.0)            # the seas of the decisions
DESCRIPTIVE = (4.0,)         # descriptive sea (200 landings)
OUT = os.path.join(ROOT, "results", "phase4")


def c(cells, hs, arm):
    return cells["%s_Hs%.1f" % (arm, hs)]


def floor_at(L, lead_steps):
    v = [r["cal"]["floor_share"][lead_steps - 1] for r in L if r.get("cal") and "floor_share" in r["cal"]]
    return float(np.mean(v)) if v else None


def contrast(x, y):
    """y minus x, tight level."""
    r = stats.paired_failure_contrast(x, y, "tight")
    return dict(diff=r["diff"], ci=list(r["ci"]), p=r["p_mcnemar"], fail_x=r["fail_a"], fail_y=r["fail_b"], n=r["n"])


def equivalent(r):
    return r["ci"][0] >= -EQUIV and r["ci"][1] <= EQUIV


def better(r):
    """y is better than x by at least 3 points, interval excluding zero."""
    return r["diff"] <= -EQUIV and r["ci"][1] < 0


def worse(r):
    return r["diff"] >= EQUIV and r["ci"][0] > 0


def time_ratio(x, y):
    tx, ty = e14.mean_time(x), e14.mean_time(y)
    return ty / tx


def horizontal_share(f0, b1, b1xy, n_boot=10000, seed=0):
    """(fail(B1) - fail(B1xy)) / (fail(B1) - fail(F0)) on the seeds free of approach tumbles in all three cells."""
    idx = [i for i in range(len(b1)) if all(stats.classify(x[i]) != "tumble" for x in (f0, b1, b1xy))]
    fl = lambda L: np.array([0.0 if stats.meets(L[i], "tight") else 1.0 for i in idx])
    a, b, d = fl(b1), fl(b1xy), fl(f0)
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, len(idx), size=(n_boot, len(idx)))
    num, den = (a - b)[pick].mean(axis=1), (a - d)[pick].mean(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        s = num / den
    s = s[np.isfinite(s)]
    share = float((a - b).mean() / (a - d).mean()) if (a - d).mean() != 0 else float("nan")
    ci = [float(np.percentile(s, 2.5)), float(np.percentile(s, 97.5))] if len(s) else [float("nan"), float("nan")]
    return dict(share=share, ci=ci, n=len(idx),
                fail_b1=float(a.mean()), fail_b1xy=float(b.mean()), fail_f0=float(d.mean()))


def sweep(cells):
    out = []
    ks = e14.KS
    for hs in SEAS:
        arms = {a: c(cells, hs, a) for a in ("B1", "P", "C03", "Ps")}
        for k in ks:
            T = e14.TIGHT
            stats.LEVELS["sweep"] = dict(pos=T["pos"] * k, vn=T["vn"] * k, vh=T["vh"] * k, tilt=T["tilt"] * k)
            row = dict(hs=hs, k=k, diff_vs_B1={})
            for a in ("P", "C03", "Ps"):
                r = stats.paired_failure_contrast(arms["B1"], arms[a], "sweep", n_boot=2000)
                row["diff_vs_B1"][a] = dict(diff=r["diff"], ci=list(r["ci"]))
            out.append(row)
    stats.LEVELS.pop("sweep", None)
    return out


def analyse():
    cells = e14.load_dir(os.path.join(OUT, "confirm"))
    tun = json.load(open(os.path.join(OUT, "tuning.json")))
    res = dict(meta=meta("PHASE4_PROTOCOL.md", True), lam=tun["lam"], cells={}, contrasts={}, causes={})
    for hs in SEAS + DESCRIPTIVE:
        for arm in e14_arms():
            L = c(cells, hs, arm)
            d = e14.describe(L)
            d["floor_share"] = {"%.1f s" % (k / 10): floor_at(L, k) for k in (5, 10, 20)}
            res["cells"]["%s_Hs%.1f" % (arm, hs)] = d
            res["causes"]["%s_Hs%.1f" % (arm, hs)] = causes(L)
        pairs = [("B1", "P"), ("C03", "P"), ("B1", "C03"), ("B1", "Ps"), ("C03", "Ps"), ("B2s", "Ps"), ("B4s", "Ps"), ("P", "Ps"),
                 ("B1", "B1xy"), ("F0", "B1xy"), ("F0", "B1"), ("B1", "B2s"), ("B1", "B4s"), ("Pf", "Ps"), ("B1", "Pf"), ("C03", "Pf")]
        for x, y in pairs:
            res["contrasts"]["%s_minus_%s_Hs%.1f" % (y, x, hs)] = contrast(c(cells, hs, x), c(cells, hs, y))
            res["contrasts"]["%s_minus_%s_Hs%.1f" % (y, x, hs)]["time_ratio"] = time_ratio(c(cells, hs, x), c(cells, hs, y))
        res.setdefault("horizontal_share", {})["Hs%.1f" % hs] = horizontal_share(c(cells, hs, "F0"), c(cells, hs, "B1"), c(cells, hs, "B1xy"))
    res["sweep"] = sweep(cells)
    res["decision"] = decide(res, cells)
    return res


def e14_arms():
    return ("F0", "B1", "P", "C03", "B1xy", "Ps", "B2s", "B4s", "Pf")


def read_q1(C, seas):
    q1 = [C["P_minus_C03_Hs%.1f" % hs] for hs in seas]
    if all(equivalent(r) for r in q1):
        return "1a: a lower constant limit explains the gain (P and C03 equivalent)"
    c_worse = [better(r) for r in q1]                  # P better than C03, so C03 is worse than P
    c_better = [worse(r) for r in q1]
    if any(c_worse) and not any(c_better):
        return "1b: the early leads carry value (C03 worse than P)"
    if any(c_better) and not any(c_worse):
        return "1c: a plain constant limit is better than P"
    return "1d: inconclusive"


def read_q3(C, cells, seas):
    diag = {"Hs%.1f" % hs: cells["Ps_Hs%.1f" % hs]["floor_share"]["1.0 s"] for hs in seas}
    if any(v is None or v >= DIAG_SHARE for v in diag.values()):
        return diag, "unanswerable in this form (the bound is still at the floor at a lead of 1 s)"
    vs2 = [C["Ps_minus_B2s_Hs%.1f" % hs] for hs in seas]
    vs4 = [C["Ps_minus_B4s_Hs%.1f" % hs] for hs in seas]
    times = [C["Ps_minus_B2s_Hs%.1f" % hs]["time_ratio"] for hs in seas] + [C["Ps_minus_B4s_Hs%.1f" % hs]["time_ratio"] for hs in seas]
    better_both = [better(a) and better(b) for a, b in zip(vs2, vs4)]
    any_worse = any(worse(r) for r in vs2 + vs4)
    if any(better_both) and not any_worse and all(x <= TIME_RATIO for x in times):
        return diag, "strong: the calibration has value in this form"
    if all(equivalent(r) for r in vs2 + vs4):
        return diag, "equivalent: the result of Phase 3 holds in an unsaturated margin"
    return diag, "other: Ps worse than a comparator, or intervals wide (see the contrasts)"


def read_q5(C, seas):
    """Adaptive against fixed level: Ps minus Pf."""
    q5 = [C["Ps_minus_Pf_Hs%.1f" % hs] for hs in seas]
    if all(equivalent(r) for r in q5):
        return "equivalent: adapting the level adds nothing in this sea"
    if any(better(r) for r in q5) and not any(worse(r) for r in q5):
        return "adaptation adds value (Ps better than Pf)"
    if any(worse(r) for r in q5) and not any(better(r) for r in q5):
        return "a fixed level is better than the adaptive one"
    return "other: intervals wide or mixed (see the contrasts)"


def decide(res, cells):
    C = res["contrasts"]
    d = {}
    d["Q1"] = read_q1(C, SEAS)
    d["Q1_time_ratio_P_over_C03"] = [C["P_minus_C03_Hs%.1f" % hs]["time_ratio"] for hs in SEAS]
    d["Q2_share"] = {k: v["share"] for k, v in res["horizontal_share"].items()}
    d["Q3_diagnostic_share_at_floor_1s"], d["Q3"] = read_q3(C, res["cells"], SEAS)
    d["Q5"] = read_q5(C, SEAS)
    d["Ps_against_C03"] = [C["Ps_minus_C03_Hs%.1f" % hs] for hs in SEAS]
    # descriptive readings at Hs 4.0 m (200 landings: the intervals are wide, so "inconclusive" is expected for small differences)
    d["descriptive_Hs4.0"] = dict(
        F0_tight_success=res["cells"]["F0_Hs4.0"]["success"]["tight"]["rate"],
        Q1=read_q1(C, DESCRIPTIVE), Q3=read_q3(C, res["cells"], DESCRIPTIVE)[1], Q5=read_q5(C, DESCRIPTIVE))
    return d


def pct(x):
    return "%.1f" % (100 * x)


def markdown(res):
    L = ["# Phase 4 confirmation: results (Hs 2.0 and 3.0 m: 500 paired landings per cell, seeds 4000 to 4499; Hs 4.0 m: 200, descriptive)", "",
         "Tuned lam: %g. Contrasts are failure-rate differences at the tight level in points, y minus x (negative: y is better)." % res["lam"], "",
         "## Cells", "", "| Cell | tight % | standard % | loose % | time s | position fail | normal speed fail | floor share at 0.5 / 1 / 2 s |",
         "|---|---|---|---|---|---|---|---|"]
    for lab, dsc in res["cells"].items():
        cz = res["causes"][lab]
        fs = dsc["floor_share"]
        fl = " / ".join("-" if fs[k] is None else "%.2f" % fs[k] for k in ("0.5 s", "1.0 s", "2.0 s"))
        L.append("| %s | %s | %s | %s | %.1f | %d | %d | %s |" % (
            lab, pct(dsc["success"]["tight"]["rate"]), pct(dsc["success"]["standard"]["rate"]), pct(dsc["success"]["loose"]["rate"]),
            dsc["time"], cz["pos"], cz["vn"], fl))
    L += ["", "## Contrasts", "", "| Contrast | points | 95 % interval | p (McNemar) | time ratio |", "|---|---|---|---|---|"]
    for k, r in res["contrasts"].items():
        L.append("| %s | %+.1f | %+.1f to %+.1f | %.3g | %.2f |" % (k, 100 * r["diff"], 100 * r["ci"][0], 100 * r["ci"][1], r["p"], r["time_ratio"]))
    L += ["", "## Horizontal share of the loss (Q2)", ""]
    for k, v in res["horizontal_share"].items():
        L.append("- %s: share %.2f (interval %.2f to %.2f); failures B1 %s, B1xy %s, F0 %s (n %d)" % (
            k, v["share"], v["ci"][0], v["ci"][1], pct(v["fail_b1"]), pct(v["fail_b1xy"]), pct(v["fail_f0"]), v["n"]))
    L += ["", "## Decision", ""]
    for k, v in res["decision"].items():
        if k in ("Ps_against_C03",):
            continue
        if isinstance(v, dict) and k.startswith("descriptive"):
            L.append("- %s (200 landings per cell; intervals are wide):" % k)
            for kk, vv in v.items():
                L.append("  - %s: %s" % (kk, ("%.1f %%" % (100 * vv)) if isinstance(vv, float) else vv))
            continue
        L.append("- %s: %s" % (k, v))
    L += ["", "## Threshold sweep (difference from B1, points)", "", "| Hs | k | P | C03 | Ps |", "|---|---|---|---|---|"]
    for r in res["sweep"]:
        L.append("| %.1f | %g | %+.1f | %+.1f | %+.1f |" % (r["hs"], r["k"], 100 * r["diff_vs_B1"]["P"]["diff"],
                                                            100 * r["diff_vs_B1"]["C03"]["diff"], 100 * r["diff_vs_B1"]["Ps"]["diff"]))
    return "\n".join(L) + "\n"


def main():
    res = analyse()
    with open(os.path.join(OUT, "e18_confirm.json"), "w") as f:
        json.dump(res, f, indent=1)
    md = markdown(res)
    with open(os.path.join(OUT, "e18_confirm.md"), "w", encoding="utf-8") as f:
        f.write(md)
    print(md)


if __name__ == "__main__":
    main()
