"""
changing.py - a deck whose sea changes during the flight (PHASE6_PROTOCOL.md, section 5).

Sea A is the stationary sea of the same seed, built exactly as montecarlo.build_scenario builds it. Sea B is an independent
realisation (phase seed offset 700000, mean direction drawn independently) on the same vessel with the same slow heading change.
The wave-induced motion is cross-faded: position, roll and pitch are

    mean + a(t) * motion_A + b(t) * motion_B,      a = cos(pi s / 2),  b = sin(pi s / 2),

where s is a smoothstep from 0 to 1 over `ramp` seconds from `t_c`. Since a^2 + b^2 = 1, the variance moves from that of A to that of B
without a dip. Velocities and angular rates contain the derivative of the weights, so they stay the time derivatives of positions and
angles. Yaw is the same in both seas. Heave has no mean, and the horizontal mean is the start position plus the current.
"""

from __future__ import annotations

import numpy as np

from .sea import SeaState
from .vessel import Vessel, catamaran, monohull

HULLS = {"catamaran": catamaran, "monohull": monohull}
SEED_OFFSET_B = 700000
DIR_STREAM_A, DIR_STREAM_B = 910000, 920000          # A: the stream of montecarlo.build_scenario


def _sea(hs, tp, seed, stream, sea_seed, gamma=3.3, spread=15.0):
    rng = np.random.default_rng(stream + int(seed))
    return SeaState(hs, tp, gamma=gamma, spread=spread, mean_dir=rng.uniform(-np.pi, np.pi), seed=int(sea_seed))


def stationary_deck(seed, hs, tp, vessel="catamaran", gamma=3.3, spread=15.0):
    """The deck of a stationary cell with this seed (the same draws as montecarlo.build_scenario)."""
    sea = _sea(hs, tp, seed, DIR_STREAM_A, seed, gamma, spread)
    return Vessel(sea, HULLS[vessel](), seed=int(seed))


class ChangingVessel(Vessel):
    """Cross-fade of the wave-induced motion of two vessels (same hull, same seed) in two seas."""

    def __init__(self, va: Vessel, vb: Vessel, t_c: float, ramp: float):
        if ramp <= 0.0:
            raise ValueError("the ramp must be positive")
        self.va, self.vb, self.t_c, self.ramp = va, vb, float(t_c), float(ramp)
        self.sea = va.sea
        self.vp = va.vp
        self._start, self._cur = va._start, va._cur

    @property
    def t_end(self):
        """Time at which the change is complete."""
        return self.t_c + self.ramp

    def weights(self, t):
        """(a, b, da/dt, db/dt), each of shape (T, 1)."""
        u = np.clip((np.atleast_1d(np.asarray(t, float)) - self.t_c) / self.ramp, 0.0, 1.0)
        s = 3.0 * u ** 2 - 2.0 * u ** 3
        ds = np.where((u > 0.0) & (u < 1.0), (6.0 * u - 6.0 * u ** 2) / self.ramp, 0.0)
        a, b = np.cos(0.5 * np.pi * s), np.sin(0.5 * np.pi * s)
        da, db = -0.5 * np.pi * np.sin(0.5 * np.pi * s) * ds, 0.5 * np.pi * np.cos(0.5 * np.pi * s) * ds
        return a[:, None], b[:, None], da[:, None], db[:, None]

    def motion(self, t):
        t = np.atleast_1d(np.asarray(t, float))
        ma, mb = self.va.motion(t), self.vb.motion(t)
        a, b, da, db = self.weights(t)
        cur3 = np.array([self._cur[0], self._cur[1], 0.0])
        mean = np.stack([self._start[0] + self._cur[0] * t, self._start[1] + self._cur[1] * t, np.zeros_like(t)], axis=1)
        wa, wb = ma["pos"] - mean, mb["pos"] - mean
        pos = mean + a * wa + b * wb
        vel = cur3[None, :] + a * (ma["vel"] - cur3[None, :]) + b * (mb["vel"] - cur3[None, :]) + da * wa + db * wb
        euler, rate = ma["euler"].copy(), ma["euler_rate"].copy()            # yaw and its rate are those of A (equal in B)
        for c in (0, 1):                                                       # roll and pitch
            euler[:, c] = a[:, 0] * ma["euler"][:, c] + b[:, 0] * mb["euler"][:, c]
            rate[:, c] = (a[:, 0] * ma["euler_rate"][:, c] + b[:, 0] * mb["euler_rate"][:, c]
                          + da[:, 0] * ma["euler"][:, c] + db[:, 0] * mb["euler"][:, c])
        return dict(t=t, pos=pos, vel=vel, euler=euler, euler_rate=rate)


def changing_deck(seed, sea_a, sea_b, t_c, ramp, vessel="catamaran", gamma=3.3, spread=15.0):
    """sea_a, sea_b: (hs, tp). The deck of a flight in which sea A changes into sea B."""
    va = stationary_deck(seed, sea_a[0], sea_a[1], vessel, gamma, spread)
    sb = _sea(sea_b[0], sea_b[1], seed, DIR_STREAM_B, int(seed) + SEED_OFFSET_B, gamma, spread)
    vb = Vessel(sb, HULLS[vessel](), seed=int(seed))             # the same seed gives the same slow heading change
    return ChangingVessel(va, vb, t_c, ramp)
