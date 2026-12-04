"""ctypes access to the compiled MPC solvers (baseline and structured, 32/64 bit)."""
import ctypes
import os
import shutil
import tempfile
import uuid

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.environ.get("MPC_BUILD_DIR") or os.path.join(HERE, "..", "cpp", "build")   # MPC_BUILD_DIR: other build of the solver

N = 14
NDU = N * 4
NREF = N * 12
NROW = N * 8
NFEAT = NDU + NROW + 5
DU_MAX = 0.35
MODE_CODE = {"GET_ALTITUDE": 0, "APPROACH": 1, "TRACKING": 2,
             "TRACKING_STABLE": 3, "DESCENT": 4, "FLARE": 5, "LANDED": 6}
WS_PREV, WS_SHIFT, WS_COLD, WS_EXT, WS_HYBRID, WS_BEST, WS_FLAGS = 0, 1, 2, 3, 4, 5, 6
STAT_NAMES = ("mac", "div", "sqrt", "iters", "refactor", "append", "delete", "fail")

_fp = ctypes.POINTER(ctypes.c_float)


def _dll_path(stem):
    for ext in (".dll", ".so", ".dylib"):
        for pre in ("", "lib"):
            cand = os.path.join(BUILD, pre + stem + ext)
            if os.path.exists(cand):
                return cand
    raise FileNotFoundError("build the C++ first (cmake --build cpp/build): " + stem)


def _ptr(a):
    return a.ctypes.data_as(_fp)


class Baseline:
    """The original solver (mpc.cpp): forms H from GammaY at every step."""
    name = "baseline"

    def __init__(self):
        L = ctypes.CDLL(_dll_path("mpc"))
        L.mpc_condensed_step.restype = ctypes.c_int
        L.mpc_condensed_step.argtypes = [_fp, _fp, _fp, ctypes.c_int, ctypes.c_float,
                                         _fp, ctypes.c_int]
        L.mpc_get_ops.argtypes = [ctypes.POINTER(ctypes.c_long)]
        self.L = L
        self.reset()

    def reset(self):
        self.L.mpc_reset()
        self.L.mpc_clear_ops()

    def step(self, x, uPrev, ref, mode, dd, maxIter=600):
        xf = np.ascontiguousarray(x, np.float32)
        uf = np.ascontiguousarray(uPrev, np.float32)
        rf = np.ascontiguousarray(ref, np.float32)
        du = np.zeros(4, np.float32)
        it = self.L.mpc_condensed_step(_ptr(xf), _ptr(uf), _ptr(rf), MODE_CODE[mode],
                                       ctypes.c_float(dd), _ptr(du), maxIter)
        self.last_iters = it
        return du.astype(float)

    def stats(self):
        s = (ctypes.c_long * 3)()
        self.L.mpc_get_ops(s)
        out = np.zeros(8, np.int64)
        out[0:3] = list(s)
        return out


class Fast:
    """The structured solver (mpc_fast.cpp) in 64 or 32 bit arithmetic."""

    def __init__(self, bits=64, ws=WS_PREV, scale=1.0, cache=1, snap=0.97, rho=0.0, margin=1.0, outer=12,
                 private_copy=False, pdas_after=-1, pdas_passes=8, best_tau=0.0):
        self.name = f"fast{bits}"
        path = _dll_path(f"mpcf{bits}")
        if private_copy:        # separate image, so two solvers can coexist in one process
            tmp = os.path.join(tempfile.gettempdir(), f"mpcf{bits}_{uuid.uuid4().hex}.dll")
            shutil.copyfile(path, tmp)
            path = tmp
        L = ctypes.CDLL(path)
        L.mpcf_prepare.argtypes = [_fp, _fp, _fp, ctypes.c_int, ctypes.c_float]
        L.mpcf_solve.restype = ctypes.c_int
        L.mpcf_solve.argtypes = [_fp, ctypes.c_int]
        L.mpcf_get_features.argtypes = [_fp]
        L.mpcf_get_shifted.argtypes = [_fp]
        L.mpcf_last_choice.restype = ctypes.c_int
        L.mpcf_step.restype = ctypes.c_int
        L.mpcf_step.argtypes = [_fp, _fp, _fp, ctypes.c_int, ctypes.c_float, _fp, ctypes.c_int]
        L.mpcf_configure.argtypes = [ctypes.c_int, ctypes.c_float, ctypes.c_int, ctypes.c_float]
        L.mpcf_configure_constraints.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_int]
        L.mpcf_configure_pdas.argtypes = [ctypes.c_int, ctypes.c_int]
        L.mpcf_configure_best.argtypes = [ctypes.c_float]
        L.mpcf_set_z0.argtypes = [_fp]
        L.mpcf_set_flags.argtypes = [ctypes.POINTER(ctypes.c_byte)]
        L.mpcf_get_f.argtypes = [_fp]
        L.mpcf_get_z.argtypes = [_fp]
        L.mpcf_get_stats.argtypes = [ctypes.POINTER(ctypes.c_long)]
        self.L = L
        self.cfg = (ws, scale, cache, snap)
        self.ccfg = (rho, margin, outer)
        self.pcfg = (pdas_after, pdas_passes)
        self.best_tau = best_tau
        self.reset()

    def reset(self):
        self.L.mpcf_reset()
        self.L.mpcf_configure(*self.cfg)
        self.L.mpcf_configure_constraints(*self.ccfg)
        self.L.mpcf_configure_pdas(*self.pcfg)
        self.L.mpcf_configure_best(self.best_tau)

    def set_z0(self, z0):
        a = np.ascontiguousarray(z0, np.float32)
        self.L.mpcf_set_z0(_ptr(a))

    def step(self, x, uPrev, ref, mode, dd, maxIter=0):
        xf = np.ascontiguousarray(x, np.float32)
        uf = np.ascontiguousarray(uPrev, np.float32)
        rf = np.ascontiguousarray(ref, np.float32)
        du = np.zeros(4, np.float32)
        it = self.L.mpcf_step(_ptr(xf), _ptr(uf), _ptr(rf), MODE_CODE[mode],
                              ctypes.c_float(dd), _ptr(du), maxIter)
        self.last_iters = it
        return du.astype(float)

    def set_flags(self, flags):
        a = np.ascontiguousarray(flags, np.int8)
        self.L.mpcf_set_flags(a.ctypes.data_as(ctypes.POINTER(ctypes.c_byte)))

    def prepare(self, x, uPrev, ref, mode, dd):
        self._xf = np.ascontiguousarray(x, np.float32)
        self._uf = np.ascontiguousarray(uPrev, np.float32)
        self._rf = np.ascontiguousarray(ref, np.float32)
        self.L.mpcf_prepare(_ptr(self._xf), _ptr(self._uf), _ptr(self._rf), MODE_CODE[mode], ctypes.c_float(dd))

    def features(self):
        a = np.zeros(NFEAT, np.float32)
        self.L.mpcf_get_features(_ptr(a))
        return a

    def shifted(self):
        a = np.zeros(NDU, np.float32)
        self.L.mpcf_get_shifted(_ptr(a))
        return a

    def solve(self, maxIter=0):
        du = np.zeros(4, np.float32)
        it = self.L.mpcf_solve(_ptr(du), maxIter)
        self.last_iters = it
        return du.astype(float)

    def get_f(self):
        a = np.zeros(NDU, np.float32); self.L.mpcf_get_f(_ptr(a)); return a

    def get_z(self):
        a = np.zeros(NDU, np.float32); self.L.mpcf_get_z(_ptr(a)); return a

    def stats(self):
        s = (ctypes.c_long * 8)()
        self.L.mpcf_get_stats(s)
        return np.array(list(s), np.int64)
