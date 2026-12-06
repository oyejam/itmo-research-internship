import numpy as np
import pytest

from landing.calibration import CHAN, Calibrator, IntervalEstimator, _Window
from landing.forecast import ArForecaster, SyntheticErrorForecaster, DECK_SD, make_forecaster, POSE
from landing.sea import SeaState
from landing.vessel import Vessel, catamaran


def run_stream(errors, scale_fn=None, **kw):
    """Feed an error stream (T, 4) to an estimator with one lead: radius issued, error realised
    one step later, as a lead of one step would be. Returns the miss indicator (T, 4)."""
    T = errors.shape[0]
    est = IntervalEstimator(1, **kw)
    reg = np.zeros((1, 4), int)
    miss = np.zeros((T, 4))
    for t in range(T):
        r = est.radius(reg)[0]
        e = np.abs(errors[t])
        m = e > r
        miss[t] = m
        for c in range(4):
            est.update(0, c, 0, float(e[c]), float(m[c]))
    return miss


def test_window_quantile_and_rms():
    w = _Window(5)
    for v in (5.0, 1.0, 3.0, 2.0, 4.0):
        w.push(v)
    assert w.quantile(0.0) == 1.0 and w.quantile(1.0) == 5.0 and w.quantile(0.5) == 3.0
    assert w.rms() == pytest.approx(np.sqrt((25 + 1 + 9 + 4 + 16) / 5))
    w.push(10.0)                                      # 5.0 leaves, 10.0 enters
    assert len(w) == 5 and w.quantile(1.0) == 10.0 and w.sorted == sorted(w.sorted)
    assert w.quantile(0.25) == pytest.approx(np.quantile([1, 3, 2, 4, 10], 0.25))


def test_coverage_on_independent_errors():
    rng = np.random.default_rng(1)
    miss = run_stream(rng.standard_normal((30000, 4)), method="aci", alpha=0.1, gamma=0.01, W=1200)
    assert np.allclose(1.0 - miss[2000:].mean(axis=0), 0.90, atol=0.02)


def test_coverage_on_strongly_correlated_errors():
    rng = np.random.default_rng(2)
    phi = np.exp(-0.1 / 3.5)
    e = np.zeros((40000, 4))
    for t in range(1, e.shape[0]):
        e[t] = phi * e[t - 1] + np.sqrt(1 - phi ** 2) * rng.standard_normal(4)
    miss = run_stream(e, method="aci", alpha=0.1, gamma=0.01, W=1200)
    assert np.allclose(1.0 - miss[3000:].mean(axis=0), 0.90, atol=0.03)


def test_adaptation_after_a_change_of_scale():
    rng = np.random.default_rng(3)
    e = rng.standard_normal((9000, 4))
    e[3000:] *= 3.0
    miss = run_stream(e, method="aci", alpha=0.1, gamma=0.01, W=1200)
    # a fixed-window quantile alone would under-cover for a while; after the window has turned over the coverage is back
    assert np.allclose(1.0 - miss[5000:].mean(axis=0), 0.90, atol=0.03)
    assert (1.0 - miss[3000:3300].mean()) < 0.88          # the change is felt first


def test_gaussian_radius_is_z_times_rms():
    est = IntervalEstimator(1, method="gauss", alpha=0.1, W=100)
    rng = np.random.default_rng(4)
    vals = rng.standard_normal(100) * 2.0
    for v in vals:
        for c in range(4):
            est.update(0, c, 0, abs(float(v)), 0.0)
    r = est.radius(np.zeros((1, 4), int))
    assert np.allclose(r, 1.6448536 * np.sqrt(np.mean(vals ** 2)), rtol=1e-4)


def test_zero_and_const_methods():
    z = IntervalEstimator(3, method="zero").radius(np.zeros((3, 4), int))
    assert np.all(z == 0.0)
    tab = np.arange(12.0).reshape(3, 4)
    c = IntervalEstimator(3, method="const", table=tab, scale=2.0).radius(np.zeros((3, 4), int))
    assert np.array_equal(c, 2.0 * tab)


def test_mondrian_covers_each_regime_while_the_marginal_does_not():
    rng = np.random.default_rng(5)
    T = 40000
    regime = rng.integers(0, 3, T)
    scale = np.array([1.0, 2.0, 5.0])[regime]
    e = rng.standard_normal((T, 4)) * scale[:, None]
    cov = {}
    for R in (1, 3):
        est = IntervalEstimator(1, method="aci", alpha=0.1, gamma=0.01, W=1200, regimes=R)
        hit = np.zeros(T)
        for t in range(T):
            reg = np.full((1, 4), regime[t] if R == 3 else 0)
            r = est.radius(reg)[0]
            m = np.abs(e[t]) > r
            hit[t] = not m[0]
            for c in range(4):
                est.update(0, c, int(reg[0, c]), float(abs(e[t, c])), float(m[c]))
        cov[R] = [hit[3000:][regime[3000:] == k].mean() for k in range(3)]
    assert all(abs(c - 0.9) < 0.03 for c in cov[3])
    assert cov[1][2] < 0.85 and cov[1][0] > 0.97          # the marginal interval misses the noisy regime and over-covers the quiet one


class _Waves:
    def deck_state(self, t):
        t = np.atleast_1d(np.asarray(t, float))
        out = np.zeros((len(t), 12))
        out[:, 2] = 0.4 * np.sin(0.9 * t) + 0.2 * np.sin(1.3 * t + 1.0)
        out[:, 8] = 0.36 * np.cos(0.9 * t) + 0.26 * np.cos(1.3 * t + 1.0)
        out[:, 3] = 0.05 * np.sin(1.1 * t + 0.3)
        out[:, 4] = 0.04 * np.sin(0.8 * t + 2.0)
        return out


class _OnlyThePast(_Waves):
    """Raises if anything at or after t = 0 is requested: the shadow period must not read the flight."""

    def deck_state(self, t):
        t = np.atleast_1d(np.asarray(t, float))
        assert np.all(t < 0.0), "the calibration read the deck at or after t = 0"
        return super().deck_state(t)


class _Stub:
    """A base forecaster with a known output."""

    def observe(self, t, s):
        pass

    def predict(self, t, n, dt):
        out = np.zeros((n, 12))
        out[:, 2] = 1.0
        return out


def test_shadow_period_reads_only_the_past():
    cal = Calibrator(_Stub(), _OnlyThePast(), 1, dict(method="aci", shadow=20.0), n=10)
    assert cal.est.win[0][0][0].ring and len(cal.est.win[0][9][0]) >= 150     # windows are filled before take-off


def test_delayed_feedback_scores_lead_h_exactly_h_steps_later():
    cal = Calibrator(_Stub(), _Waves(), 1, dict(method="const", table=np.zeros((20, 4))), n=20)
    d = _Waves()
    K = 50
    for k in range(K):
        t = 0.1 * k
        cal.observe(t, d.deck_state(t)[0])
        cal.predict(t, 20, 0.1)
    for h in (1, 5, 20):
        assert cal.scored[h - 1, 0] == K - h
    # the error scored for lead h at the last step is that of the forecast issued h steps before
    t_last = 0.1 * (K - 1)
    truth = d.deck_state(t_last)[0][list(CHAN)]
    assert cal.est.win[0][4][0].ring[-1] == pytest.approx(abs(truth[0] - 1.0))


def test_calibrator_does_not_change_the_forecast():
    sea = SeaState(2.0, 7.0, mean_dir=0.3, seed=11)
    deck = Vessel(sea, catamaran(), seed=11)
    a = make_forecaster(dict(kind="ar"), deck, 11)
    b = Calibrator(make_forecaster(dict(kind="ar"), deck, 11), deck, 11, dict(method="aci", shadow=20.0), n=20,
                   forecaster_spec=dict(kind="ar"))
    D = deck.deck_state(0.1 * np.arange(60))
    for k in range(60):
        a.observe(0.1 * k, D[k])
        b.observe(0.1 * k, D[k])
        assert np.array_equal(a.predict(0.1 * k, 20, 0.1), b.predict(0.1 * k, 20, 0.1))
    assert b.radius.shape == (20, 4) and np.all(b.radius >= 0.0)


def test_summary_is_json_friendly():
    import json
    cal = Calibrator(_Stub(), _Waves(), 1, dict(method="const", table=np.ones((20, 4))), n=20)
    d = _Waves()
    for k in range(30):
        cal.observe(0.1 * k, d.deck_state(0.1 * k)[0])
        cal.predict(0.1 * k, 20, 0.1)
        cal.record_phase(k > 10)
    json.dumps(cal.summary())


# ---- additions to the forecasters (Phase 3 step 0 and the shadow period) --------------------

def _deck(seed=4, hs=2.0, tp=7.0):
    return Vessel(SeaState(hs, tp, mean_dir=0.4, seed=seed), catamaran(), seed=seed)


def test_coordinate_mask_keeps_the_unmasked_forecaster_and_isolates_a_coordinate():
    d = _deck()
    kw = dict(rho=0.7, sd=DECK_SD[("catamaran", 2.0)], tc=3.5, seed=3)
    full = SyntheticErrorForecaster(d, **kw).predict(20.0, 20, 0.1)
    same = SyntheticErrorForecaster(d, coords=(True, True, True), **kw).predict(20.0, 20, 0.1)
    only_heave = SyntheticErrorForecaster(d, coords=(True, False, False), **kw).predict(20.0, 20, 0.1)
    truth = d.deck_forecast(20.0, 20, 0.1)
    assert np.array_equal(full, same)
    assert np.allclose(only_heave[:, 3:5], truth[:, 3:5]) and np.allclose(only_heave[:, 9:11], truth[:, 9:11])
    assert np.allclose(only_heave[:, 2], full[:, 2]) and np.allclose(only_heave[:, 8], full[:, 8])
    spec = dict(kind="synthetic", rho=0.7, coords=(False, True, False))
    f = make_forecaster(spec, d, 3, dict(hs=2.0, tp=7.0, vessel="catamaran"))
    out = f.predict(20.0, 20, 0.1)
    assert np.allclose(out[:, 2], truth[:, 2]) and not np.allclose(out[:, 3], truth[:, 3])


def test_observer_start_time_moves_the_watch_and_defaults_to_the_old_behaviour():
    d = _deck()
    a = ArForecaster(d, seed=2)
    b = ArForecaster(d, seed=2, t_start=0.0)
    assert np.array_equal(a.obs.series(), b.obs.series())
    c = ArForecaster(d, seed=2, t_start=-30.0, sigma_heave=0.0, sigma_att=0.0)
    s = c.obs.series()
    ref = d.deck_state(np.array([-30.1]))[0][list(POSE)]
    assert np.allclose(s[-1], ref)
