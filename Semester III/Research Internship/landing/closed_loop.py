"""
closed_loop.py - one landing, from the start of the approach to touchdown.

The MPC runs every Ts = 0.1 s. Two plants are available:

linear     x+ = A x + B u, the model the controller itself uses (this
           reproduces the setting of the reference paper and of the earlier
           Semester II and Tech Project runs)
nonlinear  six-degree-of-freedom vehicle with rotor lag and drag, driven by
           the reference tracker at 100 Hz from the trajectory the MPC plans,
           with optional wind turbulence and measurement noise

Both plants read the deck motion from the same object, so a sea (Gerstner or
JONSWAP) and a plant can be combined freely.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import controller as C
from .calibration import Calibrator
from .forecast import make_forecaster
from .metrics import touchdown_metrics, is_success
from .tracker import Tracker, TrackerParams
from .uav import NonlinearUav, UavParams, Wind
from .uncertainty_mpc import UncertaintyMpc


@dataclass
class Scenario:
    deck: object                                  # deck_state(t), deck_forecast(t, n, dt)
    plant: str = "linear"                         # "linear" or "nonlinear"
    x0: np.ndarray | None = None
    form: str = "soft"                            # "soft" (paper) or "box"
    N: int = 20
    max_time: float = 70.0
    forecaster: object | None = None              # a forecaster object, or None to build one from forecaster_spec
    forecaster_spec: object = None                # see forecast.make_forecaster; None means the perfect forecast
    forecast_info: dict | None = None             # hs, tp, vessel (needed by the synthetic forecaster)
    uav: UavParams = field(default_factory=UavParams)
    tracker: TrackerParams = field(default_factory=TrackerParams)
    heading_frame: bool = True                    # nonlinear plant: solve the MPC in the vehicle heading frame
    uprev_mode: str = "rotors"                   # nonlinear plant: MPC input memory from the realised rotors ("rotors") or its own plan ("virtual")
    rotor_lag: bool = True
    drag: bool = True
    wind_mean: tuple = (0.0, 0.0, 0.0)
    wind_sigma: float = 0.0
    wind_tau: float = 2.0
    meas_noise: tuple | None = None               # (position std m, attitude std rad)
    dt_phys: float = 0.01
    uncertainty: dict | None = None               # Phase 3: deck-relative limits with a margin (see run_landing)
    seed: int = 0
    keep_log: bool = True


def default_start(seed):
    """Start of the Semester II Monte Carlo: (-42, -18, 2) m with random offsets."""
    rng = np.random.RandomState(seed)
    x = np.zeros(12)
    x[0:3] = [-42.0 + 5.0 * rng.randn(), -18.0 + 3.0 * rng.randn(), 2.0]
    return x


def _rot2(psi):
    c, s = np.cos(psi), np.sin(psi)
    return np.array([[c, -s], [s, c]])


def to_heading_frame(S, psi_f, deck=False):
    """Express 12-state rows S (n, 12) in a frame turned by psi_f about the vertical.

    Positions and velocities are rotated by -psi_f and the yaw is made relative.
    For a UAV the roll and pitch already are angles about the heading axes. For
    the deck they are angles about the deck heading, so the tilt vector
    (pitch, -roll) is rotated by (deck yaw - psi_f)."""
    S = np.atleast_2d(S).copy()
    R = _rot2(-psi_f)
    out = S.copy()
    out[:, 0:2] = S[:, 0:2] @ R.T
    out[:, 6:8] = S[:, 6:8] @ R.T
    out[:, 5] = _wrap(S[:, 5] - psi_f)
    if deck:
        for i in range(S.shape[0]):
            Rd = _rot2(S[i, 5] - psi_f)
            t = Rd @ np.array([S[i, 4], -S[i, 3]])
            td = Rd @ np.array([S[i, 10], -S[i, 9]])
            out[i, 4], out[i, 3] = t[0], -t[1]
            out[i, 10], out[i, 9] = td[0], -td[1]
    return out


def from_heading_frame(S, psi_f):
    """Inverse of to_heading_frame for UAV states (planned trajectory)."""
    S = np.atleast_2d(S).copy()
    R = _rot2(psi_f)
    out = S.copy()
    out[:, 0:2] = S[:, 0:2] @ R.T
    out[:, 6:8] = S[:, 6:8] @ R.T
    out[:, 5] = _wrap(S[:, 5] + psi_f)
    return out


class _LinearPlant:
    def __init__(self, mpc, x0):
        self.A, self.B = mpc.A, mpc.B
        self.x = x0.copy()

    def state12(self):
        return self.x.copy()

    def advance(self, uprev, **_):
        self.x = self.A @ self.x + self.B @ uprev
        self.x[5] = _wrap(self.x[5])


def _wrap(a):
    return (a + np.pi) % (2.0 * np.pi) - np.pi


class _NonlinearPlant:
    def __init__(self, sc: Scenario, x0):
        self.sc = sc
        self.uav = NonlinearUav(sc.uav, rotor_lag=sc.rotor_lag, drag=sc.drag)
        self.uav.reset(x0)
        self.trk = Tracker(sc.uav, sc.tracker)
        self.wind = Wind(sc.wind_mean, sc.wind_sigma, sc.wind_tau, sc.dt_phys,
                         duration=sc.max_time + 5.0, seed=sc.seed)
        self.n_sub = int(round(0.1 / sc.dt_phys))
        self.istep = 0

    def state12(self):
        return self.uav.state12()

    def input_estimate(self):
        """Input deviation (from hover) that the linear model needs to reproduce the
        accelerations of the vehicle: the realised rotor values, with the mean
        scaled by the vertical share of the thrust."""
        s = self.uav.y[13:17]
        R = self.uav.rotation
        return s - s.mean() + (s.mean() * R[2, 2] - 1.0)

    def advance(self, uprev=None, z=None, az=None, Ts=0.1, lead=1.0):
        """Run one MPC period. z: (N+1, 12) with z[0] the measured state and the
        planned states after it, az: (N,) feed-forward vertical acceleration."""
        sc = self.sc
        dt = sc.dt_phys
        for i in range(self.n_sub):
            j = (i * dt) / Ts + lead
            j0 = int(min(np.floor(j), len(z) - 2))
            fr = min(j - j0, 1.0)
            zs = z[j0] + fr * (z[j0 + 1] - z[j0])
            a0 = az[min(j0, len(az) - 1)]
            a1 = az[min(j0 + 1, len(az) - 1)]
            ref = dict(p=zs[0:3], v=zs[6:9], euler=zs[3:6], euler_rate=zs[9:12],
                       az_ff=a0 + fr * (a1 - a0))
            u = self.trk.command(self.uav.y, ref, dt)
            w0, wm, w1 = self.wind.triple(self.istep)
            self.uav.step(u, dt, w0, wm, w1)
            self.istep += 1


def _set_margin(mpc, fc, unc, mode, height, dm):
    """Deck-relative limits of PHASE3_PROTOCOL.md section 5, active in DESCENT and FLARE below H_on.

    unc keys: v_lim (m/s), v_floor (m/s), H_on (m); optional tilt (bool), a_lim and a_floor (rad).
    The half width of the limit at prediction step k is max(floor, limit - radius(k))."""
    active = mode in ("DESCENT", "FLARE") and height < unc["H_on"]
    fc.record_phase(active)
    if not active:
        mpc.set_relative(None)
        return
    rad = unc.get("lam", 1.0) * fc.radius                  # lam scales the radius (Phase 4); 1 is the Phase 3 margin
    half = np.maximum(unc["v_floor"], unc["v_lim"] - rad[:, 1])
    at_floor = (unc["v_lim"] - rad[:, 1]) <= unc["v_floor"]
    fc.floor_sum = getattr(fc, "floor_sum", np.zeros(len(at_floor))) + at_floor
    fc.floor_n = getattr(fc, "floor_n", 0) + 1
    if unc.get("tilt"):
        r = np.maximum(rad[:, 2], rad[:, 3])               # one radius for both tilt angles, the deck angles are turned by its yaw
        ah = np.maximum(unc["a_floor"], unc["a_lim"] - r)
        mpc.set_relative(dm[:, 8], half, dm[:, 3:5], np.tile(ah[:, None], (1, 2)))
    else:
        mpc.set_relative(dm[:, 8], half)


def run_landing(sc: Scenario):
    p = C.default_params()
    p["mpc"]["N"] = sc.N
    p["uav"] = sc.uav
    unc = sc.uncertainty
    mpc = C.Mpc(p, form=sc.form) if unc is None else UncertaintyMpc(p, form=sc.form)
    Ts = p["mpc"]["Ts"]
    sm = C.StateMachine(p)
    x0 = sc.x0 if sc.x0 is not None else default_start(sc.seed)
    fc = sc.forecaster or make_forecaster(sc.forecaster_spec, sc.deck, sc.seed, sc.forecast_info)
    if unc is not None:
        fc = Calibrator(fc, sc.deck, sc.seed, unc, n=sc.N, dt=Ts, forecaster_spec=sc.forecaster_spec)
    rng = np.random.default_rng(555000 + sc.seed)

    plant = _LinearPlant(mpc, x0) if sc.plant == "linear" else _NonlinearPlant(sc, x0)
    uprev = np.zeros(4)
    umin = np.full(4, sc.uav.s_min - 1.0)
    umax = np.full(4, sc.uav.s_max - 1.0)
    max_steps = int(np.ceil(sc.max_time / Ts))
    log = dict(t=[], x=[], deck=[], mode=[], u=[], hdist=[]) if sc.keep_log else None
    outcome, mode = "timeout", "GET_ALTITUDE"
    x_true = x0.copy()
    deck = sc.deck.deck_state(0.0)[0]
    t = 0.0
    n_done = 0

    for k in range(max_steps):
        t = k * Ts
        deck = sc.deck.deck_state(t)[0]
        x_true = plant.state12()
        x = x_true.copy()
        if sc.meas_noise is not None:
            x[0:3] += sc.meas_noise[0] * rng.standard_normal(3)
            x[3:6] += sc.meas_noise[1] * rng.standard_normal(3)
        mode = sm.update(t, x, deck)
        if log is not None:
            log["t"].append(t)
            log["x"].append(x_true.copy())
            log["deck"].append(deck.copy())
            log["mode"].append(mode)
            log["u"].append(uprev + 1.0)
            log["hdist"].append(x_true[2] - deck[2])
        n_done = k
        if mode == "LANDED":
            outcome = "landed"
            break
        height = x_true[2] - deck[2]
        tilted = max(abs(x_true[3]), abs(x_true[4])) > 1.4        # about 80 degrees
        if (mode in ("DESCENT", "FLARE") and height < -0.3) or (sc.plant == "nonlinear" and tilted):
            outcome = "crash"
            break

        fc.observe(t, deck)
        dpred = fc.predict(t, sc.N, Ts)
        rotate = sc.plant == "nonlinear" and sc.heading_frame
        psi_f = x[5] if rotate else 0.0
        xm = to_heading_frame(x, psi_f)[0] if rotate else x
        dm = to_heading_frame(dpred, psi_f, deck=True) if rotate else dpred
        if unc is not None:
            _set_margin(mpc, fc, unc, mode, x[2] - deck[2], dm)
        ref = C.reference_trajectory(xm, dm, mode, p)
        if sc.plant == "nonlinear" and sc.uprev_mode == "rotors":
            uprev = plant.input_estimate()
        dU = mpc.solve(xm, uprev, ref, mode, x[2] - deck[2])
        uold = uprev
        uprev = np.clip(uprev + dU[:4], umin, umax)
        if sc.plant == "linear":
            plant.advance(uprev)
        else:
            traj, uplan = mpc.trajectory(xm, uold, dU)
            if rotate:
                traj = from_heading_frame(traj, psi_f)
            z = np.vstack([x, traj])
            z[:, 5] = z[0, 5] + _wrap(z[:, 5] - z[0, 5])        # no jump of 2 pi inside the plan
            az = (sc.uav.g / 4.0) * np.sum(uplan, axis=1)
            plant.advance(z=z, az=az, Ts=Ts, lead=sc.tracker.ref_lead)

    res = dict(outcome=outcome, t_end=float(t), steps=int(n_done), mode_end=mode)
    if hasattr(fc, "summary"):
        res["cal"] = fc.summary()
        if getattr(fc, "floor_n", 0):
            res["cal"]["floor_share"] = (fc.floor_sum / fc.floor_n).tolist()     # share of margin steps with the bound at the floor, per lead
    if outcome in ("landed",):
        m = touchdown_metrics(x_true, deck)
        res["metrics"] = m
        res["ok_paper"] = is_success(m, "paper")
        res["ok_strict"] = is_success(m, "strict")
    else:
        res["ok_paper"] = res["ok_strict"] = False
    if log is not None:
        for key in ("t", "x", "deck", "u", "hdist"):
            log[key] = np.array(log[key])
        res["log"] = log
    return res
