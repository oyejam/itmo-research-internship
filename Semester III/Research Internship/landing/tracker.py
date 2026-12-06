"""
tracker.py - reference tracker between the MPC trajectory and the rotors.

The MPC (a linear trajectory generator, as in the reproduced paper) gives a
reference with position, velocity, roll, pitch, yaw, their rates and a
feed-forward vertical acceleration. The tracker closes the loop on the
nonlinear vehicle:

  position loop   PID on position and velocity error -> acceleration command
  tilt            roll and pitch of the MPC reference plus the tilt that
                  produces the horizontal acceleration command (in the
                  heading frame, small-angle relation a = g (pitch, -roll))
  thrust          collective thrust for the vertical acceleration command
  attitude loop   rotation-matrix error with rate damping -> body torques
  mixer           thrust and torques -> four rotor commands (hover = 1)

All gains are in the TrackerParams dataclass.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .uav import UavParams, quat_to_rot, euler_rate_to_body_rate
from .vessel import rot_zyx


@dataclass
class TrackerParams:
    kp_xy: float = 6.0
    kd_xy: float = 4.5
    ki_xy: float = 0.8
    kp_z: float = 9.0
    kd_z: float = 6.0
    ki_z: float = 1.5
    int_limit: float = 2.0            # clamp of the position error integral, m s
    att_wn: float = 16.0              # attitude loop natural frequency, rad/s
    att_zeta: float = 0.9
    yaw_wn: float = 3.0               # yaw loop natural frequency, rad/s
    yaw_zeta: float = 1.0
    yaw_rate_max: float = 1.0         # slew limit of the heading command, rad/s
    a_fb_max: float = 0.6             # limit of the horizontal feedback acceleration, in g
    tilt_max: float = np.deg2rad(35.0)   # limit of the total tilt, keeps rotor margin for torque
    ref_lead: float = 0.0             # preview in MPC steps (0: x_meas to x_1, 1: x_1 to x_2)


def mixer(u_thrust, tau, P: UavParams):
    """Rotor commands (hover = 1) from collective thrust (N) and body torques (N m).

    The four torque and thrust patterns are orthogonal, so the inverse is a
    weighted sum. If a rotor leaves its limits the yaw torque is cut first,
    then the roll and pitch torques; thrust keeps priority."""
    c1 = P.mass * P.g / 4.0
    cz = c1 * (P.b / P.kT)
    tn = u_thrust / c1
    rx = tau[0] / (c1 * P.arm)
    ry = tau[1] / (c1 * P.arm)
    rz = tau[2] / cz

    def rotors(sxy, sz):
        a, b, c = sxy * rx, sxy * ry, sz * rz
        return 0.25 * np.array([tn - a - b - c, tn - a + b + c,
                                tn + a + b - c, tn + a - b + c])

    def feasible(s):
        return s.min() >= P.s_min and s.max() <= P.s_max

    s = rotors(1.0, 1.0)
    if feasible(s):
        return s
    for stage in ("yaw", "rollpitch"):
        lo, hi = 0.0, 1.0
        for _ in range(14):
            mid = 0.5 * (lo + hi)
            s = rotors(1.0, mid) if stage == "yaw" else rotors(mid, 0.0)
            if feasible(s):
                lo = mid
            else:
                hi = mid
        s = rotors(1.0, lo) if stage == "yaw" else rotors(lo, 0.0)
        if feasible(s):
            return s
    return np.clip(s, P.s_min, P.s_max)


class Tracker:
    def __init__(self, uav: UavParams, tp: TrackerParams | None = None):
        self.P = uav
        self.tp = tp or TrackerParams()
        self.I = np.array([uav.Ixx, uav.Iyy, uav.Izz])
        self.ei = np.zeros(3)
        self.yaw_ref = None

    def reset(self):
        self.ei = np.zeros(3)
        self.yaw_ref = None

    def command(self, y, ref, dt):
        """y: NonlinearUav state, ref: dict with p, v, az_ff, euler, euler_rate."""
        P, tp = self.P, self.tp
        p, v = y[0:3], y[3:6]
        R = quat_to_rot(y[6:10])
        w = y[10:13]
        # measured Euler angles
        roll = np.arctan2(R[2, 1], R[2, 2])
        pitch = -np.arcsin(np.clip(R[2, 0], -1.0, 1.0))
        yaw = np.arctan2(R[1, 0], R[0, 0])

        ep = ref["p"] - p
        ev = ref["v"] - v
        self.ei = np.clip(self.ei + ep * dt, -tp.int_limit, tp.int_limit)
        a = np.array([tp.kp_xy * ep[0] + tp.kd_xy * ev[0] + tp.ki_xy * self.ei[0],
                      tp.kp_xy * ep[1] + tp.kd_xy * ev[1] + tp.ki_xy * self.ei[1],
                      tp.kp_z * ep[2] + tp.kd_z * ev[2] + tp.ki_z * self.ei[2]])

        lim = tp.a_fb_max * P.g
        nh = np.hypot(a[0], a[1])
        if nh > lim:
            a[0:2] *= lim / nh
        c, s = np.cos(yaw), np.sin(yaw)
        ax_h = c * a[0] + s * a[1]
        ay_h = -s * a[0] + c * a[1]
        roll_d = ref["euler"][0] - ay_h / P.g
        pitch_d = ref["euler"][1] + ax_h / P.g
        # heading command with a slew limit (the MPC plan may turn faster than the vehicle can)
        if self.yaw_ref is None:
            self.yaw_ref = yaw
        err = (ref["euler"][2] - self.yaw_ref + np.pi) % (2.0 * np.pi) - np.pi
        step = float(np.clip(err, -tp.yaw_rate_max * dt, tp.yaw_rate_max * dt))
        self.yaw_ref += step
        yaw_d = self.yaw_ref
        yaw_rate_d = float(np.clip(ref["euler_rate"][2], -tp.yaw_rate_max, tp.yaw_rate_max))
        tilt = np.hypot(roll_d, pitch_d)
        if tilt > tp.tilt_max:
            roll_d *= tp.tilt_max / tilt
            pitch_d *= tp.tilt_max / tilt

        az = ref["az_ff"] + a[2]
        thrust = P.mass * (P.g + az) / max(np.cos(roll) * np.cos(pitch), 0.3)
        thrust = float(np.clip(thrust, 0.0, 4.0 * P.mass * P.g / 4.0 * P.s_max))

        # attitude error on SO(3)
        Rd = rot_zyx(roll_d, pitch_d, yaw_d)
        E = Rd.T @ R - R.T @ Rd
        eR = 0.5 * np.array([E[2, 1], E[0, 2], E[1, 0]])
        er = np.array([ref["euler_rate"][0], ref["euler_rate"][1], yaw_rate_d])
        w_d = euler_rate_to_body_rate(np.array([roll_d, pitch_d, yaw_d]), er)
        ew = w - R.T @ Rd @ w_d
        wn = np.array([tp.att_wn, tp.att_wn, tp.yaw_wn])
        z = np.array([tp.att_zeta, tp.att_zeta, tp.yaw_zeta])
        tau = self.I * (-wn ** 2 * eR - 2.0 * z * wn * ew) + np.cross(w, self.I * w)
        return mixer(thrust, tau, P)
