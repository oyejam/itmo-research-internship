"""Seeds, cell construction and the confidence interval."""
import numpy as np

from landing.montecarlo import build_scenario, clopper_pearson, summarise, one, default_cell


def test_clopper_pearson_known_values():
    lo, hi = clopper_pearson(0, 10)
    assert lo == 0.0 and abs(hi - 0.3085) < 1e-3
    lo, hi = clopper_pearson(10, 10)
    assert hi == 1.0 and abs(lo - 0.6915) < 1e-3
    lo, hi = clopper_pearson(5, 10)
    assert abs(lo - 0.1871) < 1e-3 and abs(hi - 0.8129) < 1e-3
    lo, hi = clopper_pearson(40, 40)
    assert abs(lo - 0.9119) < 1e-3


def test_same_seed_gives_the_same_scenario_and_other_seeds_differ():
    a = build_scenario(dict(hs=1.0, tp=5.0), 5)
    b = build_scenario(dict(hs=1.0, tp=5.0), 5)
    c = build_scenario(dict(hs=1.0, tp=5.0), 6)
    t = np.arange(0.0, 20.0, 1.0)
    assert np.array_equal(a.deck.deck_state(t), b.deck.deck_state(t))
    assert not np.allclose(a.deck.deck_state(t), c.deck.deck_state(t))
    assert np.array_equal(a.x0, b.x0)


def test_cells_with_the_same_seed_share_the_start_and_the_sea():
    a = build_scenario(dict(plant="linear"), 9)
    b = build_scenario(dict(plant="nonlinear", rotor_lag=False), 9)
    t = np.arange(0.0, 20.0, 1.0)
    assert np.array_equal(a.x0, b.x0)
    assert np.array_equal(a.deck.deck_state(t), b.deck.deck_state(t))


def test_a_landing_is_reproducible():
    cell = dict(sea="gerstner", plant="linear", form="box")
    r1, r2 = one((cell, 4)), one((cell, 4))
    assert r1["outcome"] == r2["outcome"] == "landed"
    assert r1["metrics"] == r2["metrics"] and r1["steps"] == r2["steps"]


def test_summary_counts():
    res = [dict(outcome="landed", ok_paper=True, ok_strict=True, steps=300,
                metrics=dict(pos_dev=0.1, vn=-0.3, vh=0.1, tilt=0.01, rate_dev=0.1)),
           dict(outcome="crash", ok_paper=False, ok_strict=False, steps=30)]
    s = summarise(res)
    assert s["n"] == 2 and s["landed"] == 1 and s["crash"] == 1
    assert s["ok_paper"]["k"] == 1 and abs(s["ok_paper"]["rate"] - 0.5) < 1e-12
