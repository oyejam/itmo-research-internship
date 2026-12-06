"""
e07_report.py - analysis of the Phase 2 cells (PHASE2_PROTOCOL.md, section 6).

    python experiments/e07_report.py screen      analyses results/phase2/screen/
    python experiments/e07_report.py confirm     analyses results/phase2/confirm/

For every cell: outcome counts, success rates at the loose, standard and tight levels (exact
95 % intervals, approach tumbles left out), median, 95th percentile and CVaR95 of the touchdown
metrics. For every cell that is not a reference: the paired failure-rate contrast against the
reference cell of the same sea and horizon (F0), with bootstrap interval and exact McNemar test.
The gate contrast (section 6) is evaluated at the gate level, which was fixed from the F0
cells (GATE_LEVEL below, see the amendment log of the protocol).

Output: results/phase2/e07_<stage>.json, results/phase2/e07_<stage>.md, figures/phase2_<stage>.png
"""
import glob
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from landing import stats
from _meta import meta

GATE_LEVEL = "tight"          # fixed from the F0 screening cells, protocol section 12
GATE_MARGIN = 0.05
LEVELS = ("loose", "standard", "tight")
METRICS = ("pos_dev", "vn", "vh", "tilt")


def load(stage):
    cells = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "results", "phase2", stage, "*.json"))):
        d = json.load(open(f))
        cells[d["label"]] = d
    return cells


def parse(label):
    """kind, rho, N, Hs from a label such as S_rho0.4_Hs3.0, ar_N30_Hs3.0, F0_Hs2.0."""
    hs = float(re.search(r"Hs([\d.]+)", label).group(1))
    n = re.search(r"_N(\d+)_", label)
    rho = re.search(r"rho([\d.]+)", label)
    kind = "S" if label.startswith("S_") else label.split("_")[0]
    var = re.search(r"_(mono|R6)_", label)
    return dict(kind=kind, hs=hs, N=int(n.group(1)) if n else 20, rho=float(rho.group(1)) if rho else None,
                variant=var.group(1) if var else None)


def reference_label(label):
    p = parse(label)
    mid = ("_" + p["variant"] if p["variant"] else "") + ("_N%d" % p["N"] if p["N"] != 20 else "")
    return "F0%s_Hs%.1f" % (mid, p["hs"])


def describe(cell):
    L = cell["landings"]
    out = dict(counts=stats.counts(L), success={lv: stats.success_rate(L, lv) for lv in LEVELS}, metrics={})
    land = [r for r in L if r["outcome"] == "landed"]
    for key in METRICS:
        v = np.array([abs(r["metrics"][key]) for r in land])
        if key == "tilt":
            v = np.degrees(v)
        if len(v):
            p95, cvar = stats.tail(v)
            out["metrics"][key] = dict(median=float(np.median(v)), p95=p95, cvar95=cvar, max=float(v.max()))
    return out


def analyse(stage):
    cells = load(stage)
    res = dict(meta=meta(), stage=stage, gate_level=GATE_LEVEL, cells={})
    for label, c in cells.items():
        entry = dict(parse(label), n=len(c["landings"]), seeds=c["seeds"], describe=describe(c), contrast={})
        ref = reference_label(label)
        if ref in cells and ref != label:
            for lv in LEVELS:
                entry["contrast"][lv] = stats.paired_failure_contrast(cells[ref]["landings"], c["landings"], lv)
            entry["metric_shift"] = {k: stats.paired_metric(cells[ref]["landings"], c["landings"], k) for k in METRICS}
        res["cells"][label] = entry
    res["gate"] = gate(res["cells"])
    return res


def gate(cells):
    """Gate contrast: R-hold or R-AR, Hs 2.0 or 3.0, horizon 20, failure rate above F0 by at least
    5 points at the gate level with the 95 % interval excluding zero."""
    rows = []
    for label, e in cells.items():
        if e["kind"] in ("hold", "ar") and e["N"] == 20 and e["variant"] is None and e["hs"] in (2.0, 3.0) and GATE_LEVEL in e["contrast"]:
            c = e["contrast"][GATE_LEVEL]
            rows.append(dict(label=label, diff=c["diff"], ci=c["ci"], n=c["n"], p_mcnemar=c["p_mcnemar"],
                             holds=bool(c["diff"] >= GATE_MARGIN and c["ci"][0] > 0.0)))
    return dict(level=GATE_LEVEL, rows=rows, any_holds=any(r["holds"] for r in rows))


def first_level_reaching_margin(cells):
    """The synthetic level that is the first (lowest rho) to reach the margin in screening,
    with its sea (section 7 of the protocol). None if no level does."""
    best = None
    for label, e in cells.items():
        if e["kind"] != "S" or e["variant"] is not None or GATE_LEVEL not in e["contrast"]:
            continue
        c = e["contrast"][GATE_LEVEL]
        if c["diff"] >= GATE_MARGIN and c["ci"][0] > 0.0:
            if best is None or e["rho"] < best[1]:
                best = (label, e["rho"], e["hs"])
    return best


def pct(x):
    return "%.1f" % (100 * x)


def markdown(res):
    cells = res["cells"]
    out = ["# Phase 2 results: %s cells\n" % res["stage"],
           "Success rates exclude approach tumbles; intervals are exact (Clopper-Pearson) 95 %. Contrast = failure rate of the cell minus that of its F0 reference, "
           "same seeds, tumbles dropped in both; interval from 10 000 bootstrap resamples. Gate level: " + res["gate_level"] + ".\n",
           "## Outcomes and success\n",
           "| cell | landed | tumble | crash | timeout | loose % | standard % | tight % (95 % CI) |", "|---|---|---|---|---|---|---|---|"]
    for label, e in cells.items():
        d, c = e["describe"], e["describe"]["counts"]
        s = d["success"]
        out.append("| %s | %d | %d | %d | %d | %s | %s | %s (%s to %s) |" % (
            label, c["landed"], c["tumble"], c["landing_crash"], c["timeout"], pct(s["loose"]["rate"]), pct(s["standard"]["rate"]),
            pct(s["tight"]["rate"]), pct(s["tight"]["ci"][0]), pct(s["tight"]["ci"][1])))
    out += ["", "## Paired contrast against F0 (percentage points of failure, positive = worse than F0)\n",
            "| cell | level | difference | 95 % interval | McNemar p | pairs |", "|---|---|---|---|---|---|"]
    for label, e in cells.items():
        for lv in LEVELS:
            c = e["contrast"].get(lv)
            if c:
                out.append("| %s | %s | %s | %s to %s | %.3g | %d |" % (
                    label, lv, pct(c["diff"]), pct(c["ci"][0]), pct(c["ci"][1]), c["p_mcnemar"], c["n"]))
    out += ["", "## Touchdown metrics of the landings that landed (median, 95th percentile, CVaR95)\n",
            "| cell | position (m) | normal speed (m/s) | horizontal speed (m/s) | tilt (deg) |", "|---|---|---|---|---|"]
    for label, e in cells.items():
        m = e["describe"]["metrics"]
        out.append("| %s | " % label + " | ".join("%.3f / %.3f / %.3f" % (m[k]["median"], m[k]["p95"], m[k]["cvar95"]) for k in METRICS) + " |")
    g = res["gate"]
    out += ["", "## Gate contrast (level %s, margin %d points, realistic forecasters, Hs 2.0 and 3.0)\n" % (g["level"], 100 * GATE_MARGIN),
            "| cell | difference | 95 % interval | holds |", "|---|---|---|---|"]
    for r in g["rows"]:
        out.append("| %s | %s | %s to %s | %s |" % (r["label"], pct(r["diff"]), pct(r["ci"][0]), pct(r["ci"][1]), "yes" if r["holds"] else "no"))
    out.append("\nGate holds in at least one cell: %s." % ("yes" if g["any_holds"] else "no"))
    return "\n".join(out) + "\n"


def figure(res, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    cells = res["cells"]
    with open(os.path.join(ROOT, "results", "phase2", "e04_forecast_error.json")) as f:
        e04 = json.load(f)
    rho_eq = {(c["kind"], c["hs"]): c["rho_mean"] for c in e04["cells"] if c["hull"] == "catamaran"}
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, hs in zip(axs, (1.0, 3.0)):
        ref = cells.get("F0_Hs%.1f" % hs)
        syn = sorted([e for e in cells.values() if e["kind"] == "S" and e["hs"] == hs], key=lambda e: e["rho"])
        for lv, col in zip(LEVELS, ("C2", "C0", "C3")):
            xs = [e["rho"] for e in syn]
            ys = [100 * e["describe"]["success"][lv]["rate"] for e in syn]
            ax.plot(xs, ys, "o-", color=col, label=lv)
            if ref:
                ax.axhline(100 * ref["describe"]["success"][lv]["rate"], color=col, ls=":", lw=0.8)
        for kind, mk in (("hold", "s"), ("ar", "^")):
            e = cells.get("%s_Hs%.1f" % (kind, hs))
            x = rho_eq.get((kind, hs))
            if e and x:
                for lv, col in zip(LEVELS, ("C2", "C0", "C3")):
                    ax.plot([x], [100 * e["describe"]["success"][lv]["rate"]], mk, color=col, mfc="none", ms=9, mew=1.5)
                ax.plot([], [], mk, color="k", mfc="none", label="R-%s at its measured rho (%.2f)" % (kind, x))
        ax.set_xscale("log")
        ax.set_xlabel("synthetic error rho")
        ax.set_title("Hs %.1f m" % hs)
        ax.grid(alpha=0.3)
    axs[0].set_ylabel("success rate (%)")
    for ax in axs:
        ax.legend(fontsize=7, loc="lower left")
    fig.tight_layout()
    fig.savefig(path, dpi=160)


def main():
    stage = sys.argv[1] if len(sys.argv) > 1 else "screen"
    res = analyse(stage)
    out = os.path.join(ROOT, "results", "phase2")
    with open(os.path.join(out, "e07_%s.json" % stage), "w") as f:
        json.dump(res, f, indent=1)
    with open(os.path.join(out, "e07_%s.md" % stage), "w") as f:
        f.write(markdown(res))
    figure(res, os.path.join(ROOT, "figures", "phase2_%s.png" % stage))
    print(markdown(res))
    if stage == "screen":
        print("first synthetic level reaching the margin:", first_level_reaching_margin(res["cells"]))


if __name__ == "__main__":
    main()
