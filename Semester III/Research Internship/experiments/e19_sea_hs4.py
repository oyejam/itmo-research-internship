"""
e19_sea_hs4.py - check of the sea and the vessel at Hs 4.0 m (PHASE4_PROTOCOL.md, section 6). The seas of Phase 1 stop at Hs 3.0 m,
so the new sea state is checked in the same way before any landing is run in it: Hs and peak period from long records of the
120-component sea of the ladder, skewness and kurtosis, mean wave height against the Rayleigh value, the share of the spectrum
energy inside the frequency band of the realisation, and the standard deviations of the deck motion of the catamaran.

Tp 10.0 s follows the pairing of Phase 1 (Tp = 5 sqrt(Hs): 3.5, 5.0, 7.0, 8.7 s for Hs 0.5, 1.0, 2.0, 3.0 m).

Output: results/phase4/e19_sea_hs4.json.   Usage: python experiments/e19_sea_hs4.py
"""
import json
import os
import sys

import numpy as np
from scipy.stats import kurtosis, skew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
from landing.sea import SeaState, jonswap
from landing.vessel import Vessel, catamaran

HS, TP = 4.0, 10.0
OUT = os.path.join(ROOT, "results", "phase4")


def wave_heights(eta):
    """Heights of the zero-up-crossing waves of a record: the mean, the Rayleigh value 0.886 times the RMS height (as in Phase 1), the count."""
    e = eta - eta.mean()
    up = np.where((e[:-1] < 0) & (e[1:] >= 0))[0]
    h = np.array([e[a:b].max() - e[a:b].min() for a, b in zip(up[:-1], up[1:])])
    return float(h.mean()), float(0.886 * np.sqrt(np.mean(h ** 2))), len(h)


def main():
    os.makedirs(OUT, exist_ok=True)
    res = dict(hs=HS, tp=TP, sea=[], deck={})
    dt, T = 0.25, 6 * 3600.0
    t = np.arange(0.0, T, dt)
    for seed in (31, 32, 33):
        sea = SeaState(HS, TP, mean_dir=np.deg2rad(30), seed=seed, n_comp=120)
        eta = sea.elevation(t)
        h_mean, h_ray, n = wave_heights(eta)
        res["sea"].append(dict(seed=seed, hs_record=float(4 * np.std(eta)), mean_height=h_mean, waves=n,
                               rayleigh_mean_height=h_ray,
                               skewness=float(skew(eta)), kurtosis=float(kurtosis(eta, fisher=False))))
    wp = 2 * np.pi / TP
    w = np.linspace(0.05, 12.0, 20000)
    s = jonswap(w, HS, TP)
    band = (w >= 0.5 * wp) & (w <= 4.0 * wp)
    res["band_energy_share"] = float(np.trapezoid(s[band], w[band]) / np.trapezoid(s, w))
    # deck motion of the catamaran, for Hs 4.0 and, with the same settings, for Hs 3.0 as a reference. The roll and pitch depend on the
    # wave direction relative to the heading, so three directions are averaged.
    deck = {}
    for hs, tp in ((3.0, 8.7), (4.0, 10.0)):
        rows = []
        for seed, direction in ((41, 0.4), (42, 1.2), (43, 2.0)):
            sea = SeaState(hs, tp, mean_dir=direction, seed=seed)
            v = Vessel(sea, catamaran(), seed=seed)
            tt = np.arange(0.0, 900.0, 0.1)
            d = np.asarray(v.deck_state(tt), float)
            rows.append([d[:, 2].std(), np.degrees(d[:, 3].std()), np.degrees(d[:, 4].std()), d[:, 8].std()])
        r = np.mean(rows, axis=0)
        deck["Hs %.1f" % hs] = dict(heave_std_m=float(r[0]), roll_std_deg=float(r[1]), pitch_std_deg=float(r[2]),
                                    vertical_speed_std=float(r[3]), runs=3, minutes_each=15, directions_rad=[0.4, 1.2, 2.0])
    res["deck"] = deck
    with open(os.path.join(OUT, "e19_sea_hs4.json"), "w") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
