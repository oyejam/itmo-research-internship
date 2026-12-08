"""Tests of the code that Phase 4 adds (PHASE4_PROTOCOL.md, section 9): the margin gain lam, the share of steps at the floor,
the constant limit C03, the forecaster with an exact horizontal part, and the replay of stored Phase 3 landings."""
import json
import os

import numpy as np
import pytest

from landing.closed_loop import _set_margin
from landing.forecast import ArForecaster, ArHorizontalOracle, POSE, RATE, make_forecaster
from landing.montecarlo import one
from landing.sea import SeaState
from landing.vessel import Vessel, catamaran

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
N = 20


class _Fc:
    def __init__(self, rad):
        self.radius = rad

    def record_phase(self, a):
        pass


class _Mpc:
    def __init__(self):
        self.args = None

    def set_relative(self, *a):
        self.args = None if (len(a) == 1 and a[0] is None) else a


def _margin(unc, radius_vz, mode="FLARE", height=0.5):
    rad = np.zeros((N, 4))
    rad[:, 1] = radius_vz
    m, f = _Mpc(), _Fc(rad)
    _set_margin(m, f, unc, mode, height, np.zeros((N, 12)))
    return m.args[1], f


# --- the margin gain ------------------------------------------------------------------------------------------------

def test_lam_one_is_the_phase3_margin_exactly():
    r = np.linspace(0.05, 0.9, N)
    base = dict(v_lim=0.5, v_floor=0.3, H_on=2.0)
    half1, _ = _margin(dict(base, lam=1.0), r)
    half0, _ = _margin(base, r)
    assert np.array_equal(half1, half0)
    assert np.array_equal(half0, np.maximum(0.3, 0.5 - r))


def test_lam_scales_the_radius_before_the_floor():
    r = np.linspace(0.05, 0.9, N)
    half, _ = _margin(dict(v_lim=0.5, v_floor=0.3, H_on=2.0, lam=0.3), r)
    assert np.allclose(half, np.maximum(0.3, 0.5 - 0.3 * r))


def test_lam_zero_gives_the_limit_itself():
    half, _ = _margin(dict(v_lim=0.5, v_floor=0.3, H_on=2.0, lam=0.0), np.linspace(0.1, 0.9, N))
    assert np.allclose(half, 0.5)


def test_constant_limit_c03_is_the_same_at_every_lead():
    unc = dict(method="zero", v_lim=0.3, v_floor=0.3, H_on=2.0)
    half, _ = _margin(unc, np.zeros(N))
    assert np.allclose(half, 0.3)


def test_margin_is_off_outside_the_landing_modes_and_above_h_on():
    unc = dict(v_lim=0.5, v_floor=0.3, H_on=2.0, lam=0.3)
    for mode, height in (("TRACKING", 1.0), ("DESCENT", 2.5), ("APPROACH", 1.0)):
        m, f = _Mpc(), _Fc(np.zeros((N, 4)))
        _set_margin(m, f, unc, mode, height, np.zeros((N, 12)))
        assert m.args is None


# --- the share of steps at the floor --------------------------------------------------------------------------------

def test_floor_share_is_one_for_a_very_large_radius_and_zero_for_none():
    unc = dict(v_lim=0.5, v_floor=0.3, H_on=2.0)
    _, f = _margin(unc, np.full(N, 5.0))
    assert np.all(f.floor_sum / f.floor_n == 1.0)
    _, f = _margin(unc, np.zeros(N))
    assert np.all(f.floor_sum / f.floor_n == 0.0)


def test_floor_share_counts_steps_and_follows_lam():
    unc = dict(v_lim=0.5, v_floor=0.3, H_on=2.0, lam=0.3)
    r = np.full(N, 0.6)                                          # 0.3 * 0.6 = 0.18, above the floor distance of 0.2: not at floor
    _, f = _margin(unc, r)
    assert np.all(f.floor_sum == 0)
    f.radius = np.full((N, 4), 0.7)                              # 0.3 * 0.7 = 0.21, at the floor
    _set_margin(_Mpc(), f, unc, "FLARE", 0.5, np.zeros((N, 12)))
    assert f.floor_n == 2 and np.all(f.floor_sum == 1)


# --- the forecaster with an exact horizontal part -------------------------------------------------------------------

def _deck(seed=4, hs=3.0, tp=8.7):
    return Vessel(SeaState(hs, tp, mean_dir=0.4, seed=seed), catamaran(), seed=seed)


def _run(f, d, t0=0.0, steps=25, dt=0.1):
    for k in range(steps):
        f.observe(t0 + k * dt, d.deck_state(t0 + k * dt)[0])
    return t0 + steps * dt


def test_oracle_has_the_vertical_channels_of_ar_and_the_true_horizontal_ones():
    d = _deck()
    a = make_forecaster(dict(kind="ar"), d, 11)
    o = make_forecaster(dict(kind="ar_xy"), d, 11)
    assert isinstance(o, ArHorizontalOracle) and isinstance(o, ArForecaster)
    _run(a, d)
    t = _run(o, d)
    pa, po = a.predict(t, N, 0.1), o.predict(t, N, 0.1)
    truth = np.asarray(d.deck_forecast(t, N, 0.1), float)
    vertical = list(POSE) + list(RATE)
    assert np.array_equal(pa[:, vertical], po[:, vertical])
    for j in (0, 1, 5, 6, 7, 11):
        assert np.array_equal(po[:, j], truth[:, j])
    assert not np.allclose(pa[:, [0, 1, 5]], po[:, [0, 1, 5]])     # the plain forecaster is not exact there


class _OnlyPastObserved:
    """The vertical channels may use only observed (past) deck states; the oracle reads deck_forecast for x, y, yaw."""

    def __init__(self, d):
        self.d = d

    def deck_state(self, t):
        assert np.all(np.atleast_1d(t) < 0.0), "the oracle read the deck state after t = 0"
        return self.d.deck_state(t)

    def deck_forecast(self, t, n, dt):
        return self.d.deck_forecast(t, n, dt)


def test_oracle_reads_no_deck_state_after_take_off():
    d = _deck()
    o = make_forecaster(dict(kind="ar_xy"), _OnlyPastObserved(d), 5)
    t = _run(o, d, steps=15)
    out = o.predict(t, N, 0.1)
    assert out.shape == (N, 12) and np.all(np.isfinite(out))


def test_existing_forecasters_are_unchanged_by_the_new_kind():
    d = _deck()
    f = make_forecaster(dict(kind="ar"), d, 3)
    assert type(f) is ArForecaster


# --- replay of stored Phase 3 landings (B1 and the margin arms must not change) -------------------------------------

@pytest.mark.slow
@pytest.mark.parametrize("label", ["P_Hs2.0", "C0_Hs3.0", "B2_Hs3.0", "B4_Hs2.0"])
def test_phase3_landings_replay_identically(label):
    path = os.path.join(ROOT, "results", "phase3", "confirm", label + ".json")
    if not os.path.exists(path):
        pytest.skip("Phase 3 results are not in this checkout")
    d = json.load(open(path))
    for stored in d["landings"][:3]:
        new = one((d["cell"], stored["seed"]))
        assert new["outcome"] == stored["outcome"] and new["steps"] == stored["steps"]
        for k, v in stored["metrics"].items():
            assert new["metrics"][k] == v
        assert "floor_share" in new["cal"]
        assert new["cal"]["coverage"] == stored["cal"]["coverage"]


# --- the arm with a fixed level (Pf) --------------------------------------------------------------------------------

def test_fixed_level_estimator_never_moves_alpha_and_returns_the_window_quantile():
    from landing.calibration import IntervalEstimator
    est = IntervalEstimator(1, "aci", alpha=0.10, gamma=0.0, W=400)
    rng = np.random.default_rng(3)
    reg = np.zeros((1, 4), int)
    errs = np.abs(rng.standard_normal((900, 4)))
    for e in errs:
        r = est.radius(reg)[0]
        for c in range(4):
            est.update(0, c, 0, float(e[c]), float(e[c] > r[c]))
    assert np.all(est.alpha == 0.10)
    last = errs[-400:]
    expected = np.quantile(last, 0.90, axis=0)
    assert np.allclose(est.radius(reg)[0], expected, rtol=0.02)


def test_gamma_zero_reaches_the_estimator_through_the_calibrator_spec():
    from landing.calibration import Calibrator
    d = Vessel(SeaState(2.0, 7.0, mean_dir=0.4, seed=4), catamaran(), seed=4)
    base = ArForecaster(d, 4)
    cal = Calibrator(base, d, 4, dict(method="aci", alpha=0.10, gamma=0.0), n=N)
    assert cal.est.gamma == 0.0


def test_the_nine_arms_of_the_confirmation_are_built_as_the_protocol_says():
    import sys
    sys.path.insert(0, os.path.join(ROOT, "experiments"))
    import e17_confirm4 as e17
    T = dict(v_lim=0.5, v_floor=0.3, H_on=2.0, gamma=0.02, b4_tables={"2.0": [[0.0] * 4] * N, "3.0": [[0.0] * 4] * N})
    cells = {a: e17.cell4(a, 3.0, T, 0.2) for a in e17.ARMS}
    assert len(e17.ARMS) == 9 and cells["F0"]["forecaster"] == "perfect"
    assert cells["B1"].get("uncertainty") is None and cells["B1xy"]["forecaster"]["kind"] == "ar_xy"
    assert "lam" not in cells["P"]["uncertainty"] and cells["P"]["uncertainty"]["gamma"] == 0.02
    assert cells["Ps"]["uncertainty"]["lam"] == 0.2 and cells["Ps"]["uncertainty"]["gamma"] == 0.02
    assert cells["Pf"]["uncertainty"]["gamma"] == 0.0 and cells["Pf"]["uncertainty"]["lam"] == 0.2
    assert cells["Pf"]["uncertainty"]["method"] == "aci"
    assert cells["C03"]["uncertainty"]["method"] == "zero" and cells["C03"]["uncertainty"]["v_lim"] == 0.3
    assert cells["B2s"]["uncertainty"]["method"] == "gauss" and cells["B4s"]["uncertainty"]["method"] == "const"
    assert cells["P"]["hs"] == 3.0 and cells["P"]["tp"] == 8.7
    assert e17.cell4("B1", 4.0, T, 0.2)["tp"] == 10.0


# --- the sea at Hs 4.0 m --------------------------------------------------------------------------------------------

def test_the_sea_at_hs_4_has_the_target_height_and_its_band_holds_the_energy():
    from landing.sea import jonswap
    sea = SeaState(4.0, 10.0, mean_dir=0.5, seed=7)
    t = np.arange(0.0, 3 * 3600.0, 0.25)
    assert abs(4.0 * np.std(sea.elevation(t)) - 4.0) < 0.05
    wp = 2 * np.pi / 10.0
    w = np.linspace(0.05, 12.0, 20000)
    s = jonswap(w, 4.0, 10.0)
    band = (w >= 0.5 * wp) & (w <= 4.0 * wp)
    assert np.trapezoid(s[band], w[band]) / np.trapezoid(s, w) > 0.99


def test_the_deck_at_hs_4_heaves_by_about_a_quarter_of_the_wave_height():
    d = Vessel(SeaState(4.0, 10.0, mean_dir=1.2, seed=9), catamaran(), seed=9)
    z = np.asarray(d.deck_state(np.arange(0.0, 900.0, 0.1)), float)[:, 2]
    assert 0.8 < z.std() < 1.2
