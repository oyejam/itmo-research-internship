import numpy as np
import pytest

from landing import stats


def rec(seed, outcome="landed", mode_end="LANDED", pos=0.1, vn=0.2, vh=0.2, tilt_deg=1.0, vz=0.2):
    r = dict(seed=seed, outcome=outcome, mode_end=mode_end, steps=100)
    if outcome == "landed":
        r["metrics"] = dict(pos_dev=pos, vn=vn, vh=vh, tilt=np.deg2rad(tilt_deg), vz_rel=vz, rate_dev=0.1)
    return r


def test_classes():
    assert stats.classify(rec(1)) == "landed"
    assert stats.classify(rec(1, "crash", "GET_ALTITUDE")) == "tumble"
    assert stats.classify(rec(1, "crash", "TRACKING_STABLE")) == "tumble"
    assert stats.classify(rec(1, "crash", "FLARE")) == "landing_crash"
    assert stats.classify(rec(1, "crash", "DESCENT")) == "landing_crash"
    assert stats.classify(rec(1, "timeout", "TRACKING")) == "timeout"


def test_levels_are_nested():
    good = rec(1, pos=0.1, vn=0.3, vh=0.3, tilt_deg=2.0)
    mid = rec(2, pos=0.4, vn=0.7, vh=0.9, tilt_deg=6.0)
    loose_only = rec(3, pos=0.8, vn=1.5, vh=2.0, tilt_deg=20.0, vz=1.0)
    for r, expected in ((good, (True, True, True)), (mid, (True, True, False)), (loose_only, (True, False, False))):
        assert (stats.meets(r, "loose"), stats.meets(r, "standard"), stats.meets(r, "tight")) == expected
    assert not stats.meets(rec(4, "crash", "FLARE"), "loose")


def test_each_tight_limit_binds():
    ok = dict(pos=0.29, vn=0.49, vh=0.49, tilt_deg=3.9)
    assert stats.meets(rec(1, **ok), "tight")
    for key, bad in (("pos", 0.31), ("vn", 0.51), ("vh", 0.51), ("tilt_deg", 4.1)):
        assert not stats.meets(rec(1, **dict(ok, **{key: bad})), "tight")


def test_paired_contrast_known_case():
    # a never fails; b fails in 20 of 100 seeds, all of them not failing in a
    a = [rec(s) for s in range(100)]
    b = [rec(s) if s >= 20 else rec(s, pos=0.9) for s in range(100)]
    c = stats.paired_failure_contrast(a, b, "standard", n_boot=2000)
    assert c["n"] == 100 and c["diff"] == pytest.approx(0.2)
    assert c["ci"][0] > 0.1 and c["ci"][1] < 0.3
    assert c["b_only"] == 20 and c["a_only"] == 0 and c["p_mcnemar"] < 1e-5


def test_identical_cells_give_zero_contrast():
    a = [rec(s) for s in range(50)]
    c = stats.paired_failure_contrast(a, list(a), "tight", n_boot=500)
    assert c["diff"] == 0.0 and c["p_mcnemar"] == 1.0 and c["ci"] == (0.0, 0.0)


def test_tumbles_are_dropped_from_both_sides_of_the_pair():
    a = [rec(s) for s in range(10)]
    b = list(a)
    b[3] = rec(3, "crash", "TRACKING")
    a2 = list(a)
    a2[7] = rec(7, "crash", "GET_ALTITUDE")
    c = stats.paired_failure_contrast(a2, b, "standard", n_boot=200)
    assert c["n"] == 8
    assert stats.success_rate(b, "standard")["n"] == 9


def test_seed_mismatch_is_refused():
    a = [rec(s) for s in range(5)]
    b = [rec(s + 1) for s in range(5)]
    with pytest.raises(AssertionError):
        stats.paired_failure_contrast(a, b, "standard")


def test_tail_statistics():
    p, cvar = stats.tail(np.arange(1, 101), 95.0)
    assert p == pytest.approx(95.05) and cvar == pytest.approx(98.0)


def test_paired_metric_shifts():
    a = [rec(s, vn=0.2) for s in range(30)]
    b = [rec(s, vn=0.2 + 0.01 * (s % 5 + 1)) for s in range(30)]
    d = stats.paired_metric(a, b, "vn", n_boot=500)
    assert d["n"] == 30 and d["mean_diff"] == pytest.approx(0.03) and d["ci"][0] > 0 and d["p_wilcoxon"] < 1e-4
