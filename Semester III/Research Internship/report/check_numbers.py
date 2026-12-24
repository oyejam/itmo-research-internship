"""
check_numbers.py - compare the numbers of the confirmation section of the report (ch5b.tex), of the follow-up studies (ch5d.tex)
and of the changing sea (ch5e.tex) with the result files.

For every cell of the confirmation it builds the text that the tables of ch5b.tex must contain (success with the exact interval,
mean landing time, paired contrasts with interval and p value, counts of failures by limit, touchdown medians and 95th percentiles)
from results/phase3/e14_confirm.json and results/phase3/failure_causes.json, and reports any string that is missing from the tex file.

Usage: python report/check_numbers.py        (exit code 1 if anything is missing)
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
MINUS = "$-"


def num(x, nd=1):
    """a signed number in the form of the tex tables: $-5.2$ or 0.0"""
    s = "%.*f" % (nd, abs(x))
    if round(x, nd) < 0:
        return "$-%s$" % s
    return s


def pval(p):
    if p < 1e-2:
        m, e = ("%.1e" % p).split("e")
        return "$%s\\times10^{%d}$" % (m, int(e))
    return ("%.2g" % p) if p < 0.01 else ("%.2g" % p)


def followup():
    """The numbers of ch5d.tex (Phases 4 and 5) against results/phase4/e18_confirm.json and results/phase5/e21_equivalence.json."""
    flat = open(os.path.join(HERE, "ch5d.tex"), encoding="utf-8").read().replace("$", "")
    f4 = json.load(open(os.path.join(ROOT, "results", "phase4", "e18_confirm.json")))
    f5 = json.load(open(os.path.join(ROOT, "results", "phase5", "e21_equivalence.json")))
    missing, checked = [], 0

    def need(s, what):
        nonlocal checked
        checked += 1
        if s.replace("$", "") not in flat:
            missing.append("%s: %s" % (what, s))

    def rate(res, lab):
        return "%.1f" % (100 * res["cells"][lab]["success"]["tight"]["rate"])

    def diff(r):                  # difference with interval, as in the tables
        return "%s (%s to %s)" % (num(100 * r["diff"]), num(100 * r["ci"][0]), num(100 * r["ci"][1]))

    def gain(r):                  # gain stated as a positive number with its interval
        return (("%.1f" % (-100 * r["diff"])), "%.1f to %.1f" % (-100 * r["ci"][1], -100 * r["ci"][0]))

    for arm in ("F0", "B1", "P", "C03", "B1xy", "Ps", "B2s", "B4s", "Pf"):
        row = " & ".join(rate(f4, "%s_Hs%s" % (arm, hs)) for hs in ("2.0", "3.0", "4.0"))
        need(row + " \\\\", "Phase 4 success row " + arm)
    for name in ("Ps_minus_B2s", "Ps_minus_B4s", "Ps_minus_Pf", "Ps_minus_B1", "Ps_minus_C03"):
        for hs in ("2.0", "3.0"):
            need(diff(f4["contrasts"]["%s_Hs%s" % (name, hs)]), "%s Hs%s" % (name, hs))
    for hs in ("2.0", "3.0"):
        for name in ("P_minus_B1", "C03_minus_B1"):
            for s in gain(f4["contrasts"]["%s_Hs%s" % (name, hs)]):
                need(s, "Phase 4 %s Hs%s" % (name, hs))
        r = f4["contrasts"]["P_minus_C03_Hs" + hs]
        for v in (r["diff"], r["ci"][0], r["ci"][1]):
            need("%+.1f" % (100 * v), "Phase 4 P minus C03 Hs" + hs)
    for hs in ("2.0", "3.0", "4.0"):
        s = f4["horizontal_share"]["Hs" + hs]
        need("%.2f (%.2f to %.2f)" % (s["share"], s["ci"][0], s["ci"][1]), "horizontal share Hs" + hs)
    for hs in ("2.0", "3.0"):
        r, s = f5["primary"]["Hs" + hs], f5["secondary"]["Hs" + hs]
        row = " & ".join(rate(f5, "%s_Hs%s" % (a, hs)) for a in ("B1", "P", "C03"))
        need("%s & %s & %s & %.2g \\\\" % (hs, row, diff(r), r["p"]), "Phase 5 row Hs" + hs)
        for name in ("P_minus_B1", "C03_minus_B1"):
            for t in gain(s[name]):
                need(t, "Phase 5 %s Hs%s" % (name, hs))
        sh = s["share_of_gain_reproduced"]
        need("%.2f (%.2f to %.2f)" % (sh["share"], sh["ci"][0], sh["ci"][1]), "share of gain Hs" + hs)
        for arm in ("B1", "P", "C03"):
            for key in ("vn", "pos"):
                need(str(f5["causes"]["%s_Hs%s" % (arm, hs)][key]), "Phase 5 %s failures %s Hs%s" % (key, arm, hs))
    for row in f5["sweep"]:
        if row["k"] == 0.8:
            for s in gain(dict(diff=-row["P_minus_C03"]["diff"], ci=[-row["P_minus_C03"]["ci"][1], -row["P_minus_C03"]["ci"][0]])):
                need(s, "sweep k 0.8 Hs%.1f" % row["hs"])
    return checked, missing


def changing():
    """The numbers of ch5e.tex (Phase 6), and the main ones in the abstract and the conclusion, against results/phase6."""
    def flat(name):
        return open(os.path.join(HERE, name), encoding="utf-8").read().replace("$", "")
    texts = {n: flat(n) for n in ("ch5e.tex", "abstract.tex", "ch6.tex", "ch5c.tex")}
    a = json.load(open(os.path.join(ROOT, "results", "phase6", "e23_changing_coverage.json")))
    b = json.load(open(os.path.join(ROOT, "results", "phase6", "e25_changing_landing.json")))
    missing, checked = [], 0

    def need(s, what, files=("ch5e.tex",)):
        nonlocal checked
        for f in files:
            checked += 1
            if s.replace("$", "") not in texts[f]:
                missing.append("%s: %s (%s)" % (what, s, f))

    M = a["cells"]
    cov = lambda c, m, ch, lead, w: M[c]["methods"][m]["coverage"][ch][lead][w]
    three = lambda vals: "%.2f, %.2f and %.2f" % tuple(vals)
    # table of R10
    for m in ("P", "Pw", "Pf", "B2", "B4old", "B4new"):
        row = [cov("R10", m, 1, j, 1) for j in range(3)] + [cov("R10", m, 1, j, 2) for j in range(3)]
        need("%s & %s \\\\" % (m, " & ".join("%.2f" % v for v in row)), "R10 row " + m)
    # table of the other cells
    lab = {"F10": "F10, H_s 3.0 to 1.0, 10 s", "R60": "R60, H_s 1.0 to 3.0, 60 s", "F60": "F60, H_s 3.0 to 1.0, 60 s",
           "M10": "M10, H_s 2.0 to 3.0, 10 s", "M10f": "M10f, H_s 3.0 to 2.0, 10 s"}
    for c, name in lab.items():
        row = []
        for m in ("P", "Pf", "B2"):
            row += [cov(c, m, 1, 1, 1), cov(c, m, 1, 1, 2)]
        need("%s & %s \\\\" % (name, " & ".join("%.2f" % v for v in row)), "other cell " + c)
    # hypotheses of the protocol
    pr = a["primary"]
    for base in ("B2", "Pf"):
        need(", ".join("%.2f (%.2f to %.2f)" % (x["diff"], x["ci"][0], x["ci"][1]) for x in pr["H2_detail"][base][:1]), "H2 %s lead 0.5" % base)
        for x in pr["H2_detail"][base][1:]:
            need("%.2f (%.2f to %.2f)" % (x["diff"], x["ci"][0], x["ci"][1]), "H2 %s lead %.1f" % (base, x["lead_s"]))
    # coverage during the change, recovery, widths
    rc = lambda c, m: M[c]["methods"][m]["ramp_coverage"]
    for m in ("P", "Pf", "B2"):
        need(three(rc("R10", m)), "change window R10 " + m)
    need(three(rc("R60", "P")), "R60 P over the change")
    need(three(rc("R60", "B2")), "R60 B2 over the change")
    rec = lambda c, m: M[c]["methods"][m]["recovery_s"]
    for m in ("Pf", "B2", "Pw"):
        need("%d, %d and %d~s" % tuple(rec("R10", m)), "recovery " + m)
    need("from %d, %d and %d~s after" % tuple(rec("R10", "P")), "recovery P")
    ci = M["R10"]["methods"]["P"]["recovery_ci"]
    need("%d to %d, %d to %d and %d to %d~s" % (ci[0][0], ci[0][1], ci[1][0], ci[1][1], ci[2][0], ci[2][1]), "recovery interval P")
    w = M["R10"]["methods"]["P"]["radius_over_table_b"][1]
    need("%.1f, %.1f and %.1f times the stationary radius" % (w[0][1], w[1][1], w[2][1]), "width W1")
    need("%.1f times at all three leads in W3" % w[1][3], "width W3")
    # F10 and the other channels
    need("(%.2f, %.2f, %.2f) and in W2 (%.2f at all three)" % (cov("F10", "P", 1, 0, 1), cov("F10", "P", 1, 1, 1), cov("F10", "P", 1, 2, 1), cov("F10", "P", 1, 0, 2)), "F10 P")
    need("coverage of P is %.2f (heave), %.2f (roll) and %.2f (pitch), and that of B2 is %.2f, %.2f and %.2f" % (
             tuple(cov("R10", "P", ch, 1, 1) for ch in (0, 2, 3)) + tuple(cov("R10", "B2", ch, 1, 1) for ch in (0, 2, 3))), "other channels")
    # part B
    A = {c: b[c]["arms"] for c in ("R10", "F10")}
    fm = lambda x: ("$-%.1f$" % abs(x)) if round(x, 1) < 0 else "%.1f" % x
    for c in ("R10", "F10"):
        k = b[c]["contrasts"]["P_minus_C03_tight"]
        s_ = lambda arm: "%.1f" % (100 * (1 - A[c][arm]["fail_tight"]["rate"]))
        need("%s & %s & %s \\\\" % (c, " & ".join(s_(x) for x in ("F0", "B1", "C03", "P")),
             "%s (%s to %s) & %.2g" % (fm(100 * k["diff"]), fm(100 * k["ci"][0]), fm(100 * k["ci"][1]), k["p_mcnemar"])), "part B row " + c)
    g = lambda c, key: b[c]["contrasts"][key + "_tight"]
    need("the constant limit gains %.1f points (%.1f to %.1f) in R10 and %.1f points (%.1f to %.1f) in F10" % (
        -100 * g("R10", "C03_minus_B1")["diff"], -100 * g("R10", "C03_minus_B1")["ci"][1], -100 * g("R10", "C03_minus_B1")["ci"][0],
        -100 * g("F10", "C03_minus_B1")["diff"], -100 * g("F10", "C03_minus_B1")["ci"][1], -100 * g("F10", "C03_minus_B1")["ci"][0]), "gain C03")
    need("P gains %.1f points (%.1f to %.1f) and %.1f points (%.1f to %.1f)" % (
        -100 * g("R10", "P_minus_B1")["diff"], -100 * g("R10", "P_minus_B1")["ci"][1], -100 * g("R10", "P_minus_B1")["ci"][0],
        -100 * g("F10", "P_minus_B1")["diff"], -100 * g("F10", "P_minus_B1")["ci"][1], -100 * g("F10", "P_minus_B1")["ci"][0]), "gain P")
    t = lambda c, arm: A[c][arm]["landing_time_s"]
    need("from %.1f to %.1f~s for both margins in R10, and from %.1f to %.1f~s for C03 and %.1f~s for P in F10" % (
        t("R10", "B1"), t("R10", "C03"), t("F10", "B1"), t("F10", "C03"), t("F10", "P")), "landing times")
    need("%.1f~s on average in R10 and %.1f~s in F10" % (A["R10"]["P"]["margin_start_s"], A["F10"]["P"]["margin_start_s"]), "margin start")
    fs = lambda c, i: A[c]["P"]["floor_share"][i]
    need("in %.2f and %.2f of the margin steps at leads of 0.5 and 1.0~s" % (fs("R10", 4), fs("R10", 9)), "floor R10")
    need("the floor is held in %.2f of the steps" % fs("F10", 4), "floor F10")
    fc = {c: b[c]["mechanism"]["failing_criterion"] for c in ("R10", "F10")}
    need("(%d on the normal speed, %d on the position and %d on the horizontal speed each)" % (fc["R10"]["P"]["vn"], fc["R10"]["P"]["pos"], fc["R10"]["P"]["vh"]), "R10 criteria")
    mf = b["F10"]["mechanism"]
    need("its mean over the margin is %.2f~m/s" % mf["P_radius_heave_rate_leads_0.1_0.5_1.0"][0], "F10 first lead radius")
    need("in %d\\,\\%% of the landings that mean is below" % round(100 * mf["P_first_lead_radius_below_0.2_share"]), "share below 0.2")
    need("only %.2f of the steps at a lead of 0.1~s (%.2f in R10, where the radius is %.2f~m/s)" % (
        fs("F10", 0), fs("R10", 0), b["R10"]["mechanism"]["P_radius_heave_rate_leads_0.1_0.5_1.0"][0]), "floor at 0.1 s")
    v = mf["metric_P_minus_C03"]["vn"]
    need("larger by %.3f~m/s on average (interval %.3f to %.3f~m/s)" % (v["mean_diff"], v["ci"][0], v["ci"][1]), "vn difference")
    need("%d landings of P fail the normal-speed limit against %d of C03" % (fc["F10"]["P"]["vn"], fc["F10"]["C03"]["vn"]), "vn failures")
    need("(%d and %d) and on horizontal speed (%d and %d)" % (fc["F10"]["P"]["pos"], fc["F10"]["C03"]["pos"], fc["F10"]["P"]["vh"], fc["F10"]["C03"]["vh"]), "other criteria")
    need("(exact test p = %.3f)" % b["F10"]["contrasts"]["P_minus_C03_tight"]["p_mcnemar"], "McNemar F10")
    # abstract, conclusion and discussion
    b2, pf = pr["H2_detail"], None
    P1 = pr["P_coverage_W1"]
    need("covers %.2f to %.2f at leads of 0.5 to 2.0~s" % (min(P1), max(P1)), "abstract P", ("abstract.tex",))
    need("covers %.2f, %.2f and %.2f at leads of 0.5, 1.0 and 2.0~s in the 20~s that follow, against %.2f, %.2f and %.2f for the Gaussian radius and %.2f, %.2f and %.2f for the fixed level" % (
        tuple(P1) + tuple(cov("R10", "B2", 1, j, 1) for j in range(3)) + tuple(cov("R10", "Pf", 1, j, 1) for j in range(3))), "conclusion coverage", ("ch6.tex",))
    need("(%.2f at 1~s against %.2f to %.2f)" % (rc("R10", "P")[1], min(rc("R10", m)[1] for m in ("Pf", "B2", "B4old")), max(rc("R10", m)[1] for m in ("Pf", "B2", "B4old"))), "conclusion dip", ("ch6.tex",))
    k = b["F10"]["contrasts"]["P_minus_C03_tight"]
    need("%.1f points more often than the constant limit (%.1f to %.1f, borderline)" % (100 * k["diff"], 100 * k["ci"][0], 100 * k["ci"][1]), "conclusion F10", ("ch6.tex",))
    need("P covers %.2f at a lead of 1~s in the 10~s of the change and the Gaussian, fixed-level and old-table intervals %.2f to %.2f" % (
        rc("R10", "P")[1], min(rc("R10", m)[1] for m in ("Pf", "B2", "B4old")), max(rc("R10", m)[1] for m in ("Pf", "B2", "B4old"))), "discussion dip", ("ch5c.tex",))
    return checked, missing


def main():
    tex = open(os.path.join(HERE, "ch5b.tex"), encoding="utf-8").read()
    conf = json.load(open(os.path.join(ROOT, "results", "phase3", "e14_confirm.json")))
    causes = json.load(open(os.path.join(ROOT, "results", "phase3", "failure_causes.json")))
    flat = tex.replace("$", "")      # the tables write some numbers in math mode and some not
    missing, checked = [], 0

    def need(s, what):
        nonlocal checked
        checked += 1
        if s.replace("$", "") not in flat:
            missing.append("%s: %s" % (what, s))

    # Table: success with interval and time
    for hs in ("2.0", "3.0"):
        for arm in ("B2", "B4", "C0", "P"):
            d = conf["cells"]["%s_Hs%s" % (arm, hs)]["describe"]
            r = d["success"]["tight"]
            need("%.1f (%.1f to %.1f)" % (100 * r["rate"], 100 * r["ci"][0], 100 * r["ci"][1]), "success %s Hs%s" % (arm, hs))
            need("%.1f" % d["time"], "time %s Hs%s" % (arm, hs))
        for ref in ("F0", "ar"):
            d = conf["references"]["%s_Hs%s" % (ref, hs)]
            r = d["success"]["tight"]
            need("%.1f (%.1f to %.1f)" % (100 * r["rate"], 100 * r["ci"][0], 100 * r["ci"][1]), "success %s Hs%s" % (ref, hs))
            need("%.1f" % d["time"], "time %s Hs%s" % (ref, hs))
    # decision and contrasts
    for hs in ("2.0", "3.0"):
        dec = conf["decision"]["Hs" + hs]
        need("%.1f points" % dec["g1_gain_points"], "G1 gain Hs" + hs)
        need("%.1f" % dec["g1_ci_points"][0], "G1 low Hs" + hs)
        need("%.1f" % dec["g1_ci_points"][1], "G1 high Hs" + hs)
        need("%.1f" % dec["time_P"], "time P Hs" + hs)
        need("%.1f" % dec["time_B1"], "time B1 Hs" + hs)
        for other, c in dec["comparators"].items():
            need("%s (%s to %s)" % (num(100 * c["diff"]), num(100 * c["ci"][0]), num(100 * c["ci"][1])), "P against %s Hs%s" % (other, hs))
            need(pval(c["p_mcnemar"]), "p P against %s Hs%s" % (other, hs))
    for hs in ("2.0", "3.0"):
        for arm in ("B2", "B4", "C0", "P"):
            c = conf["cells"]["%s_Hs%s" % (arm, hs)]["vs_B1"]["tight"]
            need("%s (%s to %s)" % (num(100 * c["diff"]), num(100 * c["ci"][0]), num(100 * c["ci"][1])), "%s against B1 Hs%s" % (arm, hs))
            need(pval(c["p_mcnemar"]), "p %s against B1 Hs%s" % (arm, hs))
    # failures by limit
    for key, c in causes.items():
        arm, hs = key.split("_Hs")
        row = [c["fail"], c["pos"], c["vn"], c["vh"], c["pos_only"]]
        need(" & ".join(str(v) for v in row), "failures %s" % key)
    # touchdown quantities
    for hs in ("2.0", "3.0"):
        for arm in ("B2", "B4", "C0", "P"):
            m = conf["cells"]["%s_Hs%s" % (arm, hs)]["describe"]["metrics"]
            need("%.3f / %.3f & %.3f / %.3f" % (m["pos_dev"]["median"], m["pos_dev"]["p95"], m["vn"]["median"], m["vn"]["p95"]), "touchdown %s Hs%s" % (arm, hs))
        for ref in ("F0", "ar"):
            m = conf["references"]["%s_Hs%s" % (ref, hs)]["metrics"]
            need("%.3f / %.3f & %.3f / %.3f" % (m["pos_dev"]["median"], m["pos_dev"]["p95"], m["vn"]["median"], m["vn"]["p95"]), "touchdown %s Hs%s" % (ref, hs))
    c4, m4 = followup()
    checked, missing = checked + c4, missing + m4
    c6, m6 = changing()
    checked, missing = checked + c6, missing + m6
    print("%d strings checked, %d missing" % (checked, len(missing)))
    for m in missing:
        print("  missing", m)
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
