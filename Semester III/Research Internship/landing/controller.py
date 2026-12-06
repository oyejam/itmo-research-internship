"""
controller.py - the MPC-FAA landing controller of the reproduced paper
(Prochazka et al. 2024), written as a self-contained module.

It follows the Semester II MATLAB code and the Python oracle of the Tech
Project (`oracle/mpc_oracle.py`); tests/test_controller.py checks that the
commands agree with that oracle on the same inputs.

The controller is a trajectory generator. Each step it

  1. builds the reference over the horizon from the predicted deck states and
     the flight mode (state machine),
  2. weights the states with the time-varying FAA matrix (Forcing Attitude
     Alignment: roll, pitch, height and vertical speed weights grow
     exponentially as the vertical distance to the deck goes to zero),
  3. solves the quadratic programme in the input increments, with the state
     limits as soft constraints, and
  4. returns the first input increment and the predicted state trajectory.
"""

from __future__ import annotations

import copy

import daqp
import numpy as np

from .uav import UavParams, linear_model

STATE_NAMES = ["x", "y", "z", "roll", "pitch", "yaw", "vx", "vy", "vz",
               "roll_rate", "pitch_rate", "yaw_rate"]


def default_params():
    p = {}
    p["stateMachine"] = dict(approachAltitude=15.0, trackingAltitude=7.0,
                             landingVelocity=1.0, flareVelocity=0.5, flareHeight=1.2,
                             horizontalLandingTolerance=0.7, visualRange=18.0,
                             touchdownHeight=0.10, maxTime=70.0)
    p["mpc"] = dict(N=20, Ts=0.1, softWeight=1e5, softWeightL2=1e-3)
    p["uav"] = UavParams()
    p["constraints"] = dict(rollPitchMax=0.7854, xyVelocityMax=8.0,
                            zVelocityMax=4.0, eulerRateMax=2.0)
    p["weights"] = dict(
        Rdu=0.1 * np.eye(4),
        baseQDiag=np.array([30, 30, 40, 1, 1, 50, 1, 1, 3000, 1, 1, 1], float),
        faa=dict(zAlpha=10000, zBeta=20, attAlpha=50000, attBeta=10,
                 vzAlpha=3000, vzBeta=25),
        useFAA=True)
    return p


# ----------------------------------------------------------------------------
# FAA weights and reference
# ----------------------------------------------------------------------------
def _phase(mode):
    if mode in ("GET_ALTITUDE", "APPROACH"):
        return "NAVIGATION"
    if mode in ("TRACKING", "TRACKING_STABLE"):
        return "FOLLOW"
    if mode in ("DESCENT", "FLARE"):
        return "LANDING"
    return "NAVIGATION"


def faa_weights(p, vertical_distance, mode):
    """Diagonal of the state weight matrix Q (12 values)."""
    d = max(0.0, vertical_distance)
    q = p["weights"]["baseQDiag"].copy()
    f = p["weights"]["faa"]
    phase = _phase(mode)
    if p["weights"]["useFAA"] and phase == "LANDING":
        q[2] = 40 + f["zAlpha"] / np.exp(f["zBeta"] * d)
        q[3] = 1 + f["attAlpha"] / np.exp(f["attBeta"] * d)
        q[4] = 1 + f["attAlpha"] / np.exp(f["attBeta"] * d)
        q[8] = 3000 + f["vzAlpha"] / np.exp(f["vzBeta"] * d)
    if phase == "NAVIGATION":
        q[[3, 4, 9, 10, 11]] = [0.5, 0.5, 0.1, 0.1, 0.2]
        q[[6, 7, 8]] = [0.1, 0.1, 0.5]
    elif phase == "FOLLOW":
        q[[6, 7]] = [60, 60]
        q[8] = 800
    if mode == "FLARE":
        q[5] = 100
        q[[9, 10, 11]] = [30, 30, 30]
    return q


def reference_trajectory(x, deck_pred, mode, p):
    """Reference states over the horizon, shape (N, 12). deck_pred is (N, 12)."""
    N, Ts = p["mpc"]["N"], p["mpc"]["Ts"]
    sm = p["stateMachine"]
    ref = np.zeros((N, 12))
    for k in range(N):
        u = deck_pred[k]
        r = np.zeros(12)
        if mode == "GET_ALTITUDE":
            r[0:2] = x[0:2]
            r[2] = sm["approachAltitude"]
            r[5] = np.arctan2(u[1] - x[1], u[0] - x[0])
        elif mode == "APPROACH":
            r[0:2] = u[0:2]
            r[2] = sm["approachAltitude"]
            r[5] = np.arctan2(u[1] - x[1], u[0] - x[0])
        elif mode in ("TRACKING", "TRACKING_STABLE"):
            r[0:2] = u[0:2]
            r[2] = u[2] + sm["trackingAltitude"]
            r[5] = u[5]
            r[6:9] = u[6:9]
            r[8] = 0.0
        elif mode == "DESCENT":
            desired = max(sm["flareHeight"], x[2] - u[2] - sm["landingVelocity"] * (k + 1) * Ts)
            r[0:2] = u[0:2]
            r[2] = u[2] + desired
            r[5] = u[5]
            r[6:8] = u[6:8]
            r[8] = u[8] - sm["landingVelocity"]
        elif mode == "FLARE":
            desired = max(0.02, x[2] - u[2] - sm["flareVelocity"] * (k + 1) * Ts)
            r[0:3] = [u[0], u[1], u[2] + desired]
            r[3:6] = u[3:6]
            r[6:9] = u[6:9]
            r[8] = u[8] - sm["flareVelocity"]
            r[9:12] = u[9:12]
        else:
            r = x.copy()
        ref[k] = r
    return ref


class StateMachine:
    """GET_ALTITUDE, APPROACH, TRACKING, TRACKING_STABLE, DESCENT, FLARE, LANDED."""

    def __init__(self, p):
        self.p = p
        self.mode = "GET_ALTITUDE"
        self.stable_since = None

    def update(self, t, x, deck):
        """x: UAV 12-state, deck: deck 12-state at the same time."""
        sm = self.p["stateMachine"]
        rel = x[0:3] - deck[0:3]
        horiz = np.linalg.norm(rel[0:2])
        height = x[2] - deck[2]
        m = self.mode
        if m == "GET_ALTITUDE":
            if abs(x[2] - sm["approachAltitude"]) < 0.6:
                self.mode = "APPROACH"
        elif m == "APPROACH":
            if horiz < sm["visualRange"]:
                self.mode = "TRACKING"
        elif m == "TRACKING":
            if horiz < 1.2 and abs(height - sm["trackingAltitude"]) < 0.8:
                self.mode = "TRACKING_STABLE"
                self.stable_since = t
        elif m == "TRACKING_STABLE":
            if horiz < sm["horizontalLandingTolerance"] and (t - self.stable_since) > 1.0:
                self.mode = "DESCENT"
        elif m == "DESCENT":
            if horiz > 2.0:
                self.mode = "TRACKING"
            elif height < sm["flareHeight"]:
                self.mode = "FLARE"
        elif m == "FLARE":
            if height < sm["touchdownHeight"] and abs(x[8] - deck[8]) < 1.2:
                self.mode = "LANDED"
        return self.mode


# ----------------------------------------------------------------------------
# prediction and QP
# ----------------------------------------------------------------------------
class Mpc:
    """MPC-FAA solver. `form` selects the optimisation problem:

    "soft"      paper formulation: input increments with limits on the input
                increments and the input value, state limits as soft constraints
    "box"       increments in a box only (no state limits): the fast variant of
                the Tech Project, for tests and quick runs
    """

    def __init__(self, p=None, form="soft"):
        self.p = copy.deepcopy(p) if p is not None else default_params()
        self.form = form
        p = self.p
        self.N, self.Ts = p["mpc"]["N"], p["mpc"]["Ts"]
        self.nx, self.nu = 12, 4
        Ac, Bc, A, B = linear_model(p["uav"], self.Ts)
        self.A, self.B = A, B
        self._build_prediction()
        self._build_constraint_matrices()

    # --- prediction matrices (stacked states [x; u_prev], horizon N) -----
    def _build_prediction(self):
        N, nx, nu = self.N, self.nx, self.nu
        A, B = self.A, self.B
        nxa = nx + nu
        Aa = np.block([[A, B], [np.zeros((nu, nx)), np.eye(nu)]])
        Ba = np.vstack([B, np.eye(nu)])
        pw = [np.eye(nxa)]
        for _ in range(N):
            pw.append(pw[-1] @ Aa)
        PhiX = np.zeros((N * nxa, nxa))
        GamX = np.zeros((N * nxa, N * nu))
        for i in range(1, N + 1):
            PhiX[(i - 1) * nxa:i * nxa, :] = pw[i]
            for j in range(1, i + 1):
                GamX[(i - 1) * nxa:i * nxa, (j - 1) * nu:j * nu] = pw[i - j] @ Ba
        self.nxa, self.PhiX, self.GamX = nxa, PhiX, GamX
        # rows that hold the plant states (first nx of each block of nxa) and the inputs
        sx = np.concatenate([np.arange(k * nxa, k * nxa + nx) for k in range(N)])
        su = np.concatenate([np.arange(k * nxa + nx, (k + 1) * nxa) for k in range(N)])
        self.GamY, self.PhiY = GamX[sx], PhiX[sx]           # states
        self.GamU, self.PhiU = GamX[su], PhiX[su]           # inputs (deviation from hover)

    def _build_constraint_matrices(self):
        p, N, nx, nu = self.p, self.N, self.nx, self.nu
        c = p["constraints"]
        xmin = -np.inf * np.ones(nx)
        xmax = np.inf * np.ones(nx)
        xmin[2], xmax[2] = -0.2, 25.0
        xmin[3:5], xmax[3:5] = -c["rollPitchMax"], c["rollPitchMax"]
        xmin[6:8], xmax[6:8] = -c["xyVelocityMax"], c["xyVelocityMax"]
        xmin[8], xmax[8] = -c["zVelocityMax"], c["zVelocityMax"]
        xmin[9:12], xmax[9:12] = -c["eulerRateMax"], c["eulerRateMax"]
        self.xmin, self.xmax = xmin, xmax
        self.bounded = np.where(np.isfinite(xmax))[0]       # states that have limits
        rows = np.concatenate([k * nx + self.bounded for k in range(N)])
        self.rows = rows
        self.Mx, self.Px = self.GamY[rows], self.PhiY[rows]
        u = p["uav"]
        self.dumax = u.du_max
        self.umin, self.umax = u.s_min - 1.0, u.s_max - 1.0

    # --- QP ---------------------------------------------------------------
    def cost(self, x, uprev, ref, mode, deck_distance):
        """Hessian and gradient of the cost in the input increments."""
        N, nx = self.N, self.nx
        q = faa_weights(self.p, deck_distance, mode)
        qb = np.tile(q, N)
        xa0 = np.concatenate([x, uprev])
        r = ref.reshape(N * nx)
        H = self.GamY.T @ (qb[:, None] * self.GamY) + np.kron(np.eye(N), self.p["weights"]["Rdu"])
        H = 0.5 * (H + H.T) + 1e-8 * np.eye(H.shape[0])
        f = self.GamY.T @ (qb * (self.PhiY @ xa0 - r))
        return H, f

    def solve(self, x, uprev, ref, mode, deck_distance):
        """Returns the full increment sequence dU (N*nu)."""
        H, f = self.cost(x, uprev, ref, mode, deck_distance)
        if self.form == "box":
            return _active_set_box(H, f, -self.dumax, self.dumax)
        return self._solve_soft(H, f, x, uprev)

    def _solve_soft(self, H, f, x, uprev):
        N, nx, nu = self.N, self.nx, self.nu
        ndu = N * nu
        ns = len(self.rows)
        xa0 = np.concatenate([x, uprev])
        bu = self.PhiU @ xa0
        bx = self.Px @ xa0
        xmax = np.tile(self.xmax[self.bounded], N)
        xmin = np.tile(self.xmin[self.bounded], N)
        l2 = self.p["mpc"]["softWeightL2"]
        Hs = np.block([[H, np.zeros((ndu, ns))], [np.zeros((ns, ndu)), l2 * np.eye(ns)]])
        fs = np.concatenate([f, self.p["mpc"]["softWeight"] * np.ones(ns)])
        Z = np.zeros((ndu, ns))
        A = np.block([[self.GamU, Z],
                      [-self.GamU, Z],
                      [self.Mx, -np.eye(ns)],
                      [-self.Mx, -np.eye(ns)]])
        up = np.concatenate([np.tile([self.umax] * nu, N) - bu,
                             -np.tile([self.umin] * nu, N) + bu,
                             xmax - bx, -xmin + bx])
        n = ndu + ns
        # simple bounds first: |du| <= dumax, slack >= 0
        b_up = np.concatenate([np.full(ndu, self.dumax), np.full(ns, 1e30), up])
        b_lo = np.concatenate([np.full(ndu, -self.dumax), np.zeros(ns), np.full(len(up), -1e30)])
        sense = np.zeros(len(b_up), dtype=np.int32)
        z, _, flag, _ = daqp.solve(np.ascontiguousarray(0.5 * (Hs + Hs.T) + 1e-8 * np.eye(n)),
                                   np.ascontiguousarray(fs), np.ascontiguousarray(A),
                                   np.ascontiguousarray(b_up), np.ascontiguousarray(b_lo), sense)
        if flag != 1:
            return np.zeros(ndu)
        return np.asarray(z)[:ndu]

    # --- trajectory implied by a solution ---------------------------------
    def trajectory(self, x, uprev, dU):
        """Predicted states (N, 12) and inputs (N, 4) for the increments dU."""
        xa0 = np.concatenate([x, uprev])
        ya = self.PhiX @ xa0 + self.GamX @ dU
        ya = ya.reshape(self.N, self.nxa)
        return ya[:, :self.nx], ya[:, self.nx:]


def _active_set_box(H, f, lo, hi, max_iter=None):
    """Primal active-set method for min 0.5 z'Hz + f'z, lo <= z <= hi."""
    n = len(f)
    max_iter = max_iter or 4 * n + 20
    z = np.zeros(n)
    wlo = np.zeros(n, bool)
    whi = np.zeros(n, bool)
    for _ in range(max_iter):
        free = np.where(~(wlo | whi))[0]
        g = H @ z + f
        step = np.zeros(n)
        if free.size:
            step[free] = np.linalg.solve(H[np.ix_(free, free)], -g[free])
        alpha, hit, side = 1.0, None, None
        for j in free:
            if step[j] > 1e-14:
                a = (hi - z[j]) / step[j]
                if a < alpha:
                    alpha, hit, side = a, j, "hi"
            elif step[j] < -1e-14:
                a = (lo - z[j]) / step[j]
                if a < alpha:
                    alpha, hit, side = a, j, "lo"
        if hit is not None and alpha < 1.0 - 1e-12:
            z = z + alpha * step
            if side == "hi":
                z[hit], whi[hit] = hi, True
            else:
                z[hit], wlo[hit] = lo, True
            continue
        z = z + step
        g = H @ z + f
        best, rel, kind = 1e-7, None, None
        for j in np.where(wlo)[0]:
            if g[j] < -best:
                best, rel, kind = -g[j], j, "lo"
        for j in np.where(whi)[0]:
            if g[j] > best:
                best, rel, kind = g[j], j, "hi"
        if rel is None:
            break
        if kind == "lo":
            wlo[rel] = False
        else:
            whi[rel] = False
    return z
