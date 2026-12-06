"""
paper_deck.py - the deck motion of the reproduced paper (Prochazka et al. 2024):
three Gerstner waves with known parameters acting on a point-like vessel.

This is a port of gerstner_usv_motion.m (Semester II) and of the parameters in
initialize_paper_parameters.m. It is kept only as the reference sea, so that
the new simulator can be checked against the earlier reproduction.
"""

from __future__ import annotations

import numpy as np

PAPER_USV = dict(
    deck_height=1.3,
    current=np.array([0.15, -0.06, 0.0]),
    initial_position=np.array([0.0, 0.0, 0.0]),
    initial_yaw=np.deg2rad(20.0),
    amplitude=np.array([0.50, 0.18, 0.12]),
    period=np.array([5.0, 7.0, 3.6]),
    direction=np.deg2rad([0.0, 55.0, 115.0]),
    phase=np.array([0.0, 1.7, 4.2]),
    steepness=np.array([0.65, 0.35, 0.25]),
)


class GerstnerDeck:
    """Deck of the paper. `trial` shifts the wave phases by 0.1 trial rad."""

    def __init__(self, trial=1, usv=None):
        self.u = dict(PAPER_USV if usv is None else usv)
        self.trial = trial

    def _one(self, t):
        u = self.u
        A, T = u["amplitude"], u["period"]
        om = 2.0 * np.pi / T
        d, ph, q = u["direction"], u["phase"] + 0.1 * self.trial, u["steepness"]
        base = u["initial_position"] + u["current"] * t

        z = zd = xw = yw = xdw = ydw = 0.0
        roll = pitch = rolld = pitchd = 0.0
        for i in range(len(A)):
            arg = -om[i] * t + ph[i]
            s, c = np.sin(arg), np.cos(arg)
            xw -= q[i] * np.cos(d[i]) * A[i] * s
            yw -= q[i] * np.sin(d[i]) * A[i] * s
            xdw += q[i] * np.cos(d[i]) * A[i] * om[i] * c
            ydw += q[i] * np.sin(d[i]) * A[i] * om[i] * c
            z += A[i] * c
            zd += A[i] * om[i] * s
            roll += 0.18 * A[i] * np.sin(d[i]) * s
            pitch += 0.18 * A[i] * np.cos(d[i]) * s
            rolld -= 0.18 * A[i] * np.sin(d[i]) * om[i] * c
            pitchd -= 0.18 * A[i] * np.cos(d[i]) * om[i] * c
        yaw = u["initial_yaw"] + 0.04 * np.sin(0.22 * t)
        yawd = 0.04 * 0.22 * np.cos(0.22 * t)
        return np.concatenate([
            [base[0] + xw, base[1] + yw, u["deck_height"] + z],
            [roll, pitch, yaw],
            [u["current"][0] + xdw, u["current"][1] + ydw, zd],
            [rolld, pitchd, yawd]])

    def deck_state(self, t):
        t = np.atleast_1d(np.asarray(t, float))
        return np.array([self._one(float(ti)) for ti in t])

    def deck_forecast(self, t, n, dt):
        return self.deck_state(t + dt * np.arange(1, n + 1))
