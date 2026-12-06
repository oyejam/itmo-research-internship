"""Checks of the sea model: spectrum, spreading, statistics of one realisation."""
import os
import sys

import numpy as np

from landing.sea import SeaState, jonswap, spreading, G


def test_jonswap_area_is_hs_squared_over_16():
    w = np.linspace(0.05, 20.0, 40000)
    for hs, tp in [(0.5, 4.0), (1.0, 6.0), (3.0, 9.0)]:
        m0 = np.trapezoid(jonswap(w, hs, tp), w)
        assert abs(4.0 * np.sqrt(m0) - hs) < 0.01 * hs


def test_jonswap_peak_is_at_the_peak_frequency():
    w = np.linspace(0.2, 6.0, 20000)
    for tp in (4.0, 7.0, 10.0):
        s = jonswap(w, 1.0, tp)
        assert abs(w[np.argmax(s)] - 2.0 * np.pi / tp) < 0.01


def test_spreading_integrates_to_one():
    th = np.linspace(-np.pi, np.pi, 20001)
    for s in (2.0, 15.0, 50.0):
        assert abs(np.trapezoid(spreading(th, 0.7, s), th) - 1.0) < 1e-3


def test_realisation_has_target_hs_exactly():
    sea = SeaState(hs=1.5, tp=7.0, seed=3)
    assert abs(sea.hs_realised - 1.5) < 1e-9


def test_dispersion_relation():
    sea = SeaState(hs=1.0, tp=6.0, seed=1)
    assert np.allclose(sea.w ** 2, G * sea.k)


def test_time_series_variance_and_rayleigh_crests():
    # long record at one point: variance = m0, crest-to-trough heights are Rayleigh
    sea = SeaState(hs=2.0, tp=7.0, seed=5, n_comp=150)
    t = np.arange(0.0, 3600.0, 0.25)
    eta = sea.elevation(t)
    assert abs(4.0 * np.std(eta) - 2.0) < 0.15
    assert abs(np.mean(eta)) < 0.1
    # zero-crossing period of the record against the spectral value
    up = np.where((eta[:-1] < 0) & (eta[1:] >= 0))[0]
    tz_meas = (t[up[-1]] - t[up[0]]) / (len(up) - 1)
    assert abs(tz_meas - sea.tz) < 0.1 * sea.tz
    # largest wave in an hour is of the order of 1.9 Hs (Rayleigh)
    h_max = eta.max() - eta.min()
    assert 1.2 * 2.0 < h_max < 2.6 * 2.0


def test_slope_matches_finite_difference():
    sea = SeaState(hs=1.0, tp=6.0, seed=2)
    t, x, y, h = 12.3, 4.0, -2.0, 1e-5
    sx, sy = sea.slope(t, x, y)
    nx = (sea.elevation(t, x + h, y) - sea.elevation(t, x - h, y)) / (2 * h)
    ny = (sea.elevation(t, x, y + h) - sea.elevation(t, x, y - h)) / (2 * h)
    assert abs(sx - nx) < 1e-6 and abs(sy - ny) < 1e-6


def test_same_seed_same_sea_and_different_seed_differs():
    a = SeaState(hs=1.0, tp=6.0, seed=7).elevation(np.arange(10.0))
    b = SeaState(hs=1.0, tp=6.0, seed=7).elevation(np.arange(10.0))
    c = SeaState(hs=1.0, tp=6.0, seed=8).elevation(np.arange(10.0))
    assert np.array_equal(a, b) and not np.allclose(a, c)


def test_mean_direction_of_the_energy():
    sea = SeaState(hs=1.0, tp=6.0, mean_dir=np.deg2rad(40.0), spread=15.0, n_comp=400, seed=4)
    ex = np.sum(sea.amp ** 2 * np.cos(sea.theta))
    ey = np.sum(sea.amp ** 2 * np.sin(sea.theta))
    assert abs(np.degrees(np.arctan2(ey, ex)) - 40.0) < 4.0
