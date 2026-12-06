"""
sea.py - irregular, directional sea from a JONSWAP spectrum.

The sea surface is a sum of linear (Airy) waves in deep water:

    eta(x, y, t) = sum_i a_i cos(k_i (x cos th_i + y sin th_i) - w_i t + eps_i)

with w_i^2 = g k_i. Amplitudes follow the frequency spectrum S(w), the travel
directions follow a cos^(2s) spreading function, the phases are random.

Directions are the directions the waves travel TOWARD, in the world frame
(x east, y north, angle counter-clockwise from x).
"""

from __future__ import annotations

import numpy as np

G = 9.81


def _fine_grid(wp):
    return np.linspace(0.15 * wp, 12.0 * wp, 6000)


def jonswap(w, hs, tp, gamma=3.3):
    """JONSWAP spectral density S(w) in m^2 s/rad, scaled so that the area
    under S is (hs/4)^2. The scale is found numerically, so hs is exact."""
    w = np.asarray(w, float)
    wp = 2.0 * np.pi / tp

    def shape(ww):
        sigma = np.where(ww <= wp, 0.07, 0.09)
        r = np.exp(-((ww - wp) ** 2) / (2.0 * sigma ** 2 * wp ** 2))
        return ww ** -5.0 * np.exp(-1.25 * (wp / ww) ** 4) * gamma ** r

    wf = _fine_grid(wp)
    m0_shape = np.trapezoid(shape(wf), wf)
    return shape(w) * (hs ** 2 / 16.0) / m0_shape


def spreading(theta, mean_dir, s):
    """Directional spreading D(theta), integral over the circle equal to 1.
    D is proportional to cos^(2s)((theta - mean_dir) / 2)."""
    th = np.asarray(theta, float)
    d = np.cos(0.5 * wrap(th - mean_dir)) ** (2.0 * s)
    tf = np.linspace(-np.pi, np.pi, 4001)
    norm = np.trapezoid(np.cos(0.5 * tf) ** (2.0 * s), tf)
    return d / norm


def wrap(a):
    return (np.asarray(a) + np.pi) % (2.0 * np.pi) - np.pi


class SeaState:
    """One random realisation of a directional JONSWAP sea.

    hs        significant wave height in m
    tp        peak period in s
    gamma     peak enhancement factor (3.3 is the standard value)
    mean_dir  mean direction the waves travel toward, rad
    spread    spreading exponent s (larger means a narrower directional spread)
    n_comp    number of wave components
    seed      seed of the random generator (phases, frequency jitter, directions)
    """

    def __init__(self, hs, tp, gamma=3.3, mean_dir=0.0, spread=15.0,
                 n_comp=120, seed=0, w_lo=0.5, w_hi=4.0):
        self.hs, self.tp, self.gamma = float(hs), float(tp), float(gamma)
        self.mean_dir, self.spread = float(mean_dir), float(spread)
        self.seed = seed
        rng = np.random.default_rng(seed)

        wp = 2.0 * np.pi / tp
        edges = np.linspace(w_lo * wp, w_hi * wp, n_comp + 1)
        dw = np.diff(edges)
        w = edges[:-1] + dw * rng.random(n_comp)          # one random w per bin
        amp = np.sqrt(2.0 * jonswap(w, hs, tp, gamma) * dw)
        amp *= (hs / 4.0) / np.sqrt(0.5 * np.sum(amp ** 2))   # exact variance

        # directions: stratified draw from D(theta), shuffled over the components
        tf = np.linspace(-np.pi, np.pi, 4001)
        cdf = np.cumsum(spreading(tf, mean_dir, spread))
        cdf = (cdf - cdf[0]) / (cdf[-1] - cdf[0])
        u = (rng.permutation(n_comp) + rng.random(n_comp)) / n_comp
        theta = np.interp(u, cdf, tf)

        self.w = w
        self.k = w ** 2 / G
        self.theta = theta
        self.amp = amp
        self.phase = rng.uniform(0.0, 2.0 * np.pi, n_comp)
        self.dw = dw

    # ------------------------------------------------------------------
    def elevation(self, t, x=0.0, y=0.0):
        """Surface height at time t (array) and point (x, y)."""
        t = np.asarray(t, float)[..., None]
        kx = self.k * (np.cos(self.theta) * np.asarray(x)[..., None]
                       + np.sin(self.theta) * np.asarray(y)[..., None])
        return np.sum(self.amp * np.cos(kx - self.w * t + self.phase), axis=-1)

    def slope(self, t, x=0.0, y=0.0):
        """(d eta/dx, d eta/dy) at time t and point (x, y)."""
        t = np.asarray(t, float)[..., None]
        kx = self.k * (np.cos(self.theta) * np.asarray(x)[..., None]
                       + np.sin(self.theta) * np.asarray(y)[..., None])
        s = -self.amp * self.k * np.sin(kx - self.w * t + self.phase)
        return (np.sum(s * np.cos(self.theta), axis=-1),
                np.sum(s * np.sin(self.theta), axis=-1))

    # ------------------------------------------------------------------
    def moment(self, n):
        """Spectral moment m_n = sum a^2 / 2 * w^n of this realisation."""
        return float(np.sum(0.5 * self.amp ** 2 * self.w ** n))

    @property
    def hs_realised(self):
        return 4.0 * np.sqrt(self.moment(0))

    @property
    def tz(self):
        """Mean zero-crossing period, 2 pi sqrt(m0 / m2)."""
        return 2.0 * np.pi * np.sqrt(self.moment(0) / self.moment(2))
