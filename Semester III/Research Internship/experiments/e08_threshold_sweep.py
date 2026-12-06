"""
e08_threshold_sweep.py - how much does the Phase 2 conclusion depend on the success limits?
(PHASE2_PROTOCOL.md, section 6: "no conclusion rests on one cutoff")

On the 500-landing confirmation cells:
  A  all four tight limits (position, normal speed, horizontal speed, tilt) multiplied by a
     common factor k from 0.8 to 3.0. k = 1 is the tight level, k = 1.67 gives limits close to the
     standard level (0.5 m, 0.83 m/s, 0.83 m/s, 6.7 deg).
  B  only the limit on the normal speed changed, from 0.3 to 1.2 m/s, the other three at the
     tight values.
For each cell and value: success rate, and for the realistic forecasters the paired failure
difference against F0 of the same sea with its bootstrap interval.

Output: results/phase2/e08_threshold_sweep.json, figures/phase2_threshold_sweep.png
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
from _meta import meta

TIGHT = stats.LEVELS["tight"]
KS = [0.8, 1.0, 1.25, 1.5, 1.67, 2.0, 2.5, 3.0]
VNS = [0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 1.0, 1.2]


def set_level(**lim):
    stats.LEVELS["sweep"] = dict(TIGHT, **lim)


def main():
    cells = {}
    for hs in (2.0, 3.0):
        for kind in ("F0", "hold", "ar"):
            label = "%s_Hs%.1f" % (kind, hs)
            cells[label] = json.load(open(os.path.join(ROOT, "results", "phase2", "confirm", label + ".json")))["landings"]
    res = dict(meta=meta(), A=[], B=[])
    for k in KS:
        set_level(pos=TIGHT["pos"] * k, vn=TIGHT["vn"] * k, vh=TIGHT["vh"] * k, tilt=TIGHT["tilt"] * k)
        res["A"].append(row(cells, dict(k=k, pos=TIGHT["pos"] * k, vn=TIGHT["vn"] * k, vh=TIGHT["vh"] * k, tilt_deg=float(np.degrees(TIGHT["tilt"] * k))), "k"))
    for v in VNS:
        set_level(vn=v)
        res["B"].append(row(cells, dict(vn=v), "vn"))
    with open(os.path.join(ROOT, "results", "phase2", "e08_threshold_sweep.json"), "w") as f:
        json.dump(res, f, indent=1)
    for name, key in (("A (all limits x k)", "A"), ("B (normal speed limit only)", "B")):
        print(name)
        for r in res[key]:
            print("  ", {k: round(v, 3) for k, v in r["limits"].items()},
                  " ".join("%s %.1f(%+.1f)" % (lab, 100 * s["rate"], 100 * s["diff"] if s["diff"] is not None else float("nan"))
                           for lab, s in r["cells"].items() if lab.startswith(("ar", "hold"))))
    figure(res)


def row(cells, limits, tag):
    out = dict(limits=limits, cells={})
    for label, L in cells.items():
        s = stats.success_rate(L, "sweep")
        entry = dict(rate=s["rate"], ci=s["ci"], diff=None, diff_ci=None)
        if not label.startswith("F0"):
            ref = cells["F0_Hs%s" % label.split("Hs")[1]]
            c = stats.paired_failure_contrast(ref, L, "sweep", n_boot=2000)
            entry.update(diff=c["diff"], diff_ci=c["ci"])
        out["cells"][label] = entry
    return out


def figure(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6), sharey=True)
    for ax, key, xkey, xl in ((axs[0], "A", "k", "factor k on all four tight limits"),
                              (axs[1], "B", "vn", "limit on normal speed (m/s), others tight")):
        xs = [r["limits"][xkey] for r in res[key]]
        for label, ls, col in (("F0_Hs3.0", "-", "k"), ("ar_Hs3.0", "-", "C0"), ("hold_Hs3.0", "-", "C3"),
                               ("ar_Hs2.0", "--", "C0"), ("hold_Hs2.0", "--", "C3")):
            ax.plot(xs, [100 * r["cells"][label]["rate"] for r in res[key]], ls, marker="o", ms=3, color=col, label=label)
        ax.set_xlabel(xl)
        ax.grid(alpha=0.3)
    axs[0].set_ylabel("success rate (%)")
    axs[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(ROOT, "figures", "phase2_threshold_sweep.png"), dpi=160)


if __name__ == "__main__":
    main()
