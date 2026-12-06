import numpy as np
import pytest

from landing import controller as C
from landing.closed_loop import _set_margin
from landing.uncertainty_mpc import UncertaintyMpc


def problem(vz0=-0.2):
    """A descent problem: the UAV 2 m above a deck that does not move, reference descending at 1 m/s relative."""
    p = C.default_params()
    x = np.zeros(12)
    x[2], x[8] = 2.0, vz0
    deck = np.zeros((p["mpc"]["N"], 12))
    ref = C.reference_trajectory(x, deck, "DESCENT", p)
    return p, x, deck, ref


def solve(mpc, x, ref, dist=2.0):
    dU = mpc.solve(x, np.zeros(4), ref, "DESCENT", dist)
    traj, _ = mpc.trajectory(x, np.zeros(4), dU)
    return dU, traj


def test_without_limits_the_subclass_solves_the_same_problem():
    p, x, deck, ref = problem()
    base = C.Mpc(p)
    sub = UncertaintyMpc(p)
    assert np.array_equal(solve(base, x, ref)[0], solve(sub, x, ref)[0])
    sub.set_relative(None)
    assert np.array_equal(solve(base, x, ref)[0], solve(sub, x, ref)[0])


def test_wide_limits_do_not_change_the_solution():
    p, x, deck, ref = problem()
    sub = UncertaintyMpc(p)
    base_dU = solve(C.Mpc(p), x, ref)[0]
    N = p["mpc"]["N"]
    sub.set_relative(np.zeros(N), np.full(N, 50.0))
    assert np.allclose(solve(sub, x, ref)[0], base_dU, atol=1e-9)


def test_relative_speed_limit_slows_the_descent():
    p, x, deck, ref = problem(vz0=-0.9)
    N = p["mpc"]["N"]
    free = solve(C.Mpc(p), x, ref)[1]
    assert free[:, 8].min() < -0.9                      # the reference asks for a descent of about 1 m/s
    sub = UncertaintyMpc(p)
    sub.set_relative(np.zeros(N), np.full(N, 0.5))
    lim = solve(sub, x, ref)[1]
    # the start state (-0.9) is outside the limit and the inputs change at a bounded rate, so the first step cannot reach it
    assert lim[0, 8] > free[0, 8] and lim[0, 8] < -0.5
    assert lim[1:, 8].min() > -0.5 - 1e-3


def test_limits_follow_the_deck_velocity():
    p, x, deck, ref = problem(vz0=0.0)
    N = p["mpc"]["N"]
    sub = UncertaintyMpc(p)
    c = np.linspace(0.0, 0.6, N)                        # the deck is going up
    sub.set_relative(c, np.full(N, 0.3))
    traj = solve(sub, x, ref)[1]
    assert np.all(traj[3:, 8] >= c[3:] - 0.3 - 1e-3) and np.all(traj[3:, 8] <= c[3:] + 0.3 + 1e-3)


def test_tilt_limits_apply_around_the_deck_attitude():
    p, x, deck, ref = problem(vz0=0.0)
    N = p["mpc"]["N"]
    ref[:, 3] = 0.3                                     # ask for a roll of 17 degrees
    sub = UncertaintyMpc(p)
    sub.set_relative(None)
    free = solve(sub, x, ref, dist=0.1)[1]                # close to the deck the alignment weight on the attitude is large
    assert free[:, 3].max() > 0.15
    sub.set_relative(np.zeros(N), np.full(N, 4.0), np.zeros((N, 2)), np.full((N, 2), 0.05))
    lim = solve(sub, x, ref, dist=0.1)[1]
    assert np.all(np.abs(lim[2:, 3]) < 0.05 + 2e-3) and np.all(np.abs(lim[2:, 4]) < 0.05 + 2e-3)


class _Fc:
    def __init__(self, rad):
        self.radius = rad
        self.active = None

    def record_phase(self, a):
        self.active = a


class _Mpc:
    def __init__(self):
        self.args = "unset"

    def set_relative(self, *a):
        self.args = None if (len(a) == 1 and a[0] is None) else a


def test_margin_is_limit_minus_radius_with_a_floor_and_only_in_the_landing_modes():
    N = 20
    rad = np.zeros((N, 4))
    rad[:, 1] = np.linspace(0.05, 0.9, N)
    dm = np.zeros((N, 12))
    dm[:, 8] = 0.3
    unc = dict(method="aci", v_lim=0.5, v_floor=0.2, H_on=3.0)
    m, f = _Mpc(), _Fc(rad)
    _set_margin(m, f, unc, "FLARE", 1.5, dm)
    c, half = m.args[0], m.args[1]
    assert f.active and np.allclose(c, 0.3) and half[0] == pytest.approx(0.45) and half[-1] == pytest.approx(0.2)
    assert np.all(half >= 0.2 - 1e-12) and np.all(np.diff(half) <= 1e-12)
    for mode, height in (("TRACKING", 1.0), ("DESCENT", 3.5), ("APPROACH", 1.0)):
        m = _Mpc()
        _set_margin(m, f, unc, mode, height, dm)
        assert m.args is None and f.active is False


def test_margin_with_zero_radius_is_the_limit_itself():
    N = 20
    m, f = _Mpc(), _Fc(np.zeros((N, 4)))
    _set_margin(m, f, dict(v_lim=0.5, v_floor=0.2, H_on=3.0), "FLARE", 0.5, np.zeros((N, 12)))
    assert np.allclose(m.args[1], 0.5)


def test_tilt_option_uses_the_larger_of_the_two_radii():
    N = 20
    rad = np.zeros((N, 4))
    rad[:, 2], rad[:, 3] = 0.01, 0.03
    m, f = _Mpc(), _Fc(rad)
    unc = dict(v_lim=0.5, v_floor=0.2, H_on=3.0, tilt=True, a_lim=np.deg2rad(4.0), a_floor=np.deg2rad(1.0))
    _set_margin(m, f, unc, "FLARE", 0.5, np.zeros((N, 12)))
    assert np.allclose(m.args[3], np.deg2rad(4.0) - 0.03)
