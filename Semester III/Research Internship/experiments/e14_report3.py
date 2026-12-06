"""
e14_report3.py - analysis of the Phase 3 cells (PHASE3_PROTOCOL.md, section 9).

    python experiments/e14_report3.py screen      cells of results/phase3/screen, references from results/phase2/screen
    python experiments/e14_report3.py confirm     cells of results/phase3/confirm, references from results/phase2/confirm

For every cell: outcome counts, success at the loose, standard and tight levels (exact 95 % intervals, approach
tumbles left out), mean landing time, touchdown metrics, the coverage at touchdown (arms with intervals).
Paired failure-rate contrasts, same seeds and tumbles dropped on both sides: each arm against B1 (R-AR without
constraint) and against F0; P against C0, B2, B4 (and P-M, P-vt in screening); paired landing-time contrasts.
For the confirmation: the decision rules G1 to G3 of section 9 for each sea, the threshold sweep of Phase 2
applied to the Phase 3 cells, and the frontier (success against mean landing time) from the screening cells.

Output: results/phase3/e14_<stage>.json and .md, figures/phase3_<stage>.png (and phase3_frontier.png, screen)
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

LEVELS = ("loose", "standard", "tight")
METRICS = ("pos_dev", "vn", "vh", "tilt")
GATE = "tight"
G1_MARGIN = 0.05
TIME_VS_B1 = 1.15
TIME_VS_COMPARATOR = 0.10
KS = [0.8, 1.0, 1.25, 1.5, 1.67, 2.0, 2.5, 3.0]
TIGHT = stats.LEVELS["tight"]


def load_dir(path):
    out = {}
    for f in sorted(glob.glob(os.path.join(path, "*.json"))):
        d = json.load(open(f))
        out[d["label"]] = d["landings"]
    return out


def parse(label):
    hs = float(re.search(r"Hs([\d.]+)", label).group(1))
    a = re.search(r"_a([\d.]+)_", label)
    return dict(arm=label.split("_")[0], hs=hs, alpha=float(a.group(1)) if a else None,
                vessel="monohull" if "_mono_" in label else "catamaran")


def ref_labels(p):
    mid = "_mono" if p["vessel"] == "monohull" else ""
    return "ar%s_Hs%.1f" % (mid, p["hs"]), "F0%s_Hs%.1f" % (mid, p["hs"])


def landing_time(r):
    return 0.1 * r["steps"]


def mean_time(L):
    t = [landing_time(r) for r in L if r["outcome"] == "landed"]
    return float(np.mean(t)) if t else float("nan")


def paired_time(a, b, n_boot=10000, seed=0):
    """Landing time of b minus that of a (s), on the seeds that landed in both."""
    idx = [i for i in range(len(a)) if a[i]["outcome"] == "landed" and b[i]["outcome"] == "landed"]
    if len(idx) < 5:
        return dict(n=len(idx))
    d = np.array([landing_time(b[i]) - landing_time(a[i]) for i in idx])
    rng = np.random.default_rng(seed)
    boots = d[rng.integers(0, len(d), size=(n_boot, len(d)))].mean(axis=1)
    return dict(n=len(idx), mean_diff=float(d.mean()), ci=(float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))))


def describe(L):
    out = dict(counts=stats.counts(L), success={lv: stats.success_rate(L, lv) for lv in LEVELS}, time=mean_time(L), metrics={})
    land = [r for r in L if r["outcome"] == "landed"]
    for key in METRICS:
        v = np.array([abs(r["metrics"][key]) for r in land])
        if key == "tilt":
            v = np.degrees(v)
        if len(v):
            p95, cvar = stats.tail(v)
            out["metrics"][key] = dict(median=float(np.median(v)), p95=p95, cvar95=cvar)
    cov = [r["cal"]["touchdown_coverage"] for r in L if r.get("cal") and r["cal"].get("touchdown_coverage") is not None]
    out["touchdown_coverage"] = np.mean(np.array(cov, float), axis=0).tolist() if cov else None
    cm = [r["cal"]["coverage"] for r in L if r.get("cal")]
    out["flight_coverage"] = np.nanmean(np.array(cm, float), axis=(0, 1)).tolist() if cm else None
    return out


def contrast(a, b):
    """b against a: failure-rate difference at the three levels (positive = b worse)."""
    return {lv: stats.paired_failure_contrast(a, b, lv) for lv in LEVELS}


def analyse(stage):
    mine = load_dir(os.path.join(ROOT, "results", "phase3", stage))
    refs = load_dir(os.path.join(ROOT, "results", "phase2", stage))
    res = dict(meta=meta("PHASE3_PROTOCOL.md", True), stage=stage, gate_level=GATE, cells={}, p_against={}, decision={})
    for label, L in mine.items():
        p = parse(label)
        b1, f0 = ref_labels(p)
        entry = dict(p, n=len(L), describe=describe(L))
        if b1 in refs:
            entry["vs_B1"] = contrast(refs[b1], L)
            entry["time_vs_B1"] = paired_time(refs[b1], L)
            entry["metric_vs_B1"] = {k: stats.paired_metric(refs[b1], L, k) for k in METRICS}
        if f0 in refs:
            entry["vs_F0"] = contrast(refs[f0], L)
        res["cells"][label] = entry
    res["references"] = {k: describe(v) for k, v in refs.items() if k.startswith(("ar", "F0"))}
    # P against each comparator, same sea and vessel
    for label, L in mine.items():
        p = parse(label)
        if p["arm"] != "P" or p["alpha"] is not None:
            continue
        suffix = label[len("P"):]
        row = {}
        for other in ("C0", "B2", "B4", "PM", "Pvt"):
            ol = other + suffix
            if ol in mine:
                row[other] = dict(contrast=contrast(mine[ol], L), time=paired_time(mine[ol], L),
                                  time_ratio=mean_time(L) / mean_time(mine[ol]))
        res["p_against"][label] = row
    if stage == "confirm":
        res["decision"] = decide(res, mine, refs)
        res["sweep"] = sweep(mine, refs)
    else:
        res["frontier"] = frontier(res, mine, refs)
    return res


def decide(res, mine, refs):
    out = {}
    for hs in (2.0, 3.0):
        pl = "P_Hs%.1f" % hs
        if pl not in mine:
            continue
        b1 = refs["ar_Hs%.1f" % hs]
        c1 = stats.paired_failure_contrast(b1, mine[pl], GATE)
        gain = -c1["diff"]
        g1 = bool(gain >= G1_MARGIN and c1["ci"][1] < 0.0)
        tp, tb = mean_time(mine[pl]), mean_time(b1)
        g3a = bool(tp <= TIME_VS_B1 * tb)
        comp = {}
        for other in ("C0", "B2", "B4"):
            ol = "%s_Hs%.1f" % (other, hs)
            if ol not in mine:
                continue
            c = stats.paired_failure_contrast(mine[ol], mine[pl], GATE)
            to = mean_time(mine[ol])
            confounded = bool(abs(tp / to - 1.0) > TIME_VS_COMPARATOR)
            comp[other] = dict(diff=c["diff"], ci=c["ci"], p_mcnemar=c["p_mcnemar"], n=c["n"], time_comparator=to,
                               time_ratio=tp / to, time_confounded=confounded,
                               beats=bool(c["ci"][1] < 0.0))
        g2 = bool(comp) and all(v["beats"] for v in comp.values())
        g3 = g3a and not any(v["time_confounded"] for v in comp.values())
        out["Hs%.1f" % hs] = dict(g1_gain_points=100 * gain, g1_ci_points=(-100 * c1["ci"][1], -100 * c1["ci"][0]), g1=g1,
                                  time_P=tp, time_B1=tb, time_ratio_B1=tp / tb, g3_vs_B1=g3a, comparators=comp, g2=g2, g3=g3)
    seas = list(out.values())
    out["any_sea_g1_and_g3_vs_B1"] = any(s["g1"] and s["g3_vs_B1"] for s in seas)
    out["any_sea_all"] = any(s["g1"] and s["g2"] and s["g3"] for s in seas)
    out["calibrated_3a"] = True            # declared in the amendment log of the protocol (section 13)
    out["provisional_outcome"] = ("strong pass" if out["any_sea_all"] else
                                  "weak pass (or a strong pass that depends on the frontier for a time-confounded comparator)"
                                  if out["any_sea_g1_and_g3_vs_B1"] else "fail")
    return out


def frontier(res, mine, refs):
    """Tight success and mean landing time of P, B2, B4 at the frontier settings (catamaran, Hs 3.0)."""
    rows = []
    for fam in ("P", "B2", "B4"):
        pts = [(0.10 if fam != "B4" else None, "%s_Hs3.0" % fam)]
        for a in (0.5, 0.3, 0.05, 0.01):
            pts.append((a, "%s_a%g_Hs3.0" % (fam, a)))
        for a, lab in pts:
            if lab in mine:
                rows.append(dict(family=fam, alpha=a, label=lab, tight=stats.success_rate(mine[lab], "tight")["rate"],
                                 standard=stats.success_rate(mine[lab], "standard")["rate"], time=mean_time(mine[lab])))
    for lab, name in (("C0_Hs3.0", "C0"), ):
        if lab in mine:
            rows.append(dict(family=name, alpha=None, label=lab, tight=stats.success_rate(mine[lab], "tight")["rate"],
                             standard=stats.success_rate(mine[lab], "standard")["rate"], time=mean_time(mine[lab])))
    b1 = refs["ar_Hs3.0"]
    rows.append(dict(family="B1", alpha=None, label="ar_Hs3.0", tight=stats.success_rate(b1, "tight")["rate"],
                     standard=stats.success_rate(b1, "standard")["rate"], time=mean_time(b1)))
    f0 = refs["F0_Hs3.0"]
    rows.append(dict(family="F0", alpha=None, label="F0_Hs3.0", tight=stats.success_rate(f0, "tight")["rate"],
                     standard=stats.success_rate(f0, "standard")["rate"], time=mean_time(f0)))
    # equal-time comparison: success of B2 and B4 interpolated at the time of each P point
    for fam in ("B2", "B4"):
        pts = sorted([(r["time"], r["tight"]) for r in rows if r["family"] == fam])
        if len(pts) >= 2:
            xs, ys = zip(*pts)
            for r in rows:
                if r["family"] == "P" and xs[0] <= r["time"] <= xs[-1]:
                    r["tight_%s_at_same_time" % fam] = float(np.interp(r["time"], xs, ys))
    return rows


def sweep(mine, refs):
    """Phase 2 threshold sweep on the Phase 3 confirmation cells: all four tight limits times k."""
    out = []
    for hs in (2.0, 3.0):
        cells = {"F0": refs["F0_Hs%.1f" % hs], "B1": refs["ar_Hs%.1f" % hs]}
        for arm in ("C0", "B2", "B4", "P"):
            lab = "%s_Hs%.1f" % (arm, hs)
            if lab in mine:
                cells[arm] = mine[lab]
        for k in KS:
            stats.LEVELS["sweep"] = dict(pos=TIGHT["pos"] * k, vn=TIGHT["vn"] * k, vh=TIGHT["vh"] * k, tilt=TIGHT["tilt"] * k)
            row = dict(hs=hs, k=k, rate={n: stats.success_rate(L, "sweep")["rate"] for n, L in cells.items()}, diff_vs_B1={})
            for n, L in cells.items():
                if n not in ("F0", "B1"):
                    c = stats.paired_failure_contrast(cells["B1"], L, "sweep", n_boot=2000)
                    row["diff_vs_B1"][n] = dict(diff=c["diff"], ci=c["ci"])
            out.append(row)
    stats.LEVELS.pop("sweep", None)
    return out


def pct(x):
    return "%.1f" % (100 * x)


def markdown(res):
    cells, refs = res["cells"], res["references"]
    o = ["# Phase 3 results: %s cells\n" % res["stage"],
         "Success rates exclude approach tumbles; intervals are exact (Clopper-Pearson) 95 %. Contrasts are failure-rate differences on the same "
         "seeds with approach tumbles dropped on both sides (positive = the cell is worse than its reference); intervals from 10 000 bootstrap "
         "resamples. B1 is R-AR without the relative constraint (Phase 2 cell), F0 the perfect forecast. Landing time is the mean over landings that landed.\n",
         "## Outcomes, success and landing time\n",
         "| cell | landed | tumble | crash | timeout | loose % | standard % | tight % (95 % CI) | mean landing time (s) |", "|---|---|---|---|---|---|---|---|---|"]

    def line(label, d):
        c, s = d["counts"], d["success"]
        return "| %s | %d | %d | %d | %d | %s | %s | %s (%s to %s) | %.1f |" % (
            label, c["landed"], c["tumble"], c["landing_crash"], c["timeout"], pct(s["loose"]["rate"]), pct(s["standard"]["rate"]),
            pct(s["tight"]["rate"]), pct(s["tight"]["ci"][0]), pct(s["tight"]["ci"][1]), d["time"])
    for label, d in refs.items():
        o.append(line("ref " + label, d))
    for label, e in cells.items():
        o.append(line(label, e["describe"]))
    o += ["", "## Paired contrast against B1 and F0 (points of failure; negative = better than the reference)\n",
          "| cell | level | vs B1 | 95 % interval | McNemar p | vs F0 | 95 % interval | time vs B1 (s, 95 % interval) |", "|---|---|---|---|---|---|---|---|"]
    for label, e in cells.items():
        for lv in LEVELS:
            c, f = e.get("vs_B1", {}).get(lv), e.get("vs_F0", {}).get(lv)
            t = e.get("time_vs_B1", {})
            ts = "%+.1f (%+.1f to %+.1f)" % (t["mean_diff"], t["ci"][0], t["ci"][1]) if "mean_diff" in t and lv == GATE else ""
            if c and f:
                o.append("| %s | %s | %s | %s to %s | %.3g | %s | %s to %s | %s |" % (
                    label, lv, pct(c["diff"]), pct(c["ci"][0]), pct(c["ci"][1]), c["p_mcnemar"], pct(f["diff"]), pct(f["ci"][0]), pct(f["ci"][1]), ts))
    o += ["", "## P against the other arms (tight level; negative = P has fewer failures)\n",
          "| sea | against | difference (points) | 95 % interval | McNemar p | P time / other time |", "|---|---|---|---|---|---|"]
    for label, row in res["p_against"].items():
        for other, v in row.items():
            c = v["contrast"][GATE]
            o.append("| %s | %s | %s | %s to %s | %.3g | %.2f |" % (label, other, pct(c["diff"]), pct(c["ci"][0]), pct(c["ci"][1]), c["p_mcnemar"], v["time_ratio"]))
    o += ["", "## Touchdown metrics of the landings that landed (median / 95th percentile / CVaR95)\n",
          "| cell | position (m) | normal speed (m/s) | horizontal speed (m/s) | tilt (deg) |", "|---|---|---|---|---|"]
    for label, e in cells.items():
        m = e["describe"]["metrics"]
        if m:
            o.append("| %s | " % label + " | ".join("%.3f / %.3f / %.3f" % (m[k]["median"], m[k]["p95"], m[k]["cvar95"]) for k in METRICS) + " |")
    o += ["", "## Coverage of the issued intervals (mean over landings; channels heave, heave rate, roll, pitch)\n",
          "| cell | coverage during the flight | coverage at the last steps before touchdown |", "|---|---|---|"]
    for label, e in cells.items():
        d = e["describe"]
        if d["flight_coverage"] is not None:
            fl = ", ".join("%.3f" % x for x in d["flight_coverage"])
            td = ", ".join("%.3f" % x for x in np.atleast_1d(d["touchdown_coverage"])) if d["touchdown_coverage"] is not None else ""
            o.append("| %s | %s | %s |" % (label, fl, td))
    if res["stage"] == "confirm":
        o += ["", "## Decision (protocol section 9)\n"]
        D = res["decision"]
        for hs in ("Hs2.0", "Hs3.0"):
            s = D.get(hs)
            if not s:
                continue
            o.append("**%s.** G1: P against B1 gains %.1f points (95 %% interval %.1f to %.1f): %s. P landing time %.1f s, B1 %.1f s (ratio %.2f): G3 against B1 %s."
                     % (hs, s["g1_gain_points"], s["g1_ci_points"][0], s["g1_ci_points"][1], "holds" if s["g1"] else "does not hold",
                        s["time_P"], s["time_B1"], s["time_ratio_B1"], "holds" if s["g3_vs_B1"] else "does not hold"))
            for other, v in s["comparators"].items():
                o.append("- against %s: difference %s points (%s to %s), P time / %s time %.2f%s; P better: %s." % (
                    other, pct(v["diff"]), pct(v["ci"][0]), pct(v["ci"][1]), other, v["time_ratio"],
                    ", time-confounded" if v["time_confounded"] else "", "yes" if v["beats"] else "no"))
            o.append("G2 %s, G3 %s.\n" % ("holds" if s["g2"] else "does not hold", "holds" if s["g3"] else "does not hold"))
        o.append("Provisional reading: **%s** (a time-confounded comparator is decided from the frontier, read from the screening figure)." % D["provisional_outcome"])
        o += ["", "## Threshold sweep (all four tight limits times k; success %, difference to B1 in points)\n",
              "| sea | k | F0 | B1 | C0 | B2 | B4 | P | P minus B1 (95 % interval) |", "|---|---|---|---|---|---|---|---|---|"]
        for r in res["sweep"]:
            d = r["diff_vs_B1"].get("P")
            tail = " | %s (%s to %s) |" % (pct(d["diff"]), pct(d["ci"][0]), pct(d["ci"][1])) if d else " | |"
            o.append("| %.1f | %.2f | " % (r["hs"], r["k"]) + " | ".join(pct(r["rate"][n]) if n in r["rate"] else "" for n in ("F0", "B1", "C0", "B2", "B4", "P")) + tail)
    else:
        o += ["", "## Frontier (catamaran, Hs 3.0, 100 landings): tight success against mean landing time\n",
              "| family | target miss level | tight % | standard % | mean landing time (s) | B2 at same time | B4 at same time |", "|---|---|---|---|---|---|---|"]
        for r in res["frontier"]:
            o.append("| %s | %s | %s | %s | %.1f | %s | %s |" % (
                r["family"], "" if r["alpha"] is None else "%g" % r["alpha"], pct(r["tight"]), pct(r["standard"]), r["time"],
                pct(r["tight_B2_at_same_time"]) if "tight_B2_at_same_time" in r else "", pct(r["tight_B4_at_same_time"]) if "tight_B4_at_same_time" in r else ""))
    return "\n".join(o) + "\n"


def figures(res, stage):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    if stage == "screen":
        fig, ax = plt.subplots(figsize=(6.0, 4.2))
        style = dict(P=("C0", "o"), B2=("C1", "s"), B4=("C2", "^"))
        order = (0.5, 0.3, 0.1, 0.05, 0.01)
        for fam in ("P", "B2", "B4"):
            pts = []
            for a in order:
                for r in res["frontier"]:
                    if r["family"] == fam and (r["alpha"] == a or (fam == "B4" and r["alpha"] is None and a == 0.1)):
                        pts.append((r["time"], 100 * r["tight"], a))
            ax.plot([p[0] for p in pts], [p[1] for p in pts], "-", marker=style[fam][1], color=style[fam][0], label=fam, ms=6, alpha=0.9)
            if fam == "P":
                for t, s, a in pts:
                    ax.annotate("%d %%" % round(100 * (1 - a)), (t, s), textcoords="offset points", xytext=(4, 5), fontsize=7)
        for fam, col, mk in (("C0", "k", "D"), ("B1", "C3", "x"), ("F0", "0.5", "*")):
            for r in res["frontier"]:
                if r["family"] == fam:
                    ax.plot([r["time"]], [100 * r["tight"]], mk, color=col, label=fam, ms=8)
        ax.set_xlabel("mean landing time (s)")
        ax.set_ylabel("tight success (%), 100 landings")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8, loc="center right")
        fig.tight_layout()
        fig.savefig(os.path.join(ROOT, "figures", "phase3_frontier.png"), dpi=160)
        plt.close(fig)
        return
    # confirmation: success with exact intervals and landing time, then the threshold sweep
    refs, cells = res["references"], res["cells"]
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.8), sharey=True)
    for ax, hs in zip(axs, (2.0, 3.0)):
        names, vals, los, his, times = [], [], [], [], []
        for name, src in (("F0", refs.get("F0_Hs%.1f" % hs)), ("B1", refs.get("ar_Hs%.1f" % hs)),
                          ("C0", cells.get("C0_Hs%.1f" % hs, {}).get("describe")), ("B2", cells.get("B2_Hs%.1f" % hs, {}).get("describe")),
                          ("B4", cells.get("B4_Hs%.1f" % hs, {}).get("describe")), ("P", cells.get("P_Hs%.1f" % hs, {}).get("describe"))):
            if not src:
                continue
            s = src["success"]["tight"]
            names.append(name)
            vals.append(100 * s["rate"])
            los.append(100 * (s["rate"] - s["ci"][0]))
            his.append(100 * (s["ci"][1] - s["rate"]))
            times.append(src["time"])
        cols = ["0.55", "C3", "C4", "C1", "C2", "C0"][:len(names)]
        ax.bar(names, vals, yerr=[los, his], color=cols, capsize=3, width=0.65)
        for i, (v, t) in enumerate(zip(vals, times)):
            ax.text(i, 3, "%.1f s" % t, ha="center", fontsize=7, color="white" if cols[i] != "C4" else "black")
        ax.set_title("Hs %.1f m, 500 landings" % hs)
        ax.set_ylim(0, 105)
        ax.grid(axis="y", alpha=0.3)
    axs[0].set_ylabel("tight success (%), 95 % interval")
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "figures", "phase3_confirm.png"), dpi=160)
    plt.close(fig)
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, hs in zip(axs, (2.0, 3.0)):
        rows = [r for r in res["sweep"] if r["hs"] == hs]
        for n, col in (("F0", "k"), ("B1", "C3"), ("C0", "C4"), ("B2", "C1"), ("B4", "C2"), ("P", "C0")):
            if n in rows[0]["rate"]:
                ax.plot([r["k"] for r in rows], [100 * r["rate"][n] for r in rows], "o-", ms=3, color=col, label=n)
        ax.set_xlabel("factor k on all four tight limits")
        ax.set_title("Hs %.1f m" % hs)
        ax.grid(alpha=0.3)
    axs[0].set_ylabel("success rate (%)")
    axs[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "figures", "phase3_sweep.png"), dpi=160)
    plt.close(fig)


def main():
    stage = sys.argv[1] if len(sys.argv) > 1 else "screen"
    res = analyse(stage)
    out = os.path.join(ROOT, "results", "phase3")
    with open(os.path.join(out, "e14_%s.json" % stage), "w") as f:
        json.dump(res, f, indent=1)
    with open(os.path.join(out, "e14_%s.md" % stage), "w") as f:
        f.write(markdown(res))
    figures(res, stage)
    print(markdown(res))


if __name__ == "__main__":
    main()
