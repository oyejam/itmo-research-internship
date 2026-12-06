"""
montecarlo.py - many landings with reproducible seeds, and confidence intervals.

A cell is a dict (JSON friendly) that says which sea, vessel, plant and
controller to use. build_scenario(cell, seed) turns it into a Scenario; the
seed sets the start of the UAV, the sea phases and directions, the vessel
heading wobble, the wind and the measurement noise, so landing number i of
two different cells sees the same random draws where that makes sense.
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import time
from multiprocessing import Pool

import numpy as np
from scipy.stats import beta

from .closed_loop import Scenario, default_start, run_landing
from .paper_deck import GerstnerDeck
from .sea import SeaState
from .tracker import TrackerParams
from .uav import UavParams
from .vessel import Vessel, catamaran, monohull

VESSELS = {"catamaran": catamaran, "monohull": monohull}


def default_cell():
    return dict(
        sea="jonswap",             # "jonswap" or "gerstner" (the paper's three waves)
        hs=1.0, tp=5.0, gamma=3.3, spread=15.0,
        vessel="catamaran",
        plant="nonlinear",         # "linear" or "nonlinear"
        form="soft",
        N=20,
        heading_frame=True,
        uprev_mode="rotors",
        rotor_lag=True, drag=True,
        tau_rotor=0.05,
        att_wn=16.0,
        wind_mean=0.0, wind_sigma=0.0,
        meas_noise=None,           # [position std m, attitude std rad] or None
        forecaster="perfect",
        uncertainty=None,          # Phase 3: deck-relative limits with a margin, see closed_loop._set_margin
        max_time=70.0,
    )


def build_scenario(cell, seed, keep_log=False):
    c = default_cell()
    c.update(cell)
    rng = np.random.default_rng(910000 + int(seed))
    if c["sea"] == "gerstner":
        deck = GerstnerDeck(trial=int(seed))
    else:
        sea = SeaState(c["hs"], c["tp"], gamma=c["gamma"], spread=c["spread"],
                       mean_dir=rng.uniform(-np.pi, np.pi), seed=int(seed))
        deck = Vessel(sea, VESSELS[c["vessel"]](), seed=int(seed))
    wm = c["wind_mean"]
    if np.isscalar(wm):
        ang = rng.uniform(-np.pi, np.pi)
        wm = (wm * np.cos(ang), wm * np.sin(ang), 0.0)
    return Scenario(
        deck=deck, plant=c["plant"], x0=default_start(int(seed)), form=c["form"], N=c["N"],
        max_time=c["max_time"], uav=UavParams(tau_rotor=c["tau_rotor"]),
        tracker=TrackerParams(att_wn=c["att_wn"]),
        heading_frame=c["heading_frame"], uprev_mode=c["uprev_mode"],
        rotor_lag=c["rotor_lag"], drag=c["drag"],
        wind_mean=tuple(wm), wind_sigma=c["wind_sigma"],
        meas_noise=None if c["meas_noise"] is None else tuple(c["meas_noise"]),
        forecaster_spec=c["forecaster"], uncertainty=c["uncertainty"],
        forecast_info=dict(hs=c["hs"], tp=c["tp"], vessel=c["vessel"]),
        seed=int(seed), keep_log=keep_log)


def one(args):
    cell, seed = args
    t0 = time.time()
    r = run_landing(build_scenario(cell, seed))
    out = dict(seed=int(seed), outcome=r["outcome"], steps=int(r["steps"]), mode_end=r["mode_end"],
               ok_paper=bool(r["ok_paper"]), ok_strict=bool(r["ok_strict"]),
               wall=time.time() - t0)
    if "metrics" in r:
        out["metrics"] = r["metrics"]
    if "cal" in r:
        out["cal"] = r["cal"]
    return out


def run_cell(cell, seeds, workers=18):
    jobs = [(cell, s) for s in seeds]
    if workers <= 1:
        return [one(j) for j in jobs]
    with Pool(workers) as p:
        return p.map(one, jobs, chunksize=1)


def clopper_pearson(k, n, alpha=0.05):
    """Exact two-sided confidence interval of a proportion."""
    lo = 0.0 if k == 0 else beta.ppf(alpha / 2.0, k, n - k + 1)
    hi = 1.0 if k == n else beta.ppf(1.0 - alpha / 2.0, k + 1, n - k)
    return float(lo), float(hi)


def summarise(results):
    n = len(results)
    out = dict(n=n)
    for key in ("ok_paper", "ok_strict"):
        k = sum(r[key] for r in results)
        out[key] = dict(k=k, rate=k / n, ci=clopper_pearson(k, n))
    out["landed"] = sum(r["outcome"] == "landed" for r in results)
    out["crash"] = sum(r["outcome"] == "crash" for r in results)
    out["timeout"] = sum(r["outcome"] == "timeout" for r in results)
    land = [r for r in results if "metrics" in r]
    if land:
        for key in ("pos_dev", "vn", "vh", "tilt", "rate_dev"):
            v = np.array([abs(r["metrics"][key]) for r in land])
            out[key] = dict(mean=float(v.mean()), median=float(np.median(v)),
                            p95=float(np.percentile(v, 95)), max=float(v.max()))
        out["time"] = float(np.mean([r["steps"] for r in land]) * 0.1)
    return out
