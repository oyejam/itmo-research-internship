"""
check_numbers.py - compare the numbers of the confirmation section of the report (ch5b.tex) with the result files.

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
    print("%d strings checked, %d missing" % (checked, len(missing)))
    for m in missing:
        print("  missing", m)
    sys.exit(1 if missing else 0)


if __name__ == "__main__":
    main()
