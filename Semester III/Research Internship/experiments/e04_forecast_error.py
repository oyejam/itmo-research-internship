"""
e04_forecast_error.py - Phase 2, step 0 of the protocol: how large is the error of the
realistic forecasters (R-hold, R-AR) on the simulated deck motion?

For every sea state, hull and forecaster, 20 realisations of 15 minutes. The forecaster
observes the deck (with its measurement noise) and predicts 2 s ahead every 0.5 s. The
result is the RMS error of heave, roll and pitch at the lead times 0.5, 1.0, 1.5 and 2.0 s,
and the equivalent synthetic level rho (RMS error at 2 s divided by the deck standard
deviation of that coordinate, PHASE2_PROTOCOL.md section 3.1).

Output: results/phase2/e04_forecast_error.json, figures/phase2_forecast_error.png
Usage:  python experiments/e04_forecast_error.py [workers]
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
from landing.forecast import DECK_SD, POSE, make_forecaster
from landing.sea import SeaState
from landing.vessel import Vessel, catamaran, monohull
from _meta import meta

OUT = os.path.join(ROOT, "results", "phase2")
FIG = os.path.join(ROOT, "figures")
SEAS = [(0.5, 3.5), (1.0, 5.0), (2.0, 7.0), (3.0, 8.7)]
HULLS = {"catamaran": catamaran, "monohull": monohull}
LEADS = (5, 10, 15, 20)               # steps of 0.1 s
N_REAL, T_END, DT = 20, 900.0, 0.1


def job(args):
    hs, tp, hull, kind, i = args
    rng = np.random.default_rng(4000 + i)
    sea = SeaState(hs, tp, mean_dir=rng.uniform(-np.pi, np.pi), seed=4000 + i)
    deck = Vessel(sea, HULLS[hull](), seed=4000 + i)
    tt = np.arange(0.0, T_END + 2.1, DT)
    D = deck.deck_state(tt)
    f = make_forecaster(dict(kind=kind), deck, 4000 + i)
    errs = []
    for k in range(int(T_END / DT)):
        f.observe(tt[k], D[k])
        if k % 5 == 0:
            p = f.predict(tt[k], 20, DT)
            errs.append(p[:, list(POSE)] - D[k + 1:k + 21][:, list(POSE)])
    e = np.array(errs)                                   # (m, 20, 3)
    return (hs, hull, kind), (e ** 2).mean(axis=0)       # mean square per lead and coordinate


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    os.makedirs(OUT, exist_ok=True)
    jobs = [(hs, tp, hull, kind, i) for hs, tp in SEAS for hull in HULLS
            for kind in ("hold", "ar") for i in range(N_REAL)]
    t0 = time.time()
    with Pool(workers) as p:
        res = p.map(job, jobs, chunksize=1)
    acc = {}
    for key, ms in res:
        acc.setdefault(key, []).append(ms)
    out = dict(meta=meta(), n_real=N_REAL, seconds_per_real=T_END, leads_s=[DT * k for k in LEADS],
               observation_noise=dict(heave_m=0.02, attitude_deg=0.1), cells=[])
    for (hs, hull, kind), v in sorted(acc.items()):
        rms = np.sqrt(np.mean(v, axis=0))                # (20, 3)
        sd = np.array(DECK_SD[(hull, hs)])
        rho_eq = rms[19] / sd
        out["cells"].append(dict(
            hs=hs, hull=hull, kind=kind,
            rms_heave=[float(rms[k - 1, 0]) for k in LEADS],
            rms_roll_deg=[float(np.degrees(rms[k - 1, 1])) for k in LEADS],
            rms_pitch_deg=[float(np.degrees(rms[k - 1, 2])) for k in LEADS],
            rho_equivalent=[float(r) for r in rho_eq], rho_mean=float(rho_eq.mean())))
    out["wall_s"] = time.time() - t0
    with open(os.path.join(OUT, "e04_forecast_error.json"), "w") as f:
        json.dump(out, f, indent=1)
    print("%-10s %-4s %-5s  rho_eq heave roll pitch   rms heave (m) at 0.5 1.0 1.5 2.0 s" % ("hull", "Hs", "kind"))
    for c in out["cells"]:
        print("%-10s %-4.1f %-5s  %5.2f %5.2f %5.2f      %s" % (
            c["hull"], c["hs"], c["kind"], *c["rho_equivalent"], " ".join("%.3f" % v for v in c["rms_heave"])))
    figure(out)


def figure(out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.3), sharey=True)
    for a, name in zip(axs, ("heave", "roll", "pitch")):
        for kind, ls in (("hold", "--"), ("ar", "-")):
            for hull, col in (("catamaran", "C0"), ("monohull", "C1")):
                xs = [c["hs"] for c in out["cells"] if c["kind"] == kind and c["hull"] == hull]
                j = ("heave", "roll", "pitch").index(name)
                ys = [c["rho_equivalent"][j] for c in out["cells"] if c["kind"] == kind and c["hull"] == hull]
                a.plot(xs, ys, ls, marker="o", color=col, label="%s, %s" % (kind, hull))
        a.set_title(name)
        a.set_xlabel("Hs (m)")
        a.grid(alpha=0.3)
    axs[0].set_ylabel("equivalent rho (RMS error at 2 s / deck sd)")
    axs[0].legend(fontsize=7)
    fig.tight_layout()
    fig.savefig(os.path.join(FIG, "phase2_forecast_error.png"), dpi=160)


if __name__ == "__main__":
    main()
