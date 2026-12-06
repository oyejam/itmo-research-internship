"""
calibration.py - intervals for the forecast of the deck motion (PHASE3_PROTOCOL.md, section 3).

For heave, heave rate, roll and pitch, and for every lead step h of the horizon, the
Calibrator keeps a radius r(t, h, c): the forecast is meant to be within r of the truth with
a chosen probability. Four ways of getting the radius:

    aci      empirical quantile of the last W realised errors, at a level that is adapted
             online (Gibbs and Candes 2021). The error of a forecast issued at t for lead h
             is known only at t + h, so the update at time t uses the miss of the forecast
             issued h steps earlier (delayed feedback).
    gauss    z times the running root mean square of the realised errors (baseline B2)
    const    a fixed table (baseline B4)
    zero     radius 0 (the arm C0, which only adds the constraint)

aci and gauss need a record of past errors. Before t = 0 a copy of the forecaster is run in
shadow on the deck motion of the pre-flight watch, so that the windows are full at take-off.
The shadow copy has its own observation noise stream. The flight forecaster is built exactly as
in the arm B1, and its forecasts are not changed by the calibrator.

Deck row layout: x y z roll pitch yaw vx vy vz roll_rate pitch_rate yaw_rate.
"""

from __future__ import annotations

from bisect import bisect_left, insort
from collections import deque

import numpy as np
from scipy.stats import norm

from .forecast import make_forecaster

CHAN = (2, 8, 3, 4)                  # columns of the deck row: heave, heave rate, roll, pitch
NAMES = ("z", "vz", "roll", "pitch")
VZ = 1                               # position of the heave rate in CHAN


class _Window:
    """Last W errors of one channel at one lead: a ring and a sorted copy for quantiles."""

    __slots__ = ("ring", "sorted", "W", "sumsq")

    def __init__(self, W):
        self.ring, self.sorted, self.W, self.sumsq = deque(), [], W, 0.0

    def push(self, e):
        if len(self.ring) == self.W:
            old = self.ring.popleft()
            del self.sorted[bisect_left(self.sorted, old)]
            self.sumsq -= old * old
        self.ring.append(e)
        insort(self.sorted, e)
        self.sumsq += e * e

    def quantile(self, level):
        m = len(self.sorted)
        if m == 0:
            return 0.0
        pos = min(max(level, 0.0), 1.0) * (m - 1)
        lo = int(pos)
        hi = min(lo + 1, m - 1)
        f = pos - lo
        return self.sorted[lo] * (1.0 - f) + self.sorted[hi] * f

    def rms(self):
        return float(np.sqrt(max(self.sumsq, 0.0) / len(self.ring))) if self.ring else 0.0

    def __len__(self):
        return len(self.ring)


class IntervalEstimator:
    """Radii for n leads and len(CHAN) channels, with an optional split into regimes."""

    def __init__(self, n, method="aci", alpha=0.10, gamma=0.01, W=1200, regimes=1, min_count=50,
                 table=None, scale=1.0):
        self.n, self.method, self.alpha_target = n, method, alpha
        self.gamma, self.min_count, self.regimes = gamma, min_count, regimes
        C = len(CHAN)
        self.win = [[[_Window(W) for _ in range(C)] for _ in range(n)] for _ in range(regimes)]
        self.alpha = np.full((regimes, n, C), alpha)
        self.z = float(norm.ppf(1.0 - alpha / 2.0))               # two-sided, so 1.645 for 90 %
        self.table = None if table is None else np.asarray(table, float) * scale

    def radius(self, reg):
        """reg: (n, C) integer regime of each forecast value. Returns (n, C)."""
        n, C = self.n, len(CHAN)
        out = np.zeros((n, C))
        if self.method == "zero":
            return out
        if self.method == "const":
            return self.table[:n].copy()
        for h in range(n):
            for c in range(C):
                w = self.win[reg[h, c]][h][c]
                if self.method == "aci":
                    out[h, c] = w.quantile(1.0 - self.alpha[reg[h, c], h, c])
                else:
                    out[h, c] = self.z * w.rms()
        return out

    def update(self, h, c, reg, err, miss):
        w = self.win[reg][h][c]
        if self.method == "aci" and len(w) >= self.min_count:
            self.alpha[reg, h, c] += self.gamma * (self.alpha_target - miss)
        w.push(err)


class Calibrator:
    """A forecaster that also reports the radius of its forecast (attribute `radius`, shape (n, 4))."""

    def __init__(self, base, deck, seed, spec, n=20, dt=0.1, forecaster_spec=None):
        self.base, self.n, self.dt, self.spec = base, n, dt, dict(spec)
        method = self.spec["method"]
        self.R = 3 if self.spec.get("mondrian") else 1
        self.edges = None                 # terciles of the predicted |vz|, from the shadow period
        self.est = IntervalEstimator(
            n, method, alpha=self.spec.get("alpha", 0.10), gamma=self.spec.get("gamma", 0.01),
            W=self.spec.get("W", 1200), regimes=self.R, table=self.spec.get("table"),
            scale=self.spec.get("scale", 1.0))
        self.hist = deque(maxlen=n)
        self.radius = np.zeros((n, len(CHAN)))
        self.scored = np.zeros((n, len(CHAN)))
        self.missed = np.zeros((n, len(CHAN)))
        self.scored_reg = np.zeros((3, n, len(CHAN)))             # diagnostics by tercile of the predicted |vz|
        self.missed_reg = np.zeros((3, n, len(CHAN)))
        self.rad_sum = np.zeros((n, len(CHAN)))
        self.rad_n = 0
        self.phase_sum = np.zeros((n, len(CHAN)))
        self.phase_n = 0
        self.last_miss = deque(maxlen=10)                          # misses at lead 1, last second
        self.flight = False
        if method in ("aci", "gauss"):
            self._shadow(deck, seed, forecaster_spec or {"kind": "ar"})
        self.flight = True

    # --- before take-off ----------------------------------------------------
    def _shadow(self, deck, seed, fspec):
        n, dt = self.n, self.dt
        span = float(self.spec.get("shadow", 122.0))
        k_end = int(round(span / dt))
        times = -dt * np.arange(k_end, 0, -1)
        D = np.asarray(deck.deck_state(times), float)               # only times before zero
        sp = dict(fspec)
        sp["t_start"] = -span
        sh = make_forecaster(sp, deck, int(seed) + 1000000)
        preds = np.empty((k_end, n, len(CHAN)))
        for k, t in enumerate(times):
            sh.observe(t, D[k])
            preds[k] = sh.predict(t, n, dt)[:, list(CHAN)]
        self.edges = np.quantile(np.abs(preds[:, :, VZ]), [1.0 / 3.0, 2.0 / 3.0])
        for k in range(k_end):
            self._score(D[k][list(CHAN)])
            self._issue(preds[k])

    # --- shared by the shadow and the flight --------------------------------
    def _regimes(self, pred):
        if self.R == 1:
            return np.zeros((self.n, len(CHAN)), int)
        r = np.searchsorted(self.edges, np.abs(pred[:, VZ]))
        return np.tile(r[:, None], (1, len(CHAN)))

    def _issue(self, pred):
        reg = self._regimes(pred)
        rad = self.est.radius(reg)
        dreg = None if self.edges is None else np.searchsorted(self.edges, np.abs(pred[:, VZ]))
        self.hist.append((pred.copy(), rad, reg, dreg))
        self.radius = rad
        if self.flight:
            self.rad_sum += rad
            self.rad_n += 1
        return rad

    def _score(self, truth):
        """Score the forecasts that are due now: lead h of the forecast issued h steps ago."""
        hist = self.hist
        for h in range(1, self.n + 1):
            if len(hist) < h:
                break
            pred, rad, reg, dreg = hist[-h]
            err = np.abs(truth - pred[h - 1])
            miss = err > rad[h - 1]
            for c in range(len(CHAN)):
                self.est.update(h - 1, c, reg[h - 1, c], float(err[c]), float(miss[c]))
            if self.flight:
                self.scored[h - 1] += 1
                self.missed[h - 1] += miss
                if dreg is not None:
                    self.scored_reg[dreg[h - 1], h - 1] += 1
                    self.missed_reg[dreg[h - 1], h - 1] += miss
                if h == 1:
                    self.last_miss.append(miss.astype(float))

    # --- forecaster interface ------------------------------------------------
    def observe(self, t, deck_state):
        self.base.observe(t, deck_state)
        self._score(np.asarray(deck_state, float)[list(CHAN)])

    def predict(self, t, n, dt):
        assert n == self.n, "the calibrator was built for a horizon of %d steps" % self.n
        out = self.base.predict(t, n, dt)
        self._issue(np.asarray(out, float)[:, list(CHAN)])
        return out

    def record_phase(self, active):
        """Called by the closed loop: is the margin in use at this step?"""
        if active:
            self.phase_sum += self.radius
            self.phase_n += 1

    def summary(self):
        cov = np.where(self.scored > 0, 1.0 - self.missed / np.maximum(self.scored, 1), np.nan)
        return dict(names=list(NAMES),
                    coverage=cov.tolist(),
                    scored=self.scored.tolist(), missed=self.missed.tolist(),
                    scored_regime=self.scored_reg.tolist(), missed_regime=self.missed_reg.tolist(),
                    radius_mean=(self.rad_sum / max(self.rad_n, 1)).tolist(),
                    radius_landing_mean=(self.phase_sum / max(self.phase_n, 1)).tolist(),
                    landing_steps=int(self.phase_n),
                    touchdown_coverage=(1.0 - np.mean(self.last_miss, axis=0)).tolist() if self.last_miss else None)
