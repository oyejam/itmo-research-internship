"""
uav.py - the UAV models.

1. linear_model(): the 12-state hover linearisation used by the reproduced
   paper. State [x y z roll pitch yaw vx vy vz roll_rate pitch_rate yaw_rate],
   input = squared rotor speed deviation per unit of the hover value, so that
   u = 1 is hover (the same convention as the Semester II model).

2. NonlinearUav: rigid body with six degrees of freedom, a quaternion for the
   attitude, first-order rotor lag, speed and torque saturation, translational
   drag and a wind input. Its hover linearisation is the model above (checked
   in tests/test_uav.py), so the two differ only by what the linearisation
   leaves out.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.linalg import expm


@dataclass
class UavParams:
    mass: float = 3.5
    arm: float = 0.325
    Ixx: float = 0.082
    Iyy: float = 0.084
    Izz: float = 0.145
    kT: float = 1.9e-5          # thrust coefficient, N per (rad/s)^2
    b: float = 2.6e-7           # drag torque coefficient, N m per (rad/s)^2
    g: float = 9.80665
    s_min: float = 0.15         # limits of the squared rotor speed (hover = 1)
    s_max: float = 2.20
    du_max: float = 0.35        # per-step input increment limit used by the MPC
    tau_rotor: float = 0.05     # rotor speed time constant, s
    drag_lin: float = 0.10      # N per (m/s)
    drag_quad: float = 0.03     # N per (m/s)^2

    @property
    def hover_w2(self):
        """Physical squared rotor speed in hover."""
        return self.mass * self.g / (4.0 * self.kT)


# ----------------------------------------------------------------------------
# linear model
# ----------------------------------------------------------------------------
def linear_model(p: UavParams, Ts: float):
    """Continuous (Ac, Bc) and zero-order-hold discrete (A, B) matrices."""
    g, m, l, kT, b = p.g, p.mass, p.arm, p.kT, p.b
    Ac = np.zeros((12, 12))
    Ac[0, 6] = Ac[1, 7] = Ac[2, 8] = 1.0
    Ac[3, 9] = Ac[4, 10] = Ac[5, 11] = 1.0
    Ac[6, 4] = g
    Ac[7, 3] = -g
    hp = p.hover_w2
    Bc = np.zeros((12, 4))
    Bc[8, :] = kT / m * hp
    Bc[9, :] = np.array([-1, -1, 1, 1]) * kT * l / p.Ixx * hp
    Bc[10, :] = np.array([-1, 1, 1, -1]) * kT * l / p.Iyy * hp
    Bc[11, :] = np.array([-1, 1, -1, 1]) * b / p.Izz * hp
    M = expm(np.block([[Ac, Bc], [np.zeros((4, 16))]]) * Ts)
    return Ac, Bc, M[:12, :12], M[:12, 12:16]


# ----------------------------------------------------------------------------
# rotations
# ----------------------------------------------------------------------------
def quat_to_rot(q):
    w, x, y, z = q
    return np.array([
        [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
        [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
        [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def euler_to_quat(roll, pitch, yaw):
    cr, sr = np.cos(roll / 2), np.sin(roll / 2)
    cp, sp = np.cos(pitch / 2), np.sin(pitch / 2)
    cy, sy = np.cos(yaw / 2), np.sin(yaw / 2)
    return np.array([cr * cp * cy + sr * sp * sy,
                     sr * cp * cy - cr * sp * sy,
                     cr * sp * cy + sr * cp * sy,
                     cr * cp * sy - sr * sp * cy])


def rot_to_euler(R):
    """ZYX Euler angles (roll, pitch, yaw) of a rotation matrix."""
    return np.array([np.arctan2(R[2, 1], R[2, 2]),
                     -np.arcsin(np.clip(R[2, 0], -1.0, 1.0)),
                     np.arctan2(R[1, 0], R[0, 0])])


def body_rate_to_euler_rate(euler, w):
    roll, pitch = euler[0], euler[1]
    sr, cr = np.sin(roll), np.cos(roll)
    tp, cp = np.tan(pitch), np.cos(pitch)
    return np.array([w[0] + sr * tp * w[1] + cr * tp * w[2],
                     cr * w[1] - sr * w[2],
                     (sr * w[1] + cr * w[2]) / cp])


def euler_rate_to_body_rate(euler, ed):
    roll, pitch = euler[0], euler[1]
    sr, cr = np.sin(roll), np.cos(roll)
    sp, cp = np.sin(pitch), np.cos(pitch)
    return np.array([ed[0] - sp * ed[2],
                     cr * ed[1] + sr * cp * ed[2],
                     -sr * ed[1] + cr * cp * ed[2]])


# ----------------------------------------------------------------------------
# nonlinear model
# ----------------------------------------------------------------------------
class NonlinearUav:
    """State y = [p(3), v(3), q(4), w(3), s(4)]: world position and velocity,
    attitude quaternion, body angular rate, realised rotor values (squared
    speed over its hover value). Input: commanded rotor values u (4)."""

    def __init__(self, params: UavParams | None = None, rotor_lag=True,
                 drag=True, gyro=True):
        self.p = params or UavParams()
        self.rotor_lag, self.drag_on, self.gyro = rotor_lag, drag, gyro
        P = self.p
        self.I = np.diag([P.Ixx, P.Iyy, P.Izz])
        self.Iinv = np.diag([1 / P.Ixx, 1 / P.Iyy, 1 / P.Izz])
        self.c1 = P.mass * P.g / 4.0                    # thrust of one rotor in hover
        self.cz = self.c1 * (P.b / P.kT)                # yaw torque scale
        self.y = np.zeros(17)
        self.t = 0.0

    # --- state access ---------------------------------------------------
    def reset(self, x12, rotors=None):
        """Initialise from a 12-state (world velocity, Euler rates)."""
        x12 = np.asarray(x12, float)
        y = np.zeros(17)
        y[0:3], y[3:6] = x12[0:3], x12[6:9]
        y[6:10] = euler_to_quat(*x12[3:6])
        y[10:13] = euler_rate_to_body_rate(x12[3:6], x12[9:12])
        y[13:17] = 1.0 if rotors is None else rotors
        self.y, self.t = y, 0.0

    def state12(self):
        y = self.y
        R = quat_to_rot(y[6:10])
        e = rot_to_euler(R)
        return np.concatenate([y[0:3], e, y[3:6], body_rate_to_euler_rate(e, y[10:13])])

    @property
    def rotation(self):
        return quat_to_rot(self.y[6:10])

    @property
    def body_rate(self):
        return self.y[10:13]

    # --- dynamics -------------------------------------------------------
    def deriv(self, y, u, wind):
        P = self.p
        s = y[13:17]
        R = quat_to_rot(y[6:10])
        thrust = self.c1 * np.sum(s)
        F = R[:, 2] * thrust
        F[2] -= P.mass * P.g
        if self.drag_on:
            vr = y[3:6] - wind
            F -= (P.drag_lin + P.drag_quad * np.linalg.norm(vr)) * vr
        w = y[10:13]
        tau = np.array([self.c1 * P.arm * (-s[0] - s[1] + s[2] + s[3]),
                        self.c1 * P.arm * (-s[0] + s[1] + s[2] - s[3]),
                        self.cz * (-s[0] + s[1] - s[2] + s[3])])
        gyro = np.cross(w, self.I @ w) if self.gyro else 0.0
        dy = np.empty(17)
        dy[0:3] = y[3:6]
        dy[3:6] = F / P.mass
        qw, qx, qy, qz = y[6:10]
        dy[6:10] = 0.5 * np.array([-qx * w[0] - qy * w[1] - qz * w[2],
                                   qw * w[0] + qy * w[2] - qz * w[1],
                                   qw * w[1] - qx * w[2] + qz * w[0],
                                   qw * w[2] + qx * w[1] - qy * w[0]])
        dy[10:13] = self.Iinv @ (tau - gyro)
        uc = np.clip(u, P.s_min, P.s_max)
        dy[13:17] = (uc - s) / P.tau_rotor if self.rotor_lag else 0.0
        return dy

    def step(self, u, dt, wind0=None, windm=None, wind1=None):
        """One RK4 step of length dt with the rotor command held constant."""
        z = np.zeros(3)
        w0 = z if wind0 is None else wind0
        wm = w0 if windm is None else windm
        w1 = wm if wind1 is None else wind1
        y = self.y
        if not self.rotor_lag:
            y = y.copy()
            y[13:17] = np.clip(u, self.p.s_min, self.p.s_max)
        k1 = self.deriv(y, u, w0)
        k2 = self.deriv(y + 0.5 * dt * k1, u, wm)
        k3 = self.deriv(y + 0.5 * dt * k2, u, wm)
        k4 = self.deriv(y + dt * k3, u, w1)
        y = y + dt / 6.0 * (k1 + 2 * k2 + 2 * k3 + k4)
        y[6:10] /= np.linalg.norm(y[6:10])
        if not self.rotor_lag:
            y[13:17] = np.clip(u, self.p.s_min, self.p.s_max)
        self.y = y
        self.t += dt


# ----------------------------------------------------------------------------
# wind
# ----------------------------------------------------------------------------
class Wind:
    """Mean wind plus first-order Gauss-Markov turbulence, one value per axis.

    Samples are stored every dt/2 so that a fourth-order integrator can read
    the values at t, t + dt/2 and t + dt without calling back."""

    def __init__(self, mean=(0.0, 0.0, 0.0), sigma=0.0, tau=2.0, dt=0.01,
                 duration=120.0, seed=0, sigma_z_ratio=0.5):
        h = dt / 2.0
        n = int(np.ceil(duration / h)) + 3
        rng = np.random.default_rng(777001 + int(seed))
        phi = np.exp(-h / tau)
        scale = sigma * np.array([1.0, 1.0, sigma_z_ratio])
        x = np.zeros((n, 3))
        x[0] = scale * rng.standard_normal(3)
        noise = rng.standard_normal((n, 3))
        for i in range(1, n):
            x[i] = phi * x[i - 1] + scale * np.sqrt(1.0 - phi ** 2) * noise[i]
        self.v = np.asarray(mean, float) + x
        self.dt = dt

    def triple(self, i):
        """Wind at the start, middle and end of the i-th step of length dt."""
        return self.v[2 * i], self.v[2 * i + 1], self.v[2 * i + 2]
