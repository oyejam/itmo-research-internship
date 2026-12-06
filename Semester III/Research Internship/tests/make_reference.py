"""
make_reference.py - store reference outputs of the Tech Project oracle.

The oracle (../Tech Project Internship/oracle/mpc_oracle.py) is the earlier
Python version of the reproduced controller, itself checked against the MATLAB
result. This script runs it on one landing of the Gerstner sea, takes every
12th control step, and saves its inputs and its first input increment. The test
in tests/test_controller.py then compares the new controller with these numbers,
so that it can run without the other folder.

Run once:  python tests/make_reference.py
"""
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ORACLE = os.path.join(HERE, "..", "..", "Tech Project Internship", "oracle")
sys.path.insert(0, ORACLE)
import mpc_oracle as O   # noqa: E402

p = O.default_params()
model = O.build_model(p)
pred = O.build_prediction(model, p)

x = np.zeros(12)
x[0:3] = [-42.0, -18.0, 2.0]
sm = O.StateMachine(p)
uprev = np.zeros(4)
umin = (p["uav"]["minOmegaSq"] - 1.0) * np.ones(4)
umax = (p["uav"]["maxOmegaSq"] - 1.0) * np.ones(4)

rec = dict(x=[], uprev=[], deck=[], mode=[], dd=[], du_soft=[], du_box=[])
for k in range(p["sim"]["maxSteps"]):
    t = k * p["sim"]["dt"]
    usv = O.gerstner_usv(t, p, 1)
    mode = sm.update(t, x, usv)
    if mode == "LANDED":
        break
    dd = x[2] - usv["position"][2]
    dpred = O.usv_prediction(t, p, 1)
    ref = O.reference_trajectory(x, dpred, mode, p)
    du = O.solve_full_soft_qp(p, pred, x, uprev, ref, mode, dd)
    if k % 12 == 0:
        rec["x"].append(x.copy())
        rec["uprev"].append(uprev.copy())
        rec["deck"].append(dpred.copy())
        rec["mode"].append(mode)
        rec["dd"].append(dd)
        rec["du_soft"].append(du.copy())
        rec["du_box"].append(O.solve_condensed_qp(p, pred, x, uprev, ref, mode, dd))
    uprev = np.clip(uprev + du, umin, umax)
    x = model["A"] @ x + model["B"] @ uprev
    x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi

out = os.path.join(HERE, "reference", "oracle_reference.npz")
np.savez(out, A=model["A"], B=model["B"],
         x=np.array(rec["x"]), uprev=np.array(rec["uprev"]), deck=np.array(rec["deck"]),
         mode=np.array(rec["mode"]), dd=np.array(rec["dd"]),
         du_soft=np.array(rec["du_soft"]), du_box=np.array(rec["du_box"]),
         faa_probe=np.array([O.faa_weight(p, d, m).diagonal()
                             for d in (0.0, 0.2, 0.7, 2.0)
                             for m in ("DESCENT", "FLARE", "TRACKING", "APPROACH")]))
print("saved", out, len(rec["x"]), "samples")
