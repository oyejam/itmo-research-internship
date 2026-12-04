"""
mpc_oracle.py - Python/numpy reference ("golden model") of the MATLAB MPC-FAA
landing controller (Prochazka et al. 2024 reproduction).

This is a faithful, line-by-line port of the MATLAB sources in ../../../Semester II/src:
    initialize_paper_parameters.m   -> default_params()
    build_uav_linear_model.m        -> build_model()
    discretize_uav_model.m          -> (scipy.linalg.expm ZOH)
    build_prediction_matrices.m     -> build_prediction()
    faa_weight_matrix.m             -> faa_weight()
    gerstner_usv_motion.m           -> gerstner_usv()
    generate_usv_prediction.m       -> usv_prediction()
    create_reference_trajectory.m   -> reference_trajectory()
    uav_landing_state_machine.m     -> StateMachine
    solve_mpc_qp.m                  -> solve_full_soft_qp() (paper-faithful)
                                       solve_condensed_qp() (embedded-scale)

It serves two jobs:
  1. the REFERENCE the C++ (and later the STM32) must match, and
  2. the tool that quantifies the paper-scale vs embedded-scale QP trade-off.

The plant used by the MATLAB trial is the linear model itself
(x_{k+1} = A x_k + B u_k), so the whole closed loop is deterministic and exactly
reproducible here.
"""

from __future__ import annotations

import numpy as np
from scipy.linalg import expm

import daqp   # robust dense active-set QP solver (behaves like MATLAB quadprog)


# ----------------------------------------------------------------------------
# Parameters (from initialize_paper_parameters.m)
# ----------------------------------------------------------------------------
def default_params():
    p = {}
    sm = dict(approachAltitude=15.0, trackingAltitude=7.0, landingVelocity=1.0,
              flareVelocity=0.5, flareHeight=1.2, horizontalLandingTolerance=0.7,
              visualRange=18.0, touchdownHeight=0.10, maxTime=70.0)
    p["stateMachine"] = sm
    p["mpc"] = dict(N=20, Ts=0.1, softWeight=1e5, softWeightL2=1e-3)
    p["sim"] = dict(dt=0.1, maxSteps=int(np.ceil(sm["maxTime"] / 0.1)))

    uav = dict(mass=3.5, armLength=0.325, height=0.15, g=9.80665,
               Ixx=0.082, Iyy=0.084, Izz=0.145, kT=1.9e-5, drag=2.6e-7)
    uav["hoverOmegaSqPhysical"] = uav["mass"] * uav["g"] / (4 * uav["kT"])
    uav["hoverOmegaSq"] = 1.0
    uav["minOmegaSq"] = 0.15
    uav["maxOmegaSq"] = 2.20
    uav["maxDeltaOmegaSq"] = 0.35
    p["uav"] = uav

    p["constraints"] = dict(rollPitchMax=0.7854, xyVelocityMax=8.0,
                            zVelocityMax=4.0, eulerRateMax=2.0)

    p["weights"] = dict(
        Rdu=0.1 * np.eye(4),
        baseQDiag=np.array([30, 30, 40, 1, 1, 50, 1, 1, 3000, 1, 1, 1], float),
        faa=dict(zAlpha=10000, zBeta=20, attAlpha=50000, attBeta=10,
                 vzAlpha=3000, vzBeta=25),
        useFAA=True)

    p["usv"] = dict(
        length=5.0, width=2.5, deckLength=2.5, deckWidth=1.7, deckHeight=1.3,
        currentVelocity=np.array([0.15, -0.06, 0.0]), pathVelocity=0.0,
        initialPosition=np.array([0.0, 0.0, 0.0]), initialYaw=np.deg2rad(20),
        wave=dict(amplitude=np.array([0.50, 0.18, 0.12]),
                  period=np.array([5.0, 7.0, 3.6]),
                  direction=np.deg2rad([0, 55, 115]),
                  phase=np.array([0.0, 1.7, 4.2]),
                  steepness=np.array([0.65, 0.35, 0.25])))
    p["noise"] = dict(positionStd=0.03, attitudeStd=np.deg2rad(0.25))
    return p


# ----------------------------------------------------------------------------
# Linear model + discretization (build_uav_linear_model.m, discretize_uav_model.m)
# ----------------------------------------------------------------------------
def build_model(p):
    u = p["uav"]
    g, m, l, kT, b = u["g"], u["mass"], u["armLength"], u["kT"], u["drag"]
    Ixx, Iyy, Izz = u["Ixx"], u["Iyy"], u["Izz"]

    Ac = np.zeros((12, 12))
    Ac[0, 6] = 1; Ac[1, 7] = 1; Ac[2, 8] = 1
    Ac[3, 9] = 1; Ac[4, 10] = 1; Ac[5, 11] = 1
    Ac[6, 4] = g            # pitch -> x accel
    Ac[7, 3] = -g           # roll  -> y accel

    hp = u["hoverOmegaSqPhysical"]
    Bc = np.zeros((12, 4))
    Bc[8, :] = (kT / m) * hp
    Bc[9, :] = np.array([-kT * l / Ixx, -kT * l / Ixx, kT * l / Ixx, kT * l / Ixx]) * hp
    Bc[10, :] = np.array([-kT * l / Iyy, kT * l / Iyy, kT * l / Iyy, -kT * l / Iyy]) * hp
    Bc[11, :] = np.array([-b / Izz, b / Izz, -b / Izz, b / Izz]) * hp

    Ts = p["mpc"]["Ts"]
    M = expm(np.block([[Ac, Bc], [np.zeros((4, 16))]]) * Ts)
    A = M[:12, :12]
    B = M[:12, 12:16]

    return dict(Ac=Ac, Bc=Bc, A=A, B=B, C=np.eye(12),
                nx=12, nu=4, ny=12, hoverInput=np.ones(4))


# ----------------------------------------------------------------------------
# Prediction matrices (build_prediction_matrices.m)
# ----------------------------------------------------------------------------
def build_prediction(model, p):
    A, B, C = model["A"], model["B"], model["C"]
    nx, nu, ny = model["nx"], model["nu"], model["ny"]
    N = p["mpc"]["N"]

    Aa = np.block([[A, B], [np.zeros((nu, nx)), np.eye(nu)]])
    Ba = np.vstack([B, np.eye(nu)])
    Ca = np.hstack([C, np.zeros((ny, nu))])
    nxa = nx + nu

    PhiX = np.zeros((N * nxa, nxa))
    GammaX = np.zeros((N * nxa, N * nu))
    Aa_pow = [np.eye(nxa)]
    for i in range(1, N + 1):
        Aa_pow.append(Aa_pow[-1] @ Aa)
    for i in range(1, N + 1):
        rows = slice((i - 1) * nxa, i * nxa)
        PhiX[rows, :] = Aa_pow[i]
        for j in range(1, i + 1):
            cols = slice((j - 1) * nu, j * nu)
            GammaX[rows, cols] = Aa_pow[i - j] @ Ba

    Cbar = np.kron(np.eye(N), Ca)
    PhiY = Cbar @ PhiX
    GammaY = Cbar @ GammaX
    return dict(Aa=Aa, Ba=Ba, Ca=Ca, PhiX=PhiX, GammaX=GammaX,
                PhiY=PhiY, GammaY=GammaY, nxa=nxa)


# ----------------------------------------------------------------------------
# FAA time-varying weight (faa_weight_matrix.m)
# ----------------------------------------------------------------------------
def _state_to_phase(flight_state):
    if flight_state in ("GET_ALTITUDE", "APPROACH"):
        return "NAVIGATION"
    if flight_state in ("TRACKING", "TRACKING_STABLE"):
        return "FOLLOW"
    if flight_state in ("DESCENT", "FLARE"):
        return "LANDING"
    return "NAVIGATION"


def faa_weight(p, vertical_distance, flight_state):
    d = max(0.0, vertical_distance)
    q = p["weights"]["baseQDiag"].copy()
    faa = p["weights"]["faa"]
    phase = _state_to_phase(flight_state)

    if p["weights"]["useFAA"] and phase == "LANDING":
        q[2] = 40 + faa["zAlpha"] / np.exp(faa["zBeta"] * d)
        q[3] = 1 + faa["attAlpha"] / np.exp(faa["attBeta"] * d)
        q[4] = 1 + faa["attAlpha"] / np.exp(faa["attBeta"] * d)
        q[8] = 3000 + faa["vzAlpha"] / np.exp(faa["vzBeta"] * d)

    if phase == "NAVIGATION":
        q[[3, 4, 9, 10, 11]] = [0.5, 0.5, 0.1, 0.1, 0.2]
        q[[6, 7, 8]] = [0.1, 0.1, 0.5]
    elif phase == "FOLLOW":
        q[[6, 7]] = [60, 60]
        q[8] = 800

    if flight_state == "FLARE":
        q[5] = 100
        q[[9, 10, 11]] = [30, 30, 30]

    return np.diag(q)


# ----------------------------------------------------------------------------
# USV motion + prediction (gerstner_usv_motion.m, generate_usv_prediction.m)
# ----------------------------------------------------------------------------
def gerstner_usv(t, p, trial=1):
    w = p["usv"]["wave"]
    A = w["amplitude"]; T = w["period"]; omega = 2 * np.pi / T
    dir_ = w["direction"]; phase = w["phase"] + 0.1 * trial; q = w["steepness"]

    base = p["usv"]["initialPosition"] + p["usv"]["currentVelocity"] * t

    z = zd = xW = yW = xdW = ydW = 0.0
    roll = pitch = rolld = pitchd = 0.0
    for i in range(len(A)):
        arg = -omega[i] * t + phase[i]
        s, c = np.sin(arg), np.cos(arg)
        xW -= q[i] * np.cos(dir_[i]) * A[i] * s
        yW -= q[i] * np.sin(dir_[i]) * A[i] * s
        xdW += q[i] * np.cos(dir_[i]) * A[i] * omega[i] * c
        ydW += q[i] * np.sin(dir_[i]) * A[i] * omega[i] * c
        z += A[i] * c
        zd += A[i] * omega[i] * s
        roll += 0.18 * A[i] * np.sin(dir_[i]) * s
        pitch += 0.18 * A[i] * np.cos(dir_[i]) * s
        rolld -= 0.18 * A[i] * np.sin(dir_[i]) * omega[i] * c
        pitchd -= 0.18 * A[i] * np.cos(dir_[i]) * omega[i] * c

    yaw = p["usv"]["initialYaw"] + 0.04 * np.sin(0.22 * t)
    yawd = 0.04 * 0.22 * np.cos(0.22 * t)

    pos = np.array([base[0] + xW, base[1] + yW, p["usv"]["deckHeight"] + z])
    att = np.array([roll, pitch, yaw])
    vel = np.array([p["usv"]["currentVelocity"][0] + xdW,
                    p["usv"]["currentVelocity"][1] + ydW, zd])
    rate = np.array([rolld, pitchd, yawd])
    full = np.concatenate([pos, att, vel, rate])
    return dict(position=pos, attitude=att, velocity=vel, eulerRate=rate,
                fullState=full)


def usv_prediction(t, p, trial=1):
    N, Ts = p["mpc"]["N"], p["mpc"]["Ts"]
    return np.array([gerstner_usv(t + k * Ts, p, trial)["fullState"]
                     for k in range(1, N + 1)])


# ----------------------------------------------------------------------------
# Reference trajectory (create_reference_trajectory.m)
# ----------------------------------------------------------------------------
def reference_trajectory(x, usvPred, mode, p):
    N = p["mpc"]["N"]
    sm = p["stateMachine"]
    ref = np.zeros((N, 12))
    for k in range(N):
        usv = usvPred[k]
        r = np.zeros(12)
        if mode == "GET_ALTITUDE":
            r[0:2] = x[0:2]; r[2] = sm["approachAltitude"]
            r[5] = np.arctan2(usv[1] - x[1], usv[0] - x[0])
        elif mode == "APPROACH":
            r[0:2] = usv[0:2]; r[2] = sm["approachAltitude"]
            r[5] = np.arctan2(usv[1] - x[1], usv[0] - x[0])
        elif mode in ("TRACKING", "TRACKING_STABLE"):
            r[0:2] = usv[0:2]; r[2] = usv[2] + sm["trackingAltitude"]
            r[5] = usv[5]; r[6:9] = usv[6:9]; r[8] = 0.0
        elif mode == "DESCENT":
            desired = max(sm["flareHeight"],
                          x[2] - usv[2] - sm["landingVelocity"] * (k + 1) * p["mpc"]["Ts"])
            r[0:2] = usv[0:2]; r[2] = usv[2] + desired
            r[5] = usv[5]; r[6:8] = usv[6:8]
            r[8] = usv[8] - sm["landingVelocity"]
        elif mode == "FLARE":
            desired = max(0.02,
                          x[2] - usv[2] - sm["flareVelocity"] * (k + 1) * p["mpc"]["Ts"])
            r[0:3] = [usv[0], usv[1], usv[2] + desired]
            r[3:6] = usv[3:6]; r[6:9] = usv[6:9]
            r[8] = usv[8] - sm["flareVelocity"]; r[9:12] = usv[9:12]
        else:
            r = x.copy()
        ref[k] = r
    return ref


# ----------------------------------------------------------------------------
# State machine (uav_landing_state_machine.m)
# ----------------------------------------------------------------------------
class StateMachine:
    def __init__(self, p):
        self.p = p
        self.mode = "GET_ALTITUDE"
        self.touchdown = False
        self.stableSince = None

    def update(self, t, x, usv):
        sm = self.p["stateMachine"]
        rel = x[0:3] - usv["position"]
        horiz = np.linalg.norm(rel[0:2])
        deck = x[2] - usv["position"][2]
        m = self.mode
        if m == "GET_ALTITUDE":
            if abs(x[2] - sm["approachAltitude"]) < 0.6:
                self.mode = "APPROACH"
        elif m == "APPROACH":
            if horiz < sm["visualRange"]:
                self.mode = "TRACKING"
        elif m == "TRACKING":
            if horiz < 1.2 and abs(deck - sm["trackingAltitude"]) < 0.8:
                self.mode = "TRACKING_STABLE"; self.stableSince = t
        elif m == "TRACKING_STABLE":
            if horiz < sm["horizontalLandingTolerance"] and (t - self.stableSince) > 1.0:
                self.mode = "DESCENT"
        elif m == "DESCENT":
            if horiz > 2.0:
                self.mode = "TRACKING"
            elif deck < sm["flareHeight"]:
                self.mode = "FLARE"
        elif m == "FLARE":
            if deck < sm["touchdownHeight"] and abs(x[8] - usv["velocity"][2]) < 1.2:
                self.mode = "LANDED"; self.touchdown = True
        return self.mode


# ----------------------------------------------------------------------------
# State bounds (solve_mpc_qp.m: state_bounds)
# ----------------------------------------------------------------------------
def state_bounds(p):
    xmin = -np.inf * np.ones(12); xmax = np.inf * np.ones(12)
    c = p["constraints"]
    xmin[2] = -0.2; xmax[2] = 25.0
    xmin[3:5] = -c["rollPitchMax"]; xmax[3:5] = c["rollPitchMax"]
    xmin[6:8] = -c["xyVelocityMax"]; xmax[6:8] = c["xyVelocityMax"]
    xmin[8] = -c["zVelocityMax"]; xmax[8] = c["zVelocityMax"]
    xmin[9:12] = -c["eulerRateMax"]; xmax[9:12] = c["eulerRateMax"]
    return xmin, xmax


# ----------------------------------------------------------------------------
# QP builders
# ----------------------------------------------------------------------------
def _qp_cost(p, pred, x, uPrev, ref, mode, deckDistance):
    """Return (H, f) of the *unconstrained* condensed cost in dU (N*nu)."""
    N, nx, nu = p["mpc"]["N"], 12, 4
    xa0 = np.concatenate([x, uPrev])
    Q = faa_weight(p, deckDistance, mode)
    Qbar = np.kron(np.eye(N), Q)
    Rbar = np.kron(np.eye(N), p["weights"]["Rdu"])
    r = ref.reshape(N * nx)                       # row-major, matches MATLAB reshape'
    GY, PY = pred["GammaY"], pred["PhiY"]
    H = GY.T @ Qbar @ GY + Rbar
    H = 0.5 * (H + H.T) + 1e-8 * np.eye(H.shape[0])
    f = GY.T @ Qbar @ (PY @ xa0 - r)
    return H, f, Q


def _input_dev_rows(p, pred):
    """Mu, and the constant part selectors for input-deviation constraints."""
    N, nx, nu, nxa = p["mpc"]["N"], 12, 4, pred["nxa"]
    Su = np.zeros((N * nu, N * nxa))
    for k in range(N):
        Su[k * nu:(k + 1) * nu, k * nxa + nx:k * nxa + nx + nu] = np.eye(nu)
    Mu = Su @ pred["GammaX"]
    return Su, Mu


def solve_full_soft_qp(p, pred, x, uPrev, ref, mode, deckDistance):
    """Paper-faithful QP: input-increment + soft state constraints (slacks).

    This mirrors solve_mpc_qp.m exactly (z = [dU; slack]). Returns du0 (nu,).
    """
    N, nx, nu, nxa = p["mpc"]["N"], 12, 4, pred["nxa"]
    H, f, _ = _qp_cost(p, pred, x, uPrev, ref, mode, deckDistance)

    ndu, ns = N * nu, N * nx
    duMax = p["uav"]["maxDeltaOmegaSq"] * np.ones(ndu)
    xmin, xmax = state_bounds(p)
    uDevMin = (p["uav"]["minOmegaSq"] - p["uav"]["hoverOmegaSq"]) * np.ones(nu)
    uDevMax = (p["uav"]["maxOmegaSq"] - p["uav"]["hoverOmegaSq"]) * np.ones(nu)

    # Sx, Su selectors
    Sx = np.zeros((N * nx, N * nxa)); Su = np.zeros((N * nu, N * nxa))
    for k in range(N):
        Sx[k * nx:(k + 1) * nx, k * nxa:k * nxa + nx] = np.eye(nx)
        Su[k * nu:(k + 1) * nu, k * nxa + nx:k * nxa + nx + nu] = np.eye(nu)
    xa0 = np.concatenate([x, uPrev])
    Mx = Sx @ pred["GammaX"]; bx = Sx @ pred["PhiX"] @ xa0
    Mu = Su @ pred["GammaX"]; bu = Su @ pred["PhiX"] @ xa0

    Hs = np.block([[H, np.zeros((ndu, ns))],
                   [np.zeros((ns, ndu)), p["mpc"]["softWeightL2"] * np.eye(ns)]])
    fs = np.concatenate([f, p["mpc"]["softWeight"] * np.ones(ns)])

    Z = np.zeros((ndu, ns))
    Aineq = np.block([
        [np.eye(ndu), Z],
        [-np.eye(ndu), Z],
        [Mu, Z],
        [-Mu, Z],
        [Mx, -np.eye(ns)],
        [-Mx, -np.eye(ns)],
        [np.zeros((ns, ndu)), -np.eye(ns)],
    ])
    bineq = np.concatenate([
        duMax, duMax,
        np.tile(uDevMax, N) - bu,
        -np.tile(uDevMin, N) + bu,
        np.tile(xmax, N) - bx,
        -np.tile(xmin, N) + bx,
        np.zeros(ns),
    ])
    z = _qp_solve(Hs, fs, Aineq, bineq)
    return z[:nu]


def active_set_box(H, f, lo, hi, max_iter=None):
    """Primal active-set solver for  min 0.5 z'Hz + f'z  s.t. lo <= z <= hi.

    H must be symmetric positive-definite (guaranteed here by Rdu*I). This is the
    SAME algorithm implemented in C++ (cpp/src/mpc.cpp) so the embedded code and
    the oracle agree by construction. Converges in a handful of iterations.
    """
    n = len(f)
    if max_iter is None:
        max_iter = 4 * n + 20
    z = np.zeros(n)
    Wlo = np.zeros(n, bool)
    Whi = np.zeros(n, bool)
    for _ in range(max_iter):
        free = np.where(~(Wlo | Whi))[0]
        g = H @ z + f
        pstep = np.zeros(n)
        if free.size:
            pstep[free] = np.linalg.solve(H[np.ix_(free, free)], -g[free])
        # ratio test: largest alpha in (0,1] keeping free vars in the box
        alpha, hitj, hb = 1.0, None, None
        for j in free:
            if pstep[j] > 1e-14:
                a = (hi - z[j]) / pstep[j]
                if a < alpha:
                    alpha, hitj, hb = a, j, "hi"
            elif pstep[j] < -1e-14:
                a = (lo - z[j]) / pstep[j]
                if a < alpha:
                    alpha, hitj, hb = a, j, "lo"
        if hitj is not None and alpha < 1.0 - 1e-12:
            z = z + alpha * pstep            # blocked by a bound -> add it
            if hb == "hi":
                z[hitj] = hi; Whi[hitj] = True
            else:
                z[hitj] = lo; Wlo[hitj] = True
            continue
        # full step -> at the free-subspace minimum; check KKT and release worst
        z = z + pstep
        g = H @ z + f
        best, rel, kind = 1e-7, None, None
        for j in np.where(Wlo)[0]:
            if g[j] < -best:
                best, rel, kind = -g[j], j, "lo"
        for j in np.where(Whi)[0]:
            if g[j] > best:
                best, rel, kind = g[j], j, "hi"
        if rel is None:
            break
        if kind == "lo":
            Wlo[rel] = False
        else:
            Whi[rel] = False
    return z


def solve_condensed_daqp(p, pred, x, uPrev, ref, mode, deckDistance):
    """Accurate reference for the condensed box-QP (daqp). Cross-check only."""
    N, nu = p["mpc"]["N"], 4
    H, f, _ = _qp_cost(p, pred, x, uPrev, ref, mode, deckDistance)
    ndu = N * nu
    duMax = p["uav"]["maxDeltaOmegaSq"] * np.ones(ndu)
    Aineq = np.vstack([np.eye(ndu), -np.eye(ndu)])
    bineq = np.concatenate([duMax, duMax])
    return _qp_solve(H, f, Aineq, bineq)[:nu]


def solve_condensed_qp(p, pred, x, uPrev, ref, mode, deckDistance):
    """Embedded-scale QP: condensed input-increment with a pure SLEW BOX only.

    Decision vector = dU (N*nu). State limits are represented through the FAA
    cost weighting; the input MAGNITUDE limit is enforced by clamping the
    applied input after the solve (simulate()/hardware do this), NOT as a
    coupled horizon constraint. That keeps the QP a pure box-constrained problem
    -> exact, matrix-free projection on the STM32 (FISTA converges reliably),
    while giving practically the same first move du0 as the fully-constrained
    version. Returns du0 (nu,).
    """
    nu = 4
    H, f, _ = _qp_cost(p, pred, x, uPrev, ref, mode, deckDistance)
    duMax = p["uav"]["maxDeltaOmegaSq"]
    z = active_set_box(H, f, -duMax, duMax)
    return z[:nu]


def _qp_solve(H, f, Aineq, bineq):
    """Solve  min 0.5 z'Hz + f'z  s.t. Aineq z <= bineq  with daqp.

    daqp is a dense active-set solver (like MATLAB's quadprog), robust on the
    ill-conditioned soft-constraint penalties this problem uses. daqp form is
    blower <= A z <= bupper; we set blower = -inf and bupper = bineq.
    """
    Hs = np.ascontiguousarray(0.5 * (H + H.T) + 1e-8 * np.eye(H.shape[0]))
    fs = np.ascontiguousarray(f, dtype=np.float64)
    A = np.ascontiguousarray(Aineq, dtype=np.float64)
    bupper = np.ascontiguousarray(bineq, dtype=np.float64)
    blower = -1e30 * np.ones_like(bupper)
    sense = np.zeros(A.shape[0], dtype=np.int32)
    z, fval, exitflag, info = daqp.solve(Hs, fs, A, bupper, blower, sense)
    if exitflag != 1:                       # 1 = optimal
        return np.zeros(H.shape[0])
    return np.asarray(z)


# ----------------------------------------------------------------------------
# Closed-loop simulation (simulate_landing_trial.m)
# ----------------------------------------------------------------------------
def simulate(p, model, pred, x0, trial=1, solver="full", max_steps=None):
    """Closed-loop MPC-FAA landing. solver in {'full','condensed'}."""
    nu = 4
    hover = model["hoverInput"]
    uPrev = np.zeros(nu)
    x = x0.copy()
    sm = StateMachine(p)
    solve = solve_full_soft_qp if solver == "full" else solve_condensed_qp

    umin = (p["uav"]["minOmegaSq"] - p["uav"]["hoverOmegaSq"]) * np.ones(nu)
    umax = (p["uav"]["maxOmegaSq"] - p["uav"]["hoverOmegaSq"]) * np.ones(nu)

    max_steps = max_steps or p["sim"]["maxSteps"]
    log = {k: [] for k in ("t", "x", "u", "usv", "mode", "deckDistance")}

    for step in range(max_steps):
        t = step * p["sim"]["dt"]
        usvNow = gerstner_usv(t, p, trial)
        mode = sm.update(t, x, usvNow)
        deck = x[2] - usvNow["position"][2]

        log["t"].append(t); log["x"].append(x.copy())
        log["u"].append((uPrev + hover).copy())
        log["usv"].append(usvNow["fullState"].copy())
        log["mode"].append(mode); log["deckDistance"].append(deck)

        if mode == "LANDED":
            break

        usvPred = usv_prediction(t, p, trial)
        ref = reference_trajectory(x, usvPred, mode, p)
        du = solve(p, pred, x, uPrev, ref, mode, deck)
        uPrev = np.clip(uPrev + du, umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi

    for k in log:
        log[k] = np.array(log[k]) if k != "mode" else log[k]
    return log


def touchdown_metrics(log):
    x = log["x"][-1]; usv = log["usv"][-1]
    def wrap(a): return (a + np.pi) % (2 * np.pi) - np.pi
    return dict(
        positionDeviation=float(np.linalg.norm(x[0:2] - usv[0:2])),
        horizontalVelocityDeviation=float(np.linalg.norm(x[6:8] - usv[6:8])),
        verticalVelocity=float(x[8] - usv[8]),
        rollDeviation=float(wrap(x[3] - usv[3])),
        pitchDeviation=float(wrap(x[4] - usv[4])),
        yawDeviation=float(wrap(x[5] - usv[5])),
        touchdownTime=float(log["t"][-1]),
        landed=(log["mode"][-1] == "LANDED"))
