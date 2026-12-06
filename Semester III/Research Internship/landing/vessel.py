"""
vessel.py - linear seakeeping model of a small USV (heave, roll, pitch) in a
directional sea, plus the pose of the landing deck.

Model. The hull is a set of waterplane patches j (area a_j at body position
(x_j, y_j), x forward, y to the left). A wave of height eta_j at a patch lifts
it by a buoyancy force

    F_j = rho g a_j (exp(-k T) eta_j - z_j),   z_j = heave + y_j roll - x_j pitch

(Froude-Krylov excitation with a depth attenuation exp(-k T), hydrostatic
restoring from the patch immersion). With mass, added mass and damping this
gives three decoupled second-order equations

    M3 z'' + B3 z' + C3 z = rho g e^{-kT} sum a_j eta_j
    I4 r'' + B4 r' + C4 r = rho g e^{-kT} sum a_j y_j eta_j
    I5 p'' + B5 p' + C5 p = -rho g e^{-kT} sum a_j x_j eta_j

(the hull patches are placed symmetrically, so the cross terms vanish).
Because the system is linear, the response to each wave component is a
complex gain (the response amplitude operator, RAO) at the encounter
frequency, and the motion is a sum of sinusoids, so velocities and
accelerations are exact.

Pitch is positive bow down, roll positive left side up, heave positive up.
The Euler convention is ZYX (R = Rz(yaw) Ry(pitch) Rx(roll)), the same as the
UAV, so deck and UAV angles can be compared directly.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass, field

import numpy as np

from .sea import G, SeaState

RHO = 1025.0


@dataclass
class VesselParams:
    mass: float = 600.0
    kxx: float = 0.9                 # gyration radii (m)
    kyy: float = 1.25
    added_heave: float = 0.5         # added mass as a fraction of mass
    added_roll: float = 0.3
    added_pitch: float = 0.5
    zeta_heave: float = 0.30         # damping ratios
    zeta_roll: float = 0.15
    zeta_pitch: float = 0.30
    hull_x: np.ndarray = field(default_factory=lambda: np.zeros(1))
    hull_y: np.ndarray = field(default_factory=lambda: np.zeros(1))
    hull_a: np.ndarray = field(default_factory=lambda: np.ones(1))
    draft: float = 0.30
    roll_extra_stiffness: float = 0.0   # N m/rad, e.g. mass g GM for a monohull
    deck: tuple = (0.0, 0.0, 1.3)       # deck centre in body axes (m)
    surge_follow: float = 0.8
    yaw0: float = np.deg2rad(20.0)
    yaw_wobble: float = 0.04            # amplitude of the slow heading change (rad)
    current: tuple = (0.15, -0.06)      # drift velocity (m/s), world axes
    start: tuple = (0.0, 0.0)


def catamaran():
    """Twin-hull USV, 5 m long, hulls 2 m apart. Stiff in roll and pitch."""
    n = 11
    L, hull_w, cwp = 5.0, 0.4, 0.75
    xs = (np.arange(n) + 0.5) / n * L - L / 2.0
    return VesselParams(hull_x=np.tile(xs, 2),
                        hull_y=np.repeat([1.0, -1.0], n),
                        hull_a=np.full(2 * n, hull_w * cwp * L / n))


def monohull():
    """Single hull, 5 m long, 1.4 m waterline beam, weak roll stiffness
    (metacentric height 0.25 m). Roll natural period about 2.6 s."""
    n = 11
    L, beam, cwp = 5.0, 1.4, 0.8
    xs = (np.arange(n) + 0.5) / n * L - L / 2.0
    m = 1500.0
    return VesselParams(mass=m, kxx=0.56, kyy=1.25,
                        hull_x=xs, hull_y=np.zeros(n),
                        hull_a=np.full(n, beam * cwp * L / n),
                        draft=0.45, roll_extra_stiffness=m * G * 0.25,
                        zeta_roll=0.10)


def hydrostatics(vp: VesselParams):
    """Restoring coefficients and effective inertias of the three modes."""
    c3 = RHO * G * np.sum(vp.hull_a)
    c4 = RHO * G * np.sum(vp.hull_a * vp.hull_y ** 2) + vp.roll_extra_stiffness
    c5 = RHO * G * np.sum(vp.hull_a * vp.hull_x ** 2)
    m3 = vp.mass * (1.0 + vp.added_heave)
    i4 = vp.mass * vp.kxx ** 2 * (1.0 + vp.added_roll)
    i5 = vp.mass * vp.kyy ** 2 * (1.0 + vp.added_pitch)
    return c3, c4, c5, m3, i4, i5


def natural_frequencies(vp: VesselParams):
    """Undamped natural frequencies (heave, roll, pitch) in rad/s."""
    c3, c4, c5, m3, i4, i5 = hydrostatics(vp)
    return np.sqrt(c3 / m3), np.sqrt(c4 / i4), np.sqrt(c5 / i5)


def rao(vp: VesselParams, w_enc, theta_rel, k=None, depth_factor=True):
    """Complex gains (heave, roll, pitch) per unit wave amplitude.

    w_enc      encounter frequencies (rad/s), shape (n,)
    theta_rel  wave travel direction relative to the bow axis (rad), shape (n,)
    k          wave numbers (default: deep water, w^2/g)
    The gains refer to the wave elevation at the body origin."""
    w = np.atleast_1d(np.asarray(w_enc, float))
    th = np.atleast_1d(np.asarray(theta_rel, float))
    k = w ** 2 / G if k is None else np.atleast_1d(np.asarray(k, float))
    att = np.exp(-k * vp.draft) if depth_factor else np.ones_like(k)

    ph = np.exp(1j * k[:, None] * (np.cos(th)[:, None] * vp.hull_x[None, :]
                                   + np.sin(th)[:, None] * vp.hull_y[None, :]))
    a = vp.hull_a[None, :]
    s0 = np.sum(a * ph, axis=1)
    sx = np.sum(a * vp.hull_x[None, :] * ph, axis=1)
    sy = np.sum(a * vp.hull_y[None, :] * ph, axis=1)

    c3, c4, c5, m3, i4, i5 = hydrostatics(vp)
    b3 = 2.0 * vp.zeta_heave * np.sqrt(c3 * m3)
    b4 = 2.0 * vp.zeta_roll * np.sqrt(c4 * i4)
    b5 = 2.0 * vp.zeta_pitch * np.sqrt(c5 * i5)
    d3 = c3 - w ** 2 * m3 - 1j * w * b3
    d4 = c4 - w ** 2 * i4 - 1j * w * b4
    d5 = c5 - w ** 2 * i5 - 1j * w * b5
    f = RHO * G * att
    # the extra roll stiffness (metacentric restoring) also carries the wave slope as excitation
    num4 = f * sy + att * vp.roll_extra_stiffness * 1j * k * np.sin(th)
    return f * s0 / d3, num4 / d4, -f * sx / d5


def rot_zyx(roll, pitch, yaw):
    """Rotation matrices R = Rz(yaw) Ry(pitch) Rx(roll) for arrays of angles."""
    cr, sr = np.cos(roll), np.sin(roll)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cy, sy = np.cos(yaw), np.sin(yaw)
    R = np.empty(np.shape(roll) + (3, 3))
    R[..., 0, 0] = cy * cp
    R[..., 0, 1] = cy * sp * sr - sy * cr
    R[..., 0, 2] = cy * sp * cr + sy * sr
    R[..., 1, 0] = sy * cp
    R[..., 1, 1] = sy * sp * sr + cy * cr
    R[..., 1, 2] = sy * sp * cr - cy * sr
    R[..., 2, 0] = -sp
    R[..., 2, 1] = cp * sr
    R[..., 2, 2] = cp * cr
    return R


class Vessel:
    """Vessel motion in one realisation of the sea.

    All outputs are analytic in time, so the same object gives the true deck
    motion and any number of look-ahead samples without integration error.
    `seed` only sets the phases of the slow heading change."""

    def __init__(self, sea: SeaState, vp: VesselParams | None = None, seed=0):
        self.sea = sea
        self.vp = vp = copy.deepcopy(vp) if vp is not None else catamaran()
        cur = np.array(vp.current, float)
        start = np.array(vp.start, float)

        k, w, th, amp, eps = sea.k, sea.w, sea.theta, sea.amp, sea.phase
        ex, ey = np.cos(th), np.sin(th)
        self.w_enc = w - k * (ex * cur[0] + ey * cur[1])         # Doppler shift
        base = amp * np.exp(1j * (k * (ex * start[0] + ey * start[1]) + eps))

        gh, gr, gp = rao(vp, self.w_enc, th - vp.yaw0, k=k)
        att = np.exp(-k * vp.draft)
        self.c_heave = base * gh
        self.c_roll = base * gr
        self.c_pitch = base * gp
        # horizontal motion: the vessel follows the orbital displacement of the surface
        self.c_x = base * 1j * ex * vp.surge_follow * att
        self.c_y = base * 1j * ey * vp.surge_follow * att

        rng = np.random.default_rng(1000003 + int(seed))
        self._yaw_om = 2.0 * np.pi / np.array([31.0, 47.0])
        self._yaw_amp = vp.yaw_wobble * np.array([0.7, 0.3])
        self._yaw_ph = rng.uniform(0.0, 2.0 * np.pi, 2)
        self._start, self._cur = start, cur

    # ------------------------------------------------------------------
    def motion(self, t):
        """Vessel reference point. Returns a dict with arrays of shape (T,):
        pos (x, y, z), vel, euler (roll, pitch, yaw), euler_rate."""
        t = np.atleast_1d(np.asarray(t, float))
        vp = self.vp
        e = np.exp(-1j * np.outer(t, self.w_enc))
        mw = -1j * self.w_enc

        def s(coef, order=0):
            """Real part of sum coef exp(-i w_enc t), differentiated `order` times."""
            return (e @ (coef * mw ** order)).real

        pos = np.stack([self._start[0] + self._cur[0] * t + s(self.c_x),
                        self._start[1] + self._cur[1] * t + s(self.c_y),
                        s(self.c_heave)], axis=1)
        vel = np.stack([self._cur[0] + s(self.c_x, 1),
                        self._cur[1] + s(self.c_y, 1),
                        s(self.c_heave, 1)], axis=1)
        roll, pitch = s(self.c_roll), s(self.c_pitch)
        rolld, pitchd = s(self.c_roll, 1), s(self.c_pitch, 1)
        arg = np.outer(t, self._yaw_om) + self._yaw_ph
        yaw = vp.yaw0 + np.sum(self._yaw_amp * np.sin(arg), axis=1)
        yawd = np.sum(self._yaw_amp * self._yaw_om * np.cos(arg), axis=1)
        return dict(t=t, pos=pos, vel=vel,
                    euler=np.stack([roll, pitch, yaw], axis=1),
                    euler_rate=np.stack([rolld, pitchd, yawd], axis=1))

    def deck_state(self, t):
        """12-state of the deck centre, shape (T, 12):
        [x y z, roll pitch yaw, vx vy vz, roll_rate pitch_rate yaw_rate]."""
        m = self.motion(t)
        e, ed = m["euler"], m["euler_rate"]
        R = rot_zyx(e[:, 0], e[:, 1], e[:, 2])
        d = R @ np.asarray(self.vp.deck, float)           # lever arm in world axes
        # world angular velocity from the Euler rates (ZYX)
        cy, sy = np.cos(e[:, 2]), np.sin(e[:, 2])
        cp, sp = np.cos(e[:, 1]), np.sin(e[:, 1])
        ez = np.array([0.0, 0.0, 1.0])
        ey1 = np.stack([-sy, cy, np.zeros_like(sy)], axis=1)
        ex2 = np.stack([cy * cp, sy * cp, -sp], axis=1)
        om = ed[:, 2:3] * ez + ed[:, 1:2] * ey1 + ed[:, 0:1] * ex2
        vel = m["vel"] + np.cross(om, d)
        return np.hstack([m["pos"] + d, e, vel, ed])

    def deck_forecast(self, t, n, dt):
        """True deck state at t + dt, ..., t + n dt, shape (n, 12)."""
        return self.deck_state(t + dt * np.arange(1, n + 1))

    def normal(self, t):
        """Unit normal of the deck plane (world axes) at time t."""
        e = self.motion(t)["euler"]
        return (rot_zyx(e[:, 0], e[:, 1], e[:, 2]) @ np.array([0.0, 0.0, 1.0]))
