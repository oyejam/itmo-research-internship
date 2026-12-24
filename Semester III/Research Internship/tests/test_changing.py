import json
import os

import numpy as np
import pytest

from landing.changing import ChangingVessel, changing_deck, stationary_deck
from landing.closed_loop import run_landing
from landing.montecarlo import build_scenario

A, B = (1.0, 5.0), (3.0, 8.7)
ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def test_weights_are_power_complementary_and_flat_outside_the_ramp():
    d = changing_deck(3, A, B, t_c=15.0, ramp=10.0)
    t = np.linspace(-30.0, 60.0, 4001)
    a, b, da, db = d.weights(t)
    assert np.allclose(a ** 2 + b ** 2, 1.0)
    assert np.all(a[t <= 15.0] == 1.0) and np.all(b[t <= 15.0] == 0.0)
    assert np.all(a[t >= 25.0] < 1e-12) and np.all(np.abs(b[t >= 25.0] - 1.0) < 1e-12)
    assert np.all(da[(t < 15.0) | (t > 25.0)] == 0.0) and np.all(db[(t < 15.0) | (t > 25.0)] == 0.0)
    h = 1e-5                                                          # the derivatives of the weights
    a2, b2, _, _ = d.weights(t + h)
    a1, b1, _, _ = d.weights(t - h)
    assert np.allclose((a2 - a1) / (2 * h), da, atol=1e-6) and np.allclose((b2 - b1) / (2 * h), db, atol=1e-6)


def test_the_ramp_must_be_positive():
    va = stationary_deck(1, *A)
    with pytest.raises(ValueError):
        ChangingVessel(va, va, 10.0, 0.0)


def test_before_the_start_the_deck_is_the_stationary_deck_of_sea_a():
    d = changing_deck(7, A, B, t_c=15.0, ramp=10.0)
    t = np.arange(-60.0, 15.0, 0.1)
    assert np.allclose(d.deck_state(t), stationary_deck(7, *A).deck_state(t), atol=1e-12)


def test_the_start_beyond_the_flight_gives_the_stationary_deck():
    d = changing_deck(7, A, B, t_c=1.0e9, ramp=10.0)
    t = np.arange(-60.0, 300.0, 0.1)
    assert np.array_equal(d.deck_state(t), stationary_deck(7, *A).deck_state(t))


def test_stationary_deck_is_the_deck_of_the_monte_carlo_cell():
    cell = dict(hs=2.0, tp=7.0, vessel="catamaran")
    t = np.arange(0.0, 50.0, 0.1)
    assert np.array_equal(build_scenario(cell, 11).deck.deck_state(t), stationary_deck(11, 2.0, 7.0).deck_state(t))


def test_after_the_ramp_the_motion_is_that_of_sea_b():
    d = changing_deck(5, A, B, t_c=15.0, ramp=10.0)
    t = np.arange(25.0, 120.0, 0.1)
    mb = d.vb.motion(t)
    m = d.motion(t)
    for k in ("pos", "vel", "euler", "euler_rate"):
        assert np.allclose(m[k], mb[k], atol=1e-12), k
    assert np.allclose(d.deck_state(t), d.vb.deck_state(t), atol=1e-12)


def test_velocities_and_rates_are_the_derivatives_inside_the_ramp():
    d = changing_deck(5, A, B, t_c=15.0, ramp=10.0)
    t = np.arange(14.0, 26.0, 0.05)
    h = 1e-4
    D = d.deck_state(t)
    Dp, Dm = d.deck_state(t + h), d.deck_state(t - h)
    num = (Dp - Dm) / (2 * h)
    for pos, vel, name in ((0, 6, "x"), (1, 7, "y"), (2, 8, "z"), (3, 9, "roll"), (4, 10, "pitch"), (5, 11, "yaw")):
        assert np.max(np.abs(num[:, pos] - D[:, vel])) < 2e-4, name


def test_the_variance_has_no_dip_when_both_seas_are_alike():
    """Independent seas of the same size: the ensemble variance of the heave stays that of one sea through the ramp."""
    eq = (2.0, 7.0)
    t = np.linspace(15.0, 25.0, 11)
    zs, zs_stat = [], []
    for seed in range(300):
        zs.append(changing_deck(seed, eq, eq, t_c=15.0, ramp=10.0).deck_state(t)[:, 2])
        zs_stat.append(stationary_deck(seed, *eq).deck_state(t)[:, 2])
    ratio = np.mean(np.square(zs)) / np.mean(np.square(zs_stat))
    assert 0.85 < ratio < 1.15
    # and the variance goes from that of A to that of B
    late = np.arange(40.0, 70.0, 1.0)
    sd_a = np.std([stationary_deck(s, *A).deck_state(late)[:, 2] for s in range(60)])
    sd_b = np.std([changing_deck(s, A, B, 15.0, 10.0).deck_state(late)[:, 2] for s in range(60)])
    assert sd_b > 2.0 * sd_a


@pytest.mark.slow
def test_replay_of_stored_phase5_landings():
    """With the start beyond the flight, the changing deck reproduces the stored landings of Phase 5 exactly."""
    for arm, hs in (("P", 2.0), ("C03", 3.0)):
        path = os.path.join(ROOT, "results", "phase5", "%s_Hs%.1f_b0.json" % (arm, hs))
        if not os.path.exists(path):
            pytest.skip("stored Phase 5 results not present")
        with open(path) as f:
            stored = json.load(f)
        cell = stored["cell"]
        for i in range(3):
            seed = stored["seeds"][0] + i
            sc = build_scenario(cell, seed)
            sc.deck = changing_deck(seed, (cell["hs"], cell["tp"]), (cell["hs"], cell["tp"]), t_c=1.0e9, ramp=10.0)
            r = run_landing(sc)
            s = stored["landings"][i]
            assert s["seed"] == seed
            assert r["outcome"] == s["outcome"] and r["steps"] == s["steps"]
            if "metrics" in s:
                for k, v in s["metrics"].items():
                    assert np.allclose(r["metrics"][k], v, rtol=1e-9, atol=1e-12), (arm, hs, seed, k)
