"""Tests of the counting of tight-level failures by limit (experiments/e15_failure_causes.py)."""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "experiments"))

import e15_failure_causes as e15  # noqa: E402
from landing import stats  # noqa: E402


def rec(pos=0.1, vn=0.3, vh=0.2, tilt_deg=1.0):
    return dict(metrics=dict(pos_dev=pos, vn=vn, vh=vh, tilt=np.deg2rad(tilt_deg)), outcome="landed")


def test_good_landing_is_not_counted():
    c = e15.causes([rec()])
    assert c["fail"] == 0 and c["n"] == 1


def test_each_limit_is_counted_alone():
    L = [rec(pos=0.4), rec(vn=-0.6), rec(vh=0.7), rec(tilt_deg=5.0)]
    c = e15.causes(L)
    assert (c["fail"], c["pos"], c["vn"], c["vh"], c["tilt"]) == (4, 1, 1, 1, 1)
    assert c["pos_only"] == 1 and c["vn_only"] == 1


def test_landing_over_two_limits_is_one_failure_and_not_alone():
    c = e15.causes([rec(pos=0.4, vn=0.6)])
    assert c["fail"] == 1 and c["pos"] == 1 and c["vn"] == 1
    assert c["pos_only"] == 0 and c["vn_only"] == 0


def test_agrees_with_the_success_rule_of_the_stats_module():
    rng = np.random.default_rng(3)
    L = [rec(pos=rng.uniform(0, 0.5), vn=rng.uniform(-0.8, 0.8), vh=rng.uniform(0, 0.8), tilt_deg=rng.uniform(0, 7)) for _ in range(300)]
    failed = sum(1 for r in L if not stats.meets(r, "tight"))
    assert e15.causes(L)["fail"] == failed
