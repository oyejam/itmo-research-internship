"""
e25_report_changing_landing.py - Phase 6, part B: analysis (PHASE6_PROTOCOL.md, section 8). Descriptive: no equivalence is claimed.

Refuses to run until every block of every arm and cell is present and the hashes agree. Writes results/phase6/e25_changing_landing.json
and .md.

Usage:  python experiments/e25_report_changing_landing.py
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e24_changing_landing import ARMS, BLOCK, CELLS, NBLOCKS, OUT, SEED0
from landing.stats import LEVELS as STAT_LEVELS, classify, counts, keep_pairs, meets, paired_failure_contrast, paired_metric, rate

LEVELS = ("tight", "standard")
PAIRS = (("C03", "P"), ("B1", "C03"), ("B1", "P"))         # (a, b): the contrast is failure(b) minus failure(a); written as b minus a


def load(outdir=OUT, nblocks=NBLOCKS, block=BLOCK, seed0=SEED0):
    recs, metas, missing = {}, set(), []
    for arm in ARMS:
        for c in CELLS:
            rows = []
            for k in range(nblocks):
                p = os.path.join(outdir, "%s_%s_b%d.json" % (arm, c, k))
                if not os.path.exists(p):
                    missing.append(os.path.basename(p))
                    continue
                with open(p) as f:
                    d = json.load(f)
                metas.add(json.dumps(d["meta"], sort_keys=True))
                rows += d["landings"]
            if len(rows) == nblocks * block:
                if [r["seed"] for r in rows] != list(range(seed0, seed0 + nblocks * block)):
                    raise SystemExit("seeds of %s %s are not the planned ones" % (arm, c))
                recs[(arm, c)] = rows
    if missing:
        raise SystemExit("%d result files are missing (the first: %s); the analysis does not run on a partial study" % (len(missing), missing[0]))
    if len(metas) != 1:
        raise SystemExit("the result files carry %d different sets of hashes; they must not be combined" % len(metas))
    return recs, json.loads(metas.pop())


def analyse(recs):
    res = {}
    for c in CELLS:
        out = dict(arms={}, contrasts={})
        for arm in ARMS:
            r = recs[(arm, c)]
            kept = [x for x in r if classify(x) != "tumble"]
            a = dict(counts=counts(r), landing_time_s=float(np.mean([x["steps"] for x in r]) / 10.0))
            for lv in LEVELS:
                k = sum(not meets(x, lv) for x in kept)
                a["fail_" + lv] = rate(k, len(kept))
            with_cal = [x for x in r if x.get("cal", {}).get("floor_share") is not None]
            if with_cal:
                a["margin_start_s"] = float(np.mean([(x["steps"] - x["cal"]["landing_steps"]) / 10.0 for x in with_cal]))
                a["floor_share"] = np.mean([x["cal"]["floor_share"] for x in with_cal], axis=0).tolist()
                a["n_with_cal"] = len(with_cal)
            out["arms"][arm] = a
        for lv in LEVELS:
            for a, b in PAIRS:
                con = paired_failure_contrast(recs[(a, c)], recs[(b, c)], lv)
                idx = keep_pairs(recs[(a, c)], recs[(b, c)])
                con["differ_share"] = (con["a_only"] + con["b_only"]) / max(len(idx), 1)
                out["contrasts"]["%s_minus_%s_%s" % (b, a, lv)] = con
        # what lies behind P minus C03: the criterion that fails, the touchdown metrics, and how often the first step of P is looser than C03
        lv = STAT_LEVELS["tight"]
        diag = dict(failing_criterion={}, metric_P_minus_C03={})
        for arm in ("P", "C03"):
            landed = [x for x in recs[(arm, c)] if x["outcome"] == "landed"]
            diag["failing_criterion"][arm] = {
                "pos": int(sum(x["metrics"]["pos_dev"] >= lv["pos"] for x in landed)), "vn": int(sum(abs(x["metrics"]["vn"]) >= lv["vn"] for x in landed)),
                "vh": int(sum(x["metrics"]["vh"] >= lv["vh"] for x in landed)), "tilt": int(sum(x["metrics"]["tilt"] >= lv["tilt"] for x in landed))}
        for key in ("vn", "vh", "pos_dev", "tilt"):
            diag["metric_P_minus_C03"][key] = paired_metric(recs[("C03", c)], recs[("P", c)], key)
        rad = np.array([x["cal"]["radius_landing_mean"] for x in recs[("P", c)] if "cal" in x])
        diag["P_radius_heave_rate_leads_0.1_0.5_1.0"] = rad.mean(axis=0)[[0, 4, 9], 1].tolist()
        # share of landings whose mean radius at the first lead during the margin is below v_lim minus v_floor (0.5 - 0.3), so that on
        # average the first step of P is looser than the constant limit of C03
        diag["P_first_lead_radius_below_0.2_share"] = float(np.mean(rad[:, 0, 1] < 0.5 - 0.3))
        out["mechanism"] = diag
        res[c] = out
    pred = dict(floor_ok={}, within3={}, large={})
    for c in CELLS:
        fs = np.array(res[c]["arms"]["P"]["floor_share"])
        pred["floor_ok"][c] = bool(np.all(fs[4:] >= 0.9))
        con = res[c]["contrasts"]["P_minus_C03_tight"]
        pred["within3"][c] = bool(abs(con["diff"]) <= 0.03)
        pred["large"][c] = bool(abs(con["diff"]) >= 0.05 and (con["ci"][0] > 0 or con["ci"][1] < 0))
    pred["as_predicted"] = bool(all(pred["floor_ok"].values()) and all(pred["within3"].values()))
    pred["saturation_not_enough"] = bool(any(pred["large"].values()))
    res["prediction"] = pred
    return res


def markdown(res, meta):
    pr = res["prediction"]
    L = ["# Phase 6, part B: landings in a changing sea (descriptive)\n",
         "300 landings per cell and arm, seeds %d to %d, the same seeds for all arms. Hashes: protocol %s, frozen code %s. "
         "No equivalence is claimed.\n" % (SEED0, SEED0 + NBLOCKS * BLOCK - 1, meta["protocol_sha256"][:12], meta["frozen_code_sha256"][:12]),
         "## The prediction of the protocol\n",
         "- Share of margin steps at the floor at least 0.9 from a lead of 0.5 s on: %s." % ", ".join("%s %s" % (c, "yes" if v else "no") for c, v in pr["floor_ok"].items()),
         "- P minus C03 within 3 points at the tight level: %s." % ", ".join("%s %s" % (c, "yes" if v else "no") for c, v in pr["within3"].items()),
         "- Reading: %s." % ("as predicted" if pr["as_predicted"] else "not as predicted (see the cells)"),
         "- Difference of 5 points or more with an interval that excludes zero, so that the explanation by saturation is not enough: %s.\n" % (
             "yes" if pr["saturation_not_enough"] else "no")]
    for c, (hs_a, hs_b) in CELLS.items():
        d = res[c]
        L.append("## Cell %s: Hs %.1f to %.1f m\n" % (c, hs_a, hs_b))
        L.append("| Arm | tight failure | standard failure | tumbles | mean landing time (s) | margin starts (s) | at the floor, leads 0.1 / 0.5 / 1.0 s |")
        L.append("|---|---|---|---|---|---|---|")
        for arm in ARMS:
            a = d["arms"][arm]
            fl = a.get("floor_share")
            L.append("| %s | %.3f (%.3f to %.3f) | %.3f (%.3f to %.3f) | %d | %.1f | %s | %s |" % (
                arm, a["fail_tight"]["rate"], *a["fail_tight"]["ci"], a["fail_standard"]["rate"], *a["fail_standard"]["ci"],
                a["counts"]["tumble"], a["landing_time_s"],
                "%.1f" % a["margin_start_s"] if fl else "none", " / ".join("%.2f" % fl[i] for i in (0, 4, 9)) if fl else "none"))
        L.append("")
        L.append("Paired contrasts, failure rate of the second arm minus the first, in points, with the 95 % interval (positive: the second is worse); "
                 "share of seeds on which the two differ in pass or fail.\n")
        L.append("| Contrast | tight | standard |")
        L.append("|---|---|---|")
        for key in ("P_minus_C03", "C03_minus_B1", "P_minus_B1"):
            cells = []
            for lv in LEVELS:
                k = d["contrasts"]["%s_%s" % (key, lv)]
                cells.append("%+.1f (%+.1f to %+.1f), differ %.0f %%" % (100 * k["diff"], 100 * k["ci"][0], 100 * k["ci"][1], 100 * k["differ_share"]))
            L.append("| %s | %s |" % (key.replace("_minus_", " minus "), " | ".join(cells)))
        L.append("")
        mech = d["mechanism"]
        L.append("What lies behind P minus C03: landings failing each tight criterion, P %s, C03 %s. "
                 "Paired touchdown metrics, P minus C03 (absolute values): %s. "
                 "Mean radius of P on the heave rate during the margin at leads 0.1 / 0.5 / 1.0 s: %s; share of landings in which it is below "
                 "0.2 m/s at the first lead, so that the first step of P is on average looser than C03: %.2f.\n" % (
                     mech["failing_criterion"]["P"], mech["failing_criterion"]["C03"],
                     "; ".join("%s %+.4f (%+.4f to %+.4f)" % (k, v["mean_diff"], v["ci"][0], v["ci"][1]) for k, v in mech["metric_P_minus_C03"].items()),
                     " / ".join("%.3f" % x for x in mech["P_radius_heave_rate_leads_0.1_0.5_1.0"]), mech["P_first_lead_radius_below_0.2_share"]))
    return "\n".join(L) + "\n"


def main(outdir=OUT, nblocks=NBLOCKS):
    recs, meta = load(outdir, nblocks)
    res = analyse(recs)
    res["meta"] = meta
    with open(os.path.join(os.path.dirname(outdir), "e25_changing_landing.json"), "w") as f:
        json.dump(res, f, indent=1)
    md = markdown(res, meta)
    with open(os.path.join(os.path.dirname(outdir), "e25_changing_landing.md"), "w") as f:
        f.write(md)
    print(md)


if __name__ == "__main__":
    main()
