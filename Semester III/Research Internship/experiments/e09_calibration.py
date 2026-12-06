"""
e09_calibration.py - Phase 3, part 3a (PHASE3_PROTOCOL.md, section 3.4): does the interval cover as intended?

No landings. The forecaster is R-AR. For each sea state and hull, 20 realisations of 900 s (seeds
6100 to 6119 by default, 6200 to 6219 for the repeat that the protocol allows). The calibrator is
run online next to the forecaster and every interval is scored against the truth when it falls due.

Three estimators: aci (adaptive conformal, marginal), aci_m (the Mondrian version, three regimes of
the predicted deck vertical speed) and gauss (z times the running RMS, baseline B2). The target is
a 90 % interval.

Output: results/phase3/e09_calibration.json, .md, figures/phase3_calibration.png
Usage:  python experiments/e09_calibration.py [workers] [first_seed]
"""
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from landing.calibration import Calibrator, NAMES
from landing.forecast import make_forecaster
from landing.sea import SeaState
from landing.vessel import Vessel, catamaran, monohull
from _meta import meta

OUT = os.path.join(ROOT, "results", "phase3")
FIG = os.path.join(ROOT, "figures")
SEAS = [(0.5, 3.5), (1.0, 5.0), (2.0, 7.0), (3.0, 8.7)]
HULLS = {"catamaran": catamaran, "monohull": monohull}
METHODS = {"aci": dict(method="aci"), "aci_m": dict(method="aci", mondrian=True), "gauss": dict(method="gauss")}
N_REAL, T_END, DT, N = 20, 900.0, 0.1, 20
LEADS = (5, 10, 15, 20)                  # steps, 0.5 to 2.0 s
TARGET, TOL = 0.90, 0.03


def job(args):
    hs, tp, hull, method, seed = args
    rng = np.random.default_rng(seed)
    sea = SeaState(hs, tp, mean_dir=rng.uniform(-np.pi, np.pi), seed=seed)
    deck = Vessel(sea, HULLS[hull](), seed=seed)
    tt = np.arange(0.0, T_END, DT)
    D = deck.deck_state(tt)
    base = make_forecaster(dict(kind="ar"), deck, seed)
    cal = Calibrator(base, deck, seed, dict(METHODS[method], alpha=1.0 - TARGET), n=N, dt=DT, forecaster_spec=dict(kind="ar"))
    for k in range(len(tt)):
        cal.observe(tt[k], D[k])
        cal.predict(tt[k], N, DT)
    s = cal.summary()
    return (hs, hull, method), {k: np.array(s[k]) for k in ("scored", "missed", "scored_regime", "missed_regime", "radius_mean")}


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    seed0 = int(sys.argv[2]) if len(sys.argv) > 2 else 6100
    os.makedirs(OUT, exist_ok=True)
    jobs = [(hs, tp, hull, m, seed0 + i) for hs, tp in SEAS for hull in HULLS for m in METHODS for i in range(N_REAL)]
    t0 = time.time()
    with Pool(workers) as p:
        res = p.map(job, jobs, chunksize=1)
    acc = {}
    for key, v in res:
        a = acc.setdefault(key, {k: 0 for k in v})
        for k in v:
            a[k] = a[k] + v[k]
    out = dict(meta=meta("PHASE3_PROTOCOL.md", True), seeds=[seed0, seed0 + N_REAL - 1], target=TARGET, tolerance=TOL,
               n_real=N_REAL, seconds_per_real=T_END, leads_s=[DT * h for h in LEADS], channels=list(NAMES), cells=[])
    for (hs, hull, method), a in sorted(acc.items()):
        cov = 1.0 - a["missed"] / np.maximum(a["scored"], 1)                          # (n, C)
        covr = 1.0 - a["missed_regime"] / np.maximum(a["scored_regime"], 1)          # (3, n, C)
        out["cells"].append(dict(
            hs=hs, hull=hull, method=method,
            coverage=[[float(cov[h - 1, c]) for c in range(4)] for h in LEADS],
            coverage_regime=[[[float(covr[r, h - 1, c]) for c in range(4)] for h in LEADS] for r in range(3)],
            radius=[[float(a["radius_mean"][h - 1, c] / N_REAL) for c in range(4)] for h in LEADS]))
    for c in out["cells"]:
        d = np.array(c["coverage"])
        c["max_deviation"] = float(np.abs(d - TARGET).max())
        c["worst_regime_deviation"] = float(np.abs(np.array(c["coverage_regime"]) - TARGET).max())
    out["calibrated"] = {m: all(c["max_deviation"] <= TOL for c in out["cells"] if c["method"] == m) for m in METHODS}
    out["wall_s"] = time.time() - t0
    with open(os.path.join(OUT, "e09_calibration.json"), "w") as f:
        json.dump(out, f, indent=1)
    with open(os.path.join(OUT, "e09_calibration.md"), "w") as f:
        f.write(markdown(out))
    figure(out)
    print(markdown(out))


def markdown(out):
    L = ["# Phase 3a: coverage of the 90 % interval of the R-AR forecast\n",
         "Pooled over %d realisations of %d s per cell, seeds %d to %d. Calibrated means every coverage (4 leads, 4 channels, all seas and hulls) lies within %.2f of %.2f.\n" % (
             out["n_real"], out["seconds_per_real"], out["seeds"][0], out["seeds"][1], out["tolerance"], out["target"]),
         "Calibrated: " + ", ".join("%s %s" % (m, "yes" if v else "no") for m, v in out["calibrated"].items()) + "\n",
         "| hull | Hs | method | largest deviation | worst regime deviation | coverage at 0.5 / 1 / 1.5 / 2 s for vz | radius vz at 0.5 / 2 s (m/s) |",
         "|---|---|---|---|---|---|---|"]
    for c in out["cells"]:
        cv = [c["coverage"][i][1] for i in range(4)]
        L.append("| %s | %.1f | %s | %.3f | %.3f | %s | %.3f / %.3f |" % (
            c["hull"], c["hs"], c["method"], c["max_deviation"], c["worst_regime_deviation"],
            " / ".join("%.3f" % v for v in cv), c["radius"][0][1], c["radius"][3][1]))
    return "\n".join(L) + "\n"


def figure(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(10, 3.6))
    cols = {"aci": "C0", "aci_m": "C2", "gauss": "C3"}
    for m, col in cols.items():
        cs = [c for c in out["cells"] if c["method"] == m and c["hull"] == "catamaran"]
        axs[0].plot([c["hs"] for c in cs], [c["coverage"][3][1] for c in cs], "o-", color=col, label=m)
        axs[1].plot([c["hs"] for c in cs], [c["radius"][3][1] for c in cs], "o-", color=col, label=m)
    axs[0].axhline(out["target"], color="k", lw=0.8, ls=":")
    axs[0].set_ylabel("coverage of vz at 2 s")
    axs[1].set_ylabel("mean radius of vz at 2 s (m/s)")
    for a in axs:
        a.set_xlabel("Hs (m)")
        a.grid(alpha=0.3)
    axs[0].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "phase3_calibration.png"), dpi=160)


if __name__ == "__main__":
    main()
