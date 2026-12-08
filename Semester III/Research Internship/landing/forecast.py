"""
forecast.py - deck-motion forecasters.

A forecaster has two methods:

    observe(t, deck_state)    called every control step with the deck state
    predict(t, n, dt)         deck states at t + dt, ..., t + n dt, shape (n, 12)

PerfectForecaster reads the true future motion. It plays the role of the
model-based predictor of the reproduced paper, whose error is not studied
there, and gives the upper bound on what any forecast can do.

Phase 2 adds two families (see PHASE2_PROTOCOL.md):

    SyntheticErrorForecaster   the truth plus an error of controlled size
    NoisyHoldForecaster        constant velocity extrapolation of noisy observations
    ArForecaster               autoregressive predictor of noisy observations

The last two use only what they have observed. They never read the future of
the deck. The deck object is used only to fill their buffer with the motion of
the two minutes before t = 0 (the vessel was observed before the UAV took off).

State layout of a deck row: x y z, roll pitch yaw, vx vy vz, roll_rate pitch_rate yaw_rate.
"""

from __future__ import annotations

from collections import deque

import numpy as np

# coordinates that matter for the touchdown: heave, roll, pitch
POSE = (2, 3, 4)
RATE = (8, 9, 10)

# standard deviation of heave (m), roll and pitch (rad) of the deck, from
# results/phase1/e01_sea_vessel.json (8 realisations of 15 min per sea state)
_D = np.deg2rad
DECK_SD = {
    ("catamaran", 0.5): (0.10359, _D(2.05785), _D(1.69982)),
    ("catamaran", 1.0): (0.23193, _D(2.59669), _D(2.23264)),
    ("catamaran", 2.0): (0.49018, _D(3.06575), _D(2.82060)),
    ("catamaran", 3.0): (0.73767, _D(3.18998), _D(2.98593)),
    ("monohull", 0.5): (0.10740, _D(5.25896), _D(1.73558)),
    ("monohull", 1.0): (0.23343, _D(6.20169), _D(2.25270)),
    ("monohull", 2.0): (0.48926, _D(6.63955), _D(2.81612)),
    ("monohull", 3.0): (0.73605, _D(6.57658), _D(2.96255)),
}


class PerfectForecaster:
    def __init__(self, deck):
        self.deck = deck

    def observe(self, t, deck_state):
        pass

    def predict(self, t, n, dt):
        return self.deck.deck_forecast(t, n, dt)


class HoldForecaster:
    """Constant velocity extrapolation of the last observed deck state
    (angles and positions advance with their rates). A deliberately weak
    reference forecaster. It reads the exact state and rates."""

    def __init__(self):
        self.t = None
        self.s = None

    def observe(self, t, deck_state):
        self.t, self.s = t, np.asarray(deck_state, float)

    def predict(self, t, n, dt):
        h = (t - self.t) + dt * np.arange(1, n + 1)
        out = np.tile(self.s, (n, 1))
        out[:, 0:6] += h[:, None] * self.s[6:12][None, :]
        return out


class SyntheticErrorForecaster:
    """The true deck motion plus an error of a chosen size (family S).

    error_c(t, h) = rho * sd_c * (h / H) * a_c(t)      for heave, roll and pitch

    sd_c is the standard deviation of the coordinate, H = 2 s, and a_c(t) is a
    unit variance Ornstein-Uhlenbeck process, independent per coordinate, with
    correlation time tc. The rates carry the derivative of the pose error.
    """

    def __init__(self, deck, rho, sd, tc, seed, H=2.0, coords=(True, True, True)):
        self.deck = deck
        self.mask = np.asarray(coords, float)           # which of heave, roll, pitch carry the error
        self.rho = float(rho)
        self.sd = np.asarray(sd, float)
        self.tc = float(tc)
        self.H = float(H)
        self.rng = np.random.default_rng(880000 + int(seed))
        self.a = self.rng.standard_normal(3)
        self.t = None

    def observe(self, t, deck_state):
        pass

    def _advance(self, t, dt):
        if self.t is not None:
            k = int(round((t - self.t) / dt))
            phi = np.exp(-dt / self.tc)
            for _ in range(max(k, 0)):
                self.a = phi * self.a + np.sqrt(1.0 - phi * phi) * self.rng.standard_normal(3)
        self.t = t

    def predict(self, t, n, dt):
        self._advance(t, dt)
        out = np.array(self.deck.deck_forecast(t, n, dt), float)
        h = dt * np.arange(1, n + 1)
        amp = self.rho * self.sd * self.a * self.mask           # error at the end of the horizon
        out[:, list(POSE)] += (h[:, None] / self.H) * amp[None, :]
        out[:, list(RATE)] += amp[None, :] / self.H
        return out


class DeckObserver:
    """Noisy observations of heave, roll and pitch, with a short history.

    The buffer starts with the two minutes before t = 0. The pose and rate at
    the latest time come from a quadratic least squares fit to the last
    `win` samples. The other coordinates (x, y, yaw and the velocities) are
    taken as observed without noise.
    """

    def __init__(self, deck, seed, sigma_heave=0.02, sigma_att=np.deg2rad(0.1),
                 warmup=120.0, dt=0.1, win=9, t_start=0.0):
        self.rng = np.random.default_rng(770000 + int(seed))
        self.sig = np.array([sigma_heave, sigma_att, sigma_att])
        self.dt = dt
        self.win = win
        self.buf = deque(maxlen=int(round(warmup / dt)) + 1)
        n0 = int(round(warmup / dt))
        tw = t_start - dt * np.arange(n0, 0, -1)          # the watch ends at t_start (0 in flight)
        past = np.asarray(deck.deck_state(tw), float)[:, list(POSE)]
        for row in past:
            self.buf.append(row + self.sig * self.rng.standard_normal(3))
        self.last = None

    def observe(self, t, deck_state):
        s = np.asarray(deck_state, float)
        self.buf.append(s[list(POSE)] + self.sig * self.rng.standard_normal(3))
        self.last = s.copy()

    def series(self):
        return np.array(self.buf)

    def now(self):
        """Pose and rate at the latest time (3 values each), quadratic fit."""
        y = np.array(self.buf)[-self.win:]
        k = (np.arange(self.win) - (self.win - 1)) * self.dt     # times relative to the latest sample
        V = np.stack([np.ones(self.win), k, k * k], axis=1)
        coef, *_ = np.linalg.lstsq(V, y, rcond=None)
        return coef[0], coef[1]


class NoisyHoldForecaster:
    """Constant velocity extrapolation of the observed deck (R-hold)."""

    def __init__(self, deck, seed, **obs):
        self.obs = DeckObserver(deck, seed, **obs)

    def observe(self, t, deck_state):
        self.obs.observe(t, deck_state)

    def predict(self, t, n, dt):
        pose, rate = self.obs.now()
        s = self.obs.last.copy()
        s[list(POSE)] = pose
        s[list(RATE)] = rate
        h = dt * np.arange(1, n + 1)
        out = np.tile(s, (n, 1))
        out[:, 0:6] += h[:, None] * s[6:12][None, :]
        return out


class ArForecaster:
    """Autoregressive predictor of heave, roll and pitch (R-AR, B1 of the plan).

    Per coordinate, an AR(order) model of the demeaned observations at the
    control rate, fitted by regularised least squares on the last `window`
    seconds and refitted every `refit` seconds, applied recursively over the
    horizon. If a prediction grows beyond four standard deviations of the
    window the coordinate falls back to the constant velocity extrapolation.
    The other coordinates use the constant velocity extrapolation.
    """

    def __init__(self, deck, seed, order=30, window=120.0, refit=1.0, dt=0.1, **obs):
        self.obs = DeckObserver(deck, seed, warmup=window, dt=dt, **obs)
        self.order = order
        self.refit_every = max(1, int(round(refit / dt)))
        self.count = 0
        self.coef = [None, None, None]
        self.mean = np.zeros(3)
        self.std = np.ones(3)
        self._fit()

    def observe(self, t, deck_state):
        self.obs.observe(t, deck_state)
        self.count += 1
        if self.count % self.refit_every == 0:
            self._fit()

    def _fit(self):
        y = self.obs.series()
        p = self.order
        for c in range(3):
            v = y[:, c]
            m = v.mean()
            z = v - m
            self.mean[c], self.std[c] = m, z.std() + 1e-12
            X = np.stack([z[p - j - 1:len(z) - j - 1] for j in range(p)], axis=1)
            t = z[p:]
            A = X.T @ X
            lam = 1e-6 * np.trace(A) / p
            self.coef[c] = np.linalg.solve(A + lam * np.eye(p), X.T @ t)

    def predict(self, t, n, dt):
        pose, rate = self.obs.now()
        s = self.obs.last.copy()
        s[list(POSE)] = pose
        s[list(RATE)] = rate
        h = dt * np.arange(1, n + 1)
        out = np.tile(s, (n, 1))
        out[:, 0:6] += h[:, None] * s[6:12][None, :]            # constant velocity everywhere first
        y = self.obs.series()
        p = self.order
        for c in range(3):
            hist = list(y[-p:, c] - self.mean[c])
            pred = np.empty(n)
            for k in range(n):
                val = float(np.dot(self.coef[c], hist[::-1][:p]))
                hist.append(val)
                pred[k] = val
            if np.max(np.abs(pred)) > 4.0 * self.std[c]:
                continue
            pose_c = pred + self.mean[c]
            out[:, POSE[c]] = pose_c
            out[:, RATE[c]] = np.gradient(pose_c, dt) if n > 1 else rate[c]
        return out


class ArHorizontalOracle(ArForecaster):
    """R-AR for heave, roll and pitch with the true future of x, y and yaw (PHASE4_PROTOCOL.md, section 4).

    The heave, roll and pitch channels (pose and rates) are those of ArForecaster on the same seed, so the two
    differ only in the horizontal channels. This is an oracle for the horizontal part: it reads the future of
    the deck for x, y and yaw, as the perfect forecaster does. It is used to measure how much of the loss of
    R-AR comes from the horizontal extrapolation, not as a candidate controller."""

    HORIZONTAL_POSE = (0, 1, 5)
    HORIZONTAL_RATE = (6, 7, 11)

    def __init__(self, deck, seed, **kw):
        super().__init__(deck, seed, **kw)
        self.deck = deck

    def predict(self, t, n, dt):
        out = super().predict(t, n, dt)
        truth = np.asarray(self.deck.deck_forecast(t, n, dt), float)
        for j in self.HORIZONTAL_POSE + self.HORIZONTAL_RATE:
            out[:, j] = truth[:, j]
        return out


def make_forecaster(spec, deck, seed, info=None):
    """Build a forecaster from a JSON friendly spec.

    spec: None or "perfect", or a dict with "kind" in
          "perfect", "synthetic" (rho), "hold", "ar" and optional observation noise
          settings (sigma_heave, sigma_att). info: dict with hs, tp and vessel,
          needed by "synthetic" to find the deck standard deviations.
    """
    if spec is None or spec == "perfect":
        return PerfectForecaster(deck)
    if isinstance(spec, str):
        spec = {"kind": spec}
    spec = dict(spec)
    kind = spec.pop("kind")
    if kind == "perfect":
        return PerfectForecaster(deck)
    if kind == "synthetic":
        rho = spec["rho"]
        if rho == 0:
            return PerfectForecaster(deck)
        info = info or {}
        sd = spec.get("sd") or DECK_SD[(info["vessel"], float(info["hs"]))]
        return SyntheticErrorForecaster(deck, rho, sd, tc=0.5 * float(info["tp"]), seed=seed,
                                        coords=spec.get("coords", (True, True, True)))
    if kind == "hold":
        return NoisyHoldForecaster(deck, seed, **spec)
    if kind == "ar":
        return ArForecaster(deck, seed, **spec)
    if kind == "ar_xy":
        return ArHorizontalOracle(deck, seed, **spec)
    raise ValueError("unknown forecaster kind: %s" % kind)
