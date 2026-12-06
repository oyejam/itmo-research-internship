import json
import os

import numpy as np
import pytest

from landing.forecast import (ArForecaster, DECK_SD, NoisyHoldForecaster, PerfectForecaster,
                              SyntheticErrorForecaster, make_forecaster, POSE, RATE)
from landing.sea import SeaState
from landing.vessel import Vessel, catamaran

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")


def _deck(seed=4, hs=2.0, tp=7.0):
    return Vessel(SeaState(hs, tp, mean_dir=0.4, seed=seed), catamaran(), seed=seed)


class _Waves:
    """A deck made of a few sinusoids, enough to test a predictor."""

    def deck_state(self, t):
        t = np.atleast_1d(np.asarray(t, float))
        out = np.zeros((len(t), 12))
        out[:, 2] = 0.4 * np.sin(0.9 * t) + 0.2 * np.sin(1.3 * t + 1.0)
        out[:, 3] = 0.05 * np.sin(1.1 * t + 0.3)
        out[:, 4] = 0.04 * np.sin(0.8 * t + 2.0) + 0.02 * np.sin(1.7 * t)
        return out


class _NoFuture(_Waves):
    """Raises if anything but the warm-up (times before zero) is asked for."""

    def deck_forecast(self, t, n, dt):
        raise AssertionError("the forecaster read the future of the deck")

    def deck_state(self, t):
        t = np.atleast_1d(np.asarray(t, float))
        assert np.all(t < 0.0), "the forecaster read the deck after t = 0"
        return super().deck_state(t)


def test_deck_sd_table_matches_the_phase1_statistics():
    with open(os.path.join(ROOT, "results", "phase1", "e01_sea_vessel.json")) as f:
        stats = json.load(f)["deck_statistics"]
    for (vessel, hs), (h, r, p) in DECK_SD.items():
        s = stats["Hs %s Tp %s %s" % (hs, {0.5: 3.5, 1.0: 5.0, 2.0: 7.0, 3.0: 8.7}[hs], vessel)]
        assert h == pytest.approx(s["heave_std"], rel=1e-3)
        assert r == pytest.approx(np.deg2rad(s["roll_std_deg"]), rel=1e-3)
        assert p == pytest.approx(np.deg2rad(s["pitch_std_deg"]), rel=1e-3)


def test_perfect_forecaster_returns_the_truth():
    d = _deck()
    f = make_forecaster("perfect", d, 1)
    assert np.array_equal(f.predict(12.3, 20, 0.1), d.deck_forecast(12.3, 20, 0.1))
    z = make_forecaster(dict(kind="synthetic", rho=0.0), d, 1, dict(hs=2.0, tp=7.0, vessel="catamaran"))
    assert isinstance(z, PerfectForecaster)


def test_synthetic_error_has_the_requested_rms_and_grows_with_lead():
    d = _deck()
    rho, sd = 0.4, DECK_SD[("catamaran", 2.0)]
    f = SyntheticErrorForecaster(d, rho, sd, tc=3.5, seed=3)
    n, dt, steps = 20, 0.1, 40000
    err = np.zeros((steps, n, 3))
    for k in range(steps):
        t = 10.0 + k * dt
        err[k] = (f.predict(t, n, dt) - d.deck_forecast(t, n, dt))[:, list(POSE)]
    rms = np.sqrt((err ** 2).mean(axis=0))                       # (n, 3)
    lead = dt * np.arange(1, n + 1)
    expected = rho * np.asarray(sd)[None, :] * (lead[:, None] / 2.0)
    assert np.allclose(rms, expected, rtol=0.05)
    # the error persists from one control step to the next
    e = err[:, -1, 0]
    assert np.corrcoef(e[:-1], e[1:])[0, 1] > 0.95


def test_synthetic_rates_are_the_derivative_of_the_pose_error():
    d = _deck()
    f = SyntheticErrorForecaster(d, 0.8, DECK_SD[("catamaran", 3.0)], tc=4.0, seed=5)
    p = f.predict(20.0, 20, 0.1)
    e = p - d.deck_forecast(20.0, 20, 0.1)
    for c in range(3):
        slope = np.diff(e[:, POSE[c]]) / 0.1
        assert np.allclose(e[1:, RATE[c]], slope, atol=1e-12)
        assert np.allclose(e[:, RATE[c]], e[0, RATE[c]])
    other = [0, 1, 5, 6, 7, 11]
    assert np.allclose(e[:, other], 0.0)


def test_synthetic_error_is_reproducible_and_depends_on_the_seed():
    d = _deck()
    kw = dict(rho=0.2, sd=DECK_SD[("catamaran", 2.0)], tc=3.5)
    a = SyntheticErrorForecaster(d, seed=1, **kw).predict(5.0, 20, 0.1)
    b = SyntheticErrorForecaster(d, seed=1, **kw).predict(5.0, 20, 0.1)
    c = SyntheticErrorForecaster(d, seed=2, **kw).predict(5.0, 20, 0.1)
    assert np.array_equal(a, b) and not np.allclose(a, c)


@pytest.mark.parametrize("kind", ["hold", "ar"])
def test_observing_forecasters_never_read_the_future(kind):
    d = _NoFuture()
    f = make_forecaster(dict(kind=kind), d, 7)
    full = _Waves()
    for k in range(40):
        t = 0.1 * k
        f.observe(t, full.deck_state(t)[0])
        out = f.predict(t, 20, 0.1)
    assert out.shape == (20, 12) and np.all(np.isfinite(out))


def test_ar_forecast_of_a_sum_of_sinusoids_is_accurate_without_noise():
    d = _Waves()
    f = ArForecaster(d, seed=1, sigma_heave=0.0, sigma_att=0.0)
    for k in range(200):
        t = 0.1 * k
        f.observe(t, d.deck_state(t)[0])
    t = 0.1 * 199
    p = f.predict(t, 20, 0.1)
    truth = d.deck_state(t + 0.1 * np.arange(1, 21))
    signal_sd = d.deck_state(np.arange(0.0, 300.0, 0.1)).std(axis=0)
    for c in POSE:
        assert np.sqrt(np.mean((p[:, c] - truth[:, c]) ** 2)) < 0.03 * signal_sd[c]
    # the constant velocity forecaster is clearly worse over 2 s
    h = NoisyHoldForecaster(d, seed=1, sigma_heave=0.0, sigma_att=0.0)
    for k in range(200):
        h.observe(0.1 * k, d.deck_state(0.1 * k)[0])
    ph = h.predict(t, 20, 0.1)
    e_ar = np.sqrt(np.mean((p[:, 2] - truth[:, 2]) ** 2))
    e_h = np.sqrt(np.mean((ph[:, 2] - truth[:, 2]) ** 2))
    assert e_ar < e_h


@pytest.mark.parametrize("kind", ["hold", "ar"])
def test_observing_forecasters_are_reproducible_from_the_seed(kind):
    d = _Waves()

    def run(seed):
        f = make_forecaster(dict(kind=kind), d, seed)
        for k in range(30):
            f.observe(0.1 * k, d.deck_state(0.1 * k)[0])
        return f.predict(2.9, 20, 0.1)

    assert np.array_equal(run(3), run(3)) and not np.allclose(run(3), run(4))


def test_the_default_scenario_still_uses_the_perfect_forecast():
    from landing.montecarlo import build_scenario
    sc = build_scenario(dict(hs=1.0, tp=5.0), 5)
    f = make_forecaster(sc.forecaster_spec, sc.deck, 5, sc.forecast_info)
    assert isinstance(f, PerfectForecaster)
