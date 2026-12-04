"""
test_net_equiv.py - the C++ network inference must reproduce the numpy one.

Builds a host library of the solver with -DMPCF_NET and the exported weights, flies
one landing with the numpy network in the loop, and at every step compares the C++
prediction of the warm start with the numpy prediction.

Usage:  python tests/test_net_equiv.py ml/runs/r3/net_64x2.npz
"""
import ctypes
import os
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "oracle"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "ml"))
import mpc_oracle as O
import fastlib as F
import netlib

GXX = os.environ.get("GXX", "g++")


def build(npz):
    work = tempfile.mkdtemp(prefix="netequiv_")
    hdr = os.path.join(work, "mpc_net.h")
    subprocess.run([sys.executable, os.path.join(ROOT, "ml", "export_net.py"), npz, hdr], check=True,
                   capture_output=True)
    dll = os.path.join(work, "mpcf_net.dll")
    subprocess.run([GXX, "-O2", "-shared", "-static", "-std=c++11", "-DMPC_REAL=double", "-DMPCF_NET",
                    "-I", work, "-I", os.path.join(ROOT, "cpp", "include"),
                    os.path.join(ROOT, "cpp", "src", "mpc_fast.cpp"), "-o", dll], check=True)
    return dll


def main(npz):
    dll = build(npz)
    L = ctypes.CDLL(dll)
    fp = ctypes.POINTER(ctypes.c_float)
    L.mpcf_prepare.argtypes = [fp, fp, fp, ctypes.c_int, ctypes.c_float]
    L.mpcf_net_predict.argtypes = [fp]
    L.mpcf_set_z0.argtypes = [fp]
    L.mpcf_solve.restype = ctypes.c_int
    L.mpcf_solve.argtypes = [fp, ctypes.c_int]
    L.mpcf_configure.argtypes = [ctypes.c_int, ctypes.c_float, ctypes.c_int, ctypes.c_float]
    L.mpcf_configure_constraints.argtypes = [ctypes.c_float, ctypes.c_float, ctypes.c_int]
    L.mpcf_get_features.argtypes = [fp]
    L.mpcf_get_shifted.argtypes = [fp]
    L.mpcf_reset()
    L.mpcf_configure(F.WS_BEST, 1.0, 1, 0.97)
    L.mpcf_configure_constraints(1e5, 0.7, 12)

    net = netlib.Net(npz)
    p = O.default_params(); p["mpc"]["N"] = F.N
    model = O.build_model(p); sm = O.StateMachine(p)
    rng = np.random.RandomState(7)
    x = np.zeros(12); x[0:3] = [-42 + 5 * rng.randn(), -18 + 3 * rng.randn(), 2.0]
    uPrev = np.zeros(4)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(4); umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(4)
    worst, steps = 0.0, 0
    ptr = lambda a: a.ctypes.data_as(fp)
    for k in range(400):
        t = k * 0.1
        usv = O.gerstner_usv(t, p, 7); mode = sm.update(t, x, usv)
        if mode == "LANDED":
            break
        dd = x[2] - usv["position"][2]
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, 7), mode, p).reshape(-1)
        xf, uf, rf = (np.ascontiguousarray(a, np.float32) for a in (x, uPrev, ref))
        L.mpcf_prepare(ptr(xf), ptr(uf), ptr(rf), F.MODE_CODE[mode], ctypes.c_float(dd))
        feat = np.zeros(F.NFEAT, np.float32); L.mpcf_get_features(ptr(feat))
        zs = np.zeros(F.NDU, np.float32); L.mpcf_get_shifted(ptr(zs))
        z_np = net(feat, zs)
        z_cpp = np.zeros(F.NDU, np.float32); L.mpcf_net_predict(ptr(z_cpp))
        worst = max(worst, float(np.abs(z_np - z_cpp).max()))
        steps += 1
        L.mpcf_set_z0(ptr(z_cpp))
        du = np.zeros(4, np.float32); L.mpcf_solve(ptr(du), 3)
        uPrev = np.clip(uPrev + du, umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
    print(f"{steps} steps compared; worst |z0(C++) - z0(numpy)| = {worst:.3e} (slew limit 0.35)")
    ok = worst < 1e-3
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
