"""Tracker and mixer."""
import os
import sys

import numpy as np

from landing.tracker import Tracker, TrackerParams, mixer
from landing.uav import NonlinearUav, UavParams, Wind


def _forces(s, P):
    c1 = P.mass * P.g / 4.0
    cz = c1 * P.b / P.kT
    return (c1 * s.sum(),
            np.array([c1 * P.arm * (-s[0] - s[1] + s[2] + s[3]),
                      c1 * P.arm * (-s[0] + s[1] + s[2] - s[3]),
                      cz * (-s[0] + s[1] - s[2] + s[3])]))


def test_mixer_is_the_inverse_of_the_force_model():
    P = UavParams()
    rng = np.random.default_rng(1)
    for _ in range(20):
        T = P.mass * P.g * (0.8 + 0.4 * rng.random())
        tau = np.array([0.4, 0.4, 0.05]) * rng.uniform(-1, 1, 3)
        s = mixer(T, tau, P)
        T2, tau2 = _forces(s, P)
        assert abs(T2 - T) < 1e-9 and np.allclose(tau2, tau, atol=1e-9)


def test_mixer_keeps_thrust_and_cuts_yaw_first():
    P = UavParams()
    T = P.mass * P.g
    s = mixer(T, np.array([0.3, 0.0, 5.0]), P)           # impossible yaw torque
    assert s.min() >= P.s_min - 1e-9 and s.max() <= P.s_max + 1e-9
    T2, tau2 = _forces(s, P)
    assert abs(T2 - T) < 1e-6 and abs(tau2[0] - 0.3) < 1e-6      # thrust and roll kept
    assert abs(tau2[2]) < 5.0


def _hold(wind=None, T=20.0, ref_p=(0.0, 0.0, 10.0)):
    P = UavParams()
    uav = NonlinearUav(P)
    uav.reset(np.array([0.0, 0.0, 10.0] + [0.0] * 9))
    trk = Tracker(P, TrackerParams())
    dt = 0.01
    ref = dict(p=np.array(ref_p, float), v=np.zeros(3), euler=np.zeros(3),
               euler_rate=np.zeros(3), az_ff=0.0)
    for i in range(int(T / dt)):
        u = trk.command(uav.y, ref, dt)
        if wind is None:
            uav.step(u, dt)
        else:
            a, b, c = wind.triple(i)
            uav.step(u, dt, a, b, c)
    return uav.state12()


def test_hover_hold_with_a_steady_wind():
    w = Wind(mean=(4.0, -2.0, 0.0), sigma=0.0, dt=0.01, duration=25.0)
    s = _hold(w, T=25.0)
    assert np.abs(s[0:3] - np.array([0.0, 0.0, 10.0])).max() < 0.02     # integral action removes the offset
    assert np.abs(s[3:5]).max() < np.deg2rad(15.0)


def test_hover_hold_in_turbulence():
    w = Wind(mean=(2.0, 0.0, 0.0), sigma=1.0, tau=2.0, dt=0.01, duration=40.0, seed=2)
    s = _hold(w, T=40.0)
    assert np.abs(s[0:3] - np.array([0.0, 0.0, 10.0])).max() < 0.8


def test_small_position_step_is_tracked_without_large_overshoot():
    P = UavParams()
    uav = NonlinearUav(P)
    uav.reset(np.array([0.0, 0.0, 10.0] + [0.0] * 9))
    trk = Tracker(P, TrackerParams())
    ref = dict(p=np.array([0.5, 0.0, 10.0]), v=np.zeros(3), euler=np.zeros(3),
               euler_rate=np.zeros(3), az_ff=0.0)
    xs = []
    for _ in range(1500):
        uav.step(trk.command(uav.y, ref, 0.01), 0.01)
        xs.append(uav.y[0])
    xs = np.array(xs)
    assert xs.max() < 0.5 * 1.15 and abs(xs[-1] - 0.5) < 0.01
