"""
e10_attribution.py - Phase 3, step 0 (PHASE3_PROTOCOL.md, section 4): which forecast coordinate causes the loss?

Catamaran, Hs 3.0 m, plant R5, controller B0, 100 landings (seeds 2000 to 2099). The forecast is the
truth plus the synthetic error of Phase 2 (rho = 0.7, about the error of R-AR) on one coordinate at a
time (heave, roll, pitch) and on all three. Descriptive. It changes no parameter and no decision rule.

A second part, `horizontal_error()`, measures the horizontal forecast error of R-AR itself (it extrapolates
x, y and yaw of the deck at constant velocity), which the synthetic family leaves exact. It needs no landings.

Output: results/phase3/attribution/<label>.json (one file per cell, skipped if present),
        results/phase3/e10_attribution.md, results/phase3/e10_horizontal_forecast_error.json
Usage:  python experiments/e10_attribution.py [workers] [n_landings]
        python experiments/e10_attribution.py report        (tables from the stored cells, then the horizontal check)
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e05_screen import base, run_labelled

RHO = 0.7
CASES = [("heave", (True, False, False)), ("roll", (False, True, False)), ("pitch", (False, False, True)),
         ("all", (True, True, True))]


def report():
    from landing import stats
    T = stats.LEVELS["tight"]
    ref = json.load(open(os.path.join(ROOT, "results", "phase2", "screen", "F0_Hs3.0.json")))["landings"]
    rows = [("F0", ref)]
    for name, _ in CASES:
        rows.append(("S rho %g, %s only" % (RHO, name) if name != "all" else "S rho %g, all three" % RHO,
                     json.load(open(os.path.join(ROOT, "results", "phase3", "attribution", "S_rho%g_%s_Hs3.0.json" % (RHO, name))))["landings"]))
    rows.append(("R-AR (Phase 2)", json.load(open(os.path.join(ROOT, "results", "phase2", "screen", "ar_Hs3.0.json")))["landings"]))
    L = ["# Phase 3 step 0: which forecast coordinate causes the loss (catamaran, Hs 3.0, 100 landings, seeds 2000 to 2099)\n",
         "| forecast | tight success % | difference from F0 (points, 95 % interval) | fail position | fail normal speed | fail horizontal speed | fail tilt |",
         "|---|---|---|---|---|---|---|"]
    for name, land in rows:
        ok = [r for r in land if r["outcome"] == "landed"]
        f = lambda k, lim: sum(abs(r["metrics"][k]) >= lim for r in ok)
        c = stats.paired_failure_contrast(ref, land, "tight") if name != "F0" else dict(diff=0.0, ci=(0.0, 0.0))
        L.append("| %s | %.0f | %+.0f (%+.0f to %+.0f) | %d | %d | %d | %d |" % (
            name, 100 * stats.success_rate(land, "tight")["rate"], 100 * c["diff"], 100 * c["ci"][0], 100 * c["ci"][1],
            f("pos_dev", T["pos"]), f("vn", T["vn"]), f("vh", T["vh"]), f("tilt", T["tilt"])))
    with open(os.path.join(ROOT, "results", "phase3", "e10_attribution.md"), "w") as fh:
        fh.write("\n".join(L) + "\n")
    print("\n".join(L))
    horizontal_error()


def horizontal_error():
    """RMS error of the R-AR forecast of the deck x, y (m) and yaw (deg) at 0.5, 1 and 2 s, Hs 3.0, catamaran."""
    from landing.forecast import make_forecaster
    from landing.sea import SeaState
    from landing.vessel import Vessel, catamaran
    errs = {0.5: [], 1.0: [], 2.0: []}
    for i in range(4):
        seed = 6000 + i
        rng = np.random.default_rng(seed)
        deck = Vessel(SeaState(3.0, 8.7, mean_dir=rng.uniform(-np.pi, np.pi), seed=seed), catamaran(), seed=seed)
        tt = np.arange(0, 302.1, 0.1)
        D = deck.deck_state(tt)
        f = make_forecaster(dict(kind="ar"), deck, seed)
        for k in range(3000):
            f.observe(tt[k], D[k])
            if k % 5 == 0:
                p = f.predict(tt[k], 20, 0.1)
                for h, j in ((0.5, 4), (1.0, 9), (2.0, 19)):
                    errs[h].append(np.r_[p[j, 0:2] - D[k + j + 1, 0:2], p[j, 5] - D[k + j + 1, 5]])
    out = {}
    for h, v in errs.items():
        v = np.array(v)
        out[str(h)] = dict(x_m=float(np.sqrt((v[:, 0] ** 2).mean())), y_m=float(np.sqrt((v[:, 1] ** 2).mean())),
                           yaw_deg=float(np.degrees(np.sqrt((v[:, 2] ** 2).mean()))))
    with open(os.path.join(ROOT, "results", "phase3", "e10_horizontal_forecast_error.json"), "w") as fh:
        json.dump(dict(seeds=[6000, 6003], hs=3.0, rms=out), fh, indent=1)
    print("horizontal forecast error of R-AR:", out)


def main():
    if len(sys.argv) > 1 and sys.argv[1] == "report":
        return report()
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 100
    seeds = list(range(2000, 2000 + n))
    outdir = os.path.join(ROOT, "results", "phase3", "attribution")
    os.makedirs(outdir, exist_ok=True)
    for name, mask in CASES:
        cell = dict(base(3.0, 8.7), forecaster=dict(kind="synthetic", rho=RHO, coords=list(mask)))
        run_labelled("S_rho%g_%s_Hs3.0" % (RHO, name), cell, seeds, outdir, workers, meta_kw=dict(protocol="PHASE3_PROTOCOL.md", phase3=True))
    report()


if __name__ == "__main__":
    main()
