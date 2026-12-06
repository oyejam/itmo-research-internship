"""
e04b_ar_check.py - is the R-AR setting of the protocol a fair choice?

The autoregressive forecaster is fitted with order 20, 30, 60 and 100 on windows of 120 and 300 s,
with and without observation noise, at Hs 1.0 and 3.0 on the catamaran, and its error 2 s ahead is
expressed as the equivalent rho of the protocol (RMS error divided by the deck standard deviation).
Six realisations of 600 s per setting, seeds 5000 to 5005, which are used nowhere else.

Output: results/phase2/e04b_ar_check.txt
Usage:  python experiments/e04b_ar_check.py [workers]      (about 2 hours on 18 workers)
"""
import os
import sys
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
from landing.forecast import ArForecaster, DECK_SD, POSE
from landing.sea import SeaState
from landing.vessel import Vessel, catamaran


def job(a):
    hs, tp, order, window, noise, i = a
    rng = np.random.default_rng(5000 + i)
    sea = SeaState(hs, tp, mean_dir=rng.uniform(-np.pi, np.pi), seed=5000 + i)
    deck = Vessel(sea, catamaran(), seed=5000 + i)
    tt = np.arange(0, 600.0 + 2.1, 0.1)
    D = deck.deck_state(tt)
    kw = {} if noise else dict(sigma_heave=0.0, sigma_att=0.0)
    f = ArForecaster(deck, 5000 + i, order=order, window=window, **kw)
    e = []
    for k in range(6000):
        f.observe(tt[k], D[k])
        if k % 10 == 0:
            p = f.predict(tt[k], 20, 0.1)
            e.append(p[19, list(POSE)] - D[k + 20, list(POSE)])
    e = np.array(e)
    return a[:5], (e ** 2).mean(axis=0)


def main():
    workers = int(sys.argv[1]) if len(sys.argv) > 1 else 18
    jobs = [(hs, tp, o, w, nz, i) for hs, tp in ((1.0, 5.0), (3.0, 8.7)) for o in (20, 30, 60, 100)
            for w in (120.0, 300.0) for nz in (True, False) for i in range(6)]
    with Pool(workers) as p:
        res = p.map(job, jobs, chunksize=1)
    acc = {}
    for k, v in res:
        acc.setdefault(k, []).append(v)
    lines = []
    for k, v in sorted(acc.items()):
        sd = np.array(DECK_SD[("catamaran", k[0])])
        r = np.sqrt(np.mean(v, axis=0)) / sd
        lines.append("Hs %.1f order %3d window %3.0f noise %-5s rho_eq heave %.2f roll %.2f pitch %.2f" % (k[0], k[2], k[3], k[4], *r))
    out = os.path.join(ROOT, "results", "phase2")
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, "e04b_ar_check.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
