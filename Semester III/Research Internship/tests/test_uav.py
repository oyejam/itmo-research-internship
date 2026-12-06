"""Checks of the UAV models: the nonlinear vehicle linearises to the paper's model."""
import os
import sys

import numpy as np

from landing.uav import (NonlinearUav, UavParams, Wind, linear_model, euler_to_quat,
                         quat_to_rot, rot_to_euler, body_rate_to_euler_rate,
                         euler_rate_to_body_rate)


def _flow(x, u, dt=1e-6):
    """Time derivative of the 12-state under input u, rotor lag and drag off."""
    uav = NonlinearUav(rotor_lag=False, drag=False)
    uav.reset(x)
    uav.step(u, dt)
    return (uav.state12() - x) / dt


def test_hover_jacobian_equals_the_paper_model():
    Ac, Bc, _, _ = linear_model(UavParams(), 0.1)
    x0 = np.zeros(12)
    u0 = np.ones(4)
    h = 1e-5
    J = np.zeros((12, 12))
    for i in range(12):
        e = np.zeros(12)
        e[i] = h
        J[:, i] = (_flow(x0 + e, u0) - _flow(x0 - e, u0)) / (2 * h)
    K = np.zeros((12, 4))
    for i in range(4):
        e = np.zeros(4)
        e[i] = 1e-4
        K[:, i] = (_flow(x0, u0 + e) - _flow(x0, u0 - e)) / 2e-4
    scale = max(np.abs(Ac).max(), np.abs(Bc).max())
    assert np.abs(J - Ac).max() < 2e-3 * scale
    assert np.abs(K - Bc).max() < 2e-3 * scale


def test_hover_is_an_equilibrium():
    uav = NonlinearUav()
    x0 = np.array([1.0, 2.0, 5.0] + [0.0] * 9)
    uav.reset(x0)
    for _ in range(500):
        uav.step(np.ones(4), 0.01)
    assert np.allclose(uav.state12(), x0, atol=1e-9)


def _response_error(amp):
    """Largest difference between the nonlinear vehicle and the discrete linear
    model after 1 s of random rotor commands of size amp (rotor lag, drag off)."""
    _, _, A, B = linear_model(UavParams(), 0.1)
    rng = np.random.default_rng(0)
    uav = NonlinearUav(rotor_lag=False, drag=False)
    x = np.zeros(12)
    uav.reset(x)
    for _ in range(10):
        u = 1.0 + amp * rng.standard_normal(4)
        for _ in range(10):
            uav.step(u, 0.01)
        x = A @ x + B @ (u - 1.0)
    return np.abs(uav.state12() - x).max(), np.abs(x).max()


def test_response_converges_to_the_linear_model_at_second_order():
    e1, r1 = _response_error(0.004)
    e2, r2 = _response_error(0.0004)
    assert e2 / r2 < 3e-3                       # relative error of the small response
    assert 80.0 < e1 / e2 < 120.0               # quadratic in the amplitude: the difference is nonlinearity


def test_rotor_lag_has_the_given_time_constant():
    P = UavParams()
    uav = NonlinearUav(P)
    uav.reset(np.array([0.0, 0.0, 10.0] + [0.0] * 9))
    u = np.full(4, 1.2)
    n = int(round(P.tau_rotor / 0.001))
    for _ in range(n):
        uav.step(u, 0.001)
    frac = (uav.y[13] - 1.0) / 0.2
    assert abs(frac - (1.0 - np.exp(-1.0))) < 0.02


def test_thrust_changes_vertical_acceleration_as_g_times_relative_change():
    uav = NonlinearUav(rotor_lag=False, drag=False)
    uav.reset(np.array([0.0, 0.0, 10.0] + [0.0] * 9))
    d = _flow(uav.state12(), np.full(4, 1.1))
    assert abs(d[8] - 0.1 * UavParams().g) < 1e-4


def test_saturation_limits_the_rotors():
    P = UavParams()
    uav = NonlinearUav(P, rotor_lag=False)
    uav.reset(np.array([0.0, 0.0, 10.0] + [0.0] * 9))
    uav.step(np.array([5.0, -3.0, 1.0, 1.0]), 0.01)
    assert uav.y[13] == P.s_max and uav.y[14] == P.s_min


def test_euler_conversions_are_inverse_and_quaternion_matches_zyx():
    e = np.array([0.3, -0.5, 1.2])
    R = quat_to_rot(euler_to_quat(*e))
    assert np.allclose(rot_to_euler(R), e, atol=1e-12)
    ed = np.array([0.4, -0.2, 0.7])
    w = euler_rate_to_body_rate(e, ed)
    assert np.allclose(body_rate_to_euler_rate(e, w), ed, atol=1e-12)


def test_euler_rate_matches_a_finite_difference_of_the_simulated_angles():
    uav = NonlinearUav(rotor_lag=False, drag=False)
    x = np.array([0.0, 0.0, 10.0, 0.3, -0.4, 0.8, 0, 0, 0, 0.5, -0.3, 0.2])
    uav.reset(x)
    a = uav.state12()
    uav.step(np.ones(4), 1e-6)
    b = uav.state12()
    # angles advance with the Euler rates (the torque is zero at u = 1 up to the gyro term)
    assert np.allclose((b[3:6] - a[3:6]) / 1e-6, x[9:12], atol=1e-3)


def test_wind_statistics():
    w = Wind(mean=(2.0, 0.0, 0.0), sigma=1.0, tau=2.0, dt=0.01, duration=2000.0, seed=3)
    assert abs(w.v[:, 0].mean() - 2.0) < 0.15
    assert abs(w.v[:, 0].std() - 1.0) < 0.1
    assert abs(w.v[:, 2].std() - 0.5) < 0.1
    a, b, c = w.triple(10)
    assert np.array_equal(c, w.triple(11)[0])
