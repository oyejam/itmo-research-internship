"""Checks of the vessel model: RAO limits, spectral consistency, kinematics."""
import os
import sys

import numpy as np

from landing.sea import SeaState, jonswap, G
from landing.vessel import (Vessel, catamaran, monohull, rao, rot_zyx,
                            natural_frequencies)


def test_long_waves_heave_follows_the_surface_and_tilt_follows_the_slope():
    for make in (catamaran, monohull):
        vp = make()
        vp.draft = 0.0                  # remove the depth attenuation for this limit
        w = np.array([0.15])            # wavelength about 2.7 km, much longer than the vessel
        k = w ** 2 / G
        for mu in (0.0, 0.9, 2.0):
            h, r, p = rao(vp, w, np.array([mu]))
            assert abs(h[0] - 1.0) < 0.02
            assert abs(abs(r[0]) - k[0] * abs(np.sin(mu))) < 0.02 * k[0] + 1e-9
            assert abs(abs(p[0]) - k[0] * abs(np.cos(mu))) < 0.02 * k[0] + 1e-9


def test_tilt_has_the_sign_of_the_slope_in_the_time_domain():
    # narrow band sea: pitch (bow down positive) = - slope along the bow, roll = + slope along the left side
    vp = catamaran()
    vp.draft = 0.0
    sea = SeaState(hs=1.0, tp=2 * np.pi / 0.35, n_comp=30, seed=0, w_lo=0.9, w_hi=1.1)
    ves = Vessel(sea, vp)
    t = np.linspace(0.0, 60.0, 400)
    m = ves.motion(t)
    # evaluate the slope at the vessel position (it drifts and heaves slowly)
    x = m["pos"][:, 0]
    y = m["pos"][:, 1]
    sx, sy = sea.slope(t, x, y)
    yaw = vp.yaw0
    slope_bow = sx * np.cos(yaw) + sy * np.sin(yaw)
    slope_left = -sx * np.sin(yaw) + sy * np.cos(yaw)
    assert np.corrcoef(m["euler"][:, 1], -slope_bow)[0, 1] > 0.97
    assert np.corrcoef(m["euler"][:, 0], slope_left)[0, 1] > 0.97


def test_response_variance_equals_integral_of_rao_squared_times_spectrum():
    vp = catamaran()
    vp.current = (0.0, 0.0)                         # no Doppler shift for this check
    sea = SeaState(hs=2.0, tp=7.0, mean_dir=np.deg2rad(30.0), spread=15.0, n_comp=200, seed=11)
    ves = Vessel(sea, vp)
    t = np.arange(0.0, 7200.0, 0.2)
    m = ves.motion(t)
    var_time = np.var(m["pos"][:, 2])
    h, r, p = rao(vp, sea.w, sea.theta - vp.yaw0, k=sea.k)
    var_spec = np.sum(0.5 * sea.amp ** 2 * np.abs(h) ** 2)
    assert abs(var_time - var_spec) < 0.05 * var_spec
    # against the continuous spectrum with the mean heading (one realisation, loose bound)
    w = np.linspace(0.3, 6.0, 4000)
    hh, _, _ = rao(vp, w, np.full_like(w, np.deg2rad(30.0) - vp.yaw0))
    var_cont = np.trapezoid(np.abs(hh) ** 2 * jonswap(w, 2.0, 7.0), w)
    assert abs(var_spec - var_cont) < 0.2 * var_cont


def test_velocity_is_the_time_derivative_of_position():
    sea = SeaState(hs=1.5, tp=6.0, seed=1)
    ves = Vessel(sea, catamaran())
    t0, h = 20.0, 1e-5
    a = ves.deck_state(np.array([t0 - h]))[0]
    b = ves.deck_state(np.array([t0 + h]))[0]
    mid = ves.deck_state(np.array([t0]))[0]
    d = (b - a) / (2 * h)
    assert np.allclose(d[0:3], mid[6:9], atol=1e-5)          # deck position derivative = deck velocity
    assert np.allclose(d[3:6], mid[9:12], atol=1e-5)         # Euler angle derivatives


def test_stiff_catamaran_follows_the_waves_and_the_monohull_amplifies_roll():
    f_cat = natural_frequencies(catamaran())
    f_mono = natural_frequencies(monohull())
    assert min(f_cat) > 4.0                         # well above wave frequencies (about 1 rad/s)
    assert f_mono[1] < 3.0                          # soft in roll
    w = np.array([2.2]); k = w ** 2 / G
    mu = np.array([np.pi / 2])
    _, rc, _ = rao(catamaran(), w, mu)
    _, rm, _ = rao(monohull(), w, mu)
    quasi_static_m = k[0] * np.exp(-k[0] * monohull().draft)
    assert abs(rm[0]) > 1.3 * quasi_static_m        # dynamic amplification near the roll resonance
    quasi_static_c = k[0] * np.exp(-k[0] * catamaran().draft)
    assert abs(rc[0]) < 1.2 * quasi_static_c


def test_deck_height_above_the_vessel_origin():
    sea = SeaState(hs=2.0, tp=6.0, seed=3)
    ves = Vessel(sea, catamaran())
    t = np.arange(0.0, 300.0, 0.5)
    d = ves.deck_state(t)
    m = ves.motion(t)
    expected = 1.3 * np.cos(m["euler"][:, 0]) * np.cos(m["euler"][:, 1])
    assert np.allclose(d[:, 2] - m["pos"][:, 2], expected, atol=1e-9)


def test_rotation_matrix_is_orthonormal_and_zyx():
    a = np.array([0.2, -0.3, 1.1])
    R = rot_zyx(a[0], a[1], a[2])
    assert np.allclose(R @ R.T, np.eye(3), atol=1e-12) and abs(np.linalg.det(R) - 1) < 1e-12
    assert np.isclose(R[2, 0], -np.sin(a[1]))
    assert np.isclose(np.arctan2(R[1, 0], R[0, 0]), a[2])
    assert np.isclose(np.arctan2(R[2, 1], R[2, 2]), a[0])
