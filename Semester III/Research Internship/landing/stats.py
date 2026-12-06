"""
stats.py - outcome classes, success levels and paired statistics for the Phase 2 analysis
(PHASE2_PROTOCOL.md, section 6).

A landing record is the dict written by montecarlo.one(): outcome, mode_end and, for a
landing, the touchdown metrics. Everything here works on lists of such records that were
run for the same seeds.
"""

from __future__ import annotations

import numpy as np
from scipy.stats import binomtest, wilcoxon

from .montecarlo import clopper_pearson

# success levels, section 6 of the protocol (angles in radians)
LEVELS = {
    "loose": dict(pos=1.0, vz=1.2),
    "standard": dict(pos=0.5, vn=0.8, vh=1.0, tilt=np.deg2rad(8.0)),
    "tight": dict(pos=0.3, vn=0.5, vh=0.5, tilt=np.deg2rad(4.0)),
}
APPROACH_MODES = ("GET_ALTITUDE", "TRACKING", "TRACKING_STABLE")


def classify(r):
    """landed, tumble (crash before the descent), landing_crash, timeout."""
    if r["outcome"] == "landed":
        return "landed"
    if r["outcome"] == "timeout":
        return "timeout"
    return "tumble" if r["mode_end"] in APPROACH_MODES else "landing_crash"


def meets(r, level):
    """True if the record is a landing that meets the level."""
    if r["outcome"] != "landed":
        return False
    m, c = r["metrics"], LEVELS[level]
    if level == "loose":
        return bool(m["pos_dev"] < c["pos"] and abs(m["vz_rel"]) < c["vz"])
    return bool(m["pos_dev"] < c["pos"] and abs(m["vn"]) < c["vn"]
                and m["vh"] < c["vh"] and m["tilt"] < c["tilt"])


def counts(records):
    out = dict(landed=0, tumble=0, landing_crash=0, timeout=0)
    for r in records:
        out[classify(r)] += 1
    return out


def rate(k, n):
    lo, hi = clopper_pearson(int(k), int(n))
    return dict(k=int(k), n=int(n), rate=k / n if n else float("nan"), ci=(lo, hi))


def keep_pairs(a, b):
    """Indices of the seeds where neither record is an approach tumble."""
    assert [x["seed"] for x in a] == [x["seed"] for x in b], "cells were not run for the same seeds"
    return [i for i in range(len(a)) if classify(a[i]) != "tumble" and classify(b[i]) != "tumble"]


def success_rate(records, level):
    """Success rate at a level among the landings that were not approach tumbles."""
    kept = [r for r in records if classify(r) != "tumble"]
    return rate(sum(meets(r, level) for r in kept), len(kept))


def paired_failure_contrast(a, b, level, n_boot=10000, seed=0):
    """Failure rate of b minus failure rate of a, on the seeds free of approach tumbles
    in both cells. Positive means b is worse. Bootstrap 95 % interval over the seeds
    and the exact McNemar test."""
    idx = keep_pairs(a, b)
    fa = np.array([0 if meets(a[i], level) else 1 for i in idx])
    fb = np.array([0 if meets(b[i], level) else 1 for i in idx])
    n = len(idx)
    d = fb - fa
    rng = np.random.default_rng(seed)
    if n == 0:
        return dict(n=0, diff=float("nan"), ci=(float("nan"), float("nan")), p_mcnemar=float("nan"),
                    fail_a=float("nan"), fail_b=float("nan"), b_only=0, a_only=0)
    boots = d[rng.integers(0, n, size=(n_boot, n))].mean(axis=1)
    only_b = int(((fb == 1) & (fa == 0)).sum())          # fails in b only
    only_a = int(((fa == 1) & (fb == 0)).sum())
    p = 1.0 if only_a + only_b == 0 else float(binomtest(only_b, only_a + only_b, 0.5).pvalue)
    return dict(n=int(n), diff=float(d.mean()), ci=(float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))),
                p_mcnemar=p, fail_a=float(fa.mean()), fail_b=float(fb.mean()), b_only=only_b, a_only=only_a)


def tail(values, q=95.0):
    """The q-th percentile and the mean of the values above it (CVaR)."""
    v = np.asarray(values, float)
    if v.size == 0:
        return float("nan"), float("nan")
    p = float(np.percentile(v, q))
    return p, float(v[v >= p].mean())


def paired_metric(a, b, key, n_boot=10000, seed=0):
    """Paired difference b minus a of a touchdown metric (absolute value) on the seeds that
    landed in both cells, with bootstrap interval and Wilcoxon signed-rank p value."""
    idx = [i for i in range(len(a)) if a[i]["outcome"] == "landed" and b[i]["outcome"] == "landed"]
    if len(idx) < 5:
        return dict(n=len(idx))
    va = np.array([abs(a[i]["metrics"][key]) for i in idx])
    vb = np.array([abs(b[i]["metrics"][key]) for i in idx])
    d = vb - va
    rng = np.random.default_rng(seed)
    boots = d[rng.integers(0, len(d), size=(n_boot, len(d)))].mean(axis=1)
    try:
        p = float(wilcoxon(vb, va).pvalue)
    except ValueError:
        p = 1.0
    return dict(n=len(idx), mean_diff=float(d.mean()), ci=(float(np.percentile(boots, 2.5)), float(np.percentile(boots, 97.5))),
                p_wilcoxon=p)
