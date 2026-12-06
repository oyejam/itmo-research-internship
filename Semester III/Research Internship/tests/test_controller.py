"""The controller of this folder against the Tech Project oracle (stored reference)."""
import os
import sys

import numpy as np
import pytest

from landing import controller as C
from landing.closed_loop import Scenario, run_landing
from landing.paper_deck import GerstnerDeck

REF = np.load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "reference", "oracle_reference.npz"))


def _cases():
    return range(len(REF["x"]))


def test_discrete_model_equals_the_oracle():
    mpc = C.Mpc()
    assert np.allclose(mpc.A, REF["A"], atol=1e-12)
    assert np.allclose(mpc.B, REF["B"], atol=1e-12)


def test_faa_weights_equal_the_oracle():
    p = C.default_params()
    k = 0
    for d in (0.0, 0.2, 0.7, 2.0):
        for m in ("DESCENT", "FLARE", "TRACKING", "APPROACH"):
            assert np.allclose(C.faa_weights(p, d, m), REF["faa_probe"][k], rtol=1e-12)
            k += 1


def test_faa_weight_grows_towards_the_deck():
    p = C.default_params()
    far = C.faa_weights(p, 3.0, "DESCENT")
    near = C.faa_weights(p, 0.05, "DESCENT")
    assert near[3] > 100 * far[3] and near[4] > 100 * far[4]       # roll and pitch weights
    assert near[8] > far[8] and near[2] > far[2]


@pytest.mark.parametrize("form,key,tol", [("soft", "du_soft", 5e-5), ("box", "du_box", 1e-9)])
def test_first_increment_equals_the_oracle(form, key, tol):
    p = C.default_params()
    mpc = C.Mpc(p, form=form)
    worst = 0.0
    for i in _cases():
        x, up, mode, dd = REF["x"][i], REF["uprev"][i], str(REF["mode"][i]), float(REF["dd"][i])
        ref = C.reference_trajectory(x, REF["deck"][i], mode, p)
        dU = mpc.solve(x, up, ref, mode, dd)
        worst = max(worst, np.abs(dU[:4] - REF[key][i]).max())
    assert worst < tol


def test_trajectory_is_consistent_with_the_model():
    p = C.default_params()
    mpc = C.Mpc(p, form="box")
    x, up = REF["x"][5], REF["uprev"][5]
    mode, dd = str(REF["mode"][5]), float(REF["dd"][5])
    ref = C.reference_trajectory(x, REF["deck"][5], mode, p)
    dU = mpc.solve(x, up, ref, mode, dd)
    traj, uplan = mpc.trajectory(x, up, dU)
    xs, u = x.copy(), up.copy()
    for k in range(4):
        u = u + dU[4 * k:4 * k + 4]
        xs = mpc.A @ xs + mpc.B @ u
        assert np.allclose(traj[k], xs, atol=1e-9) and np.allclose(uplan[k], u, atol=1e-12)


def test_state_machine_walks_through_the_modes():
    p = C.default_params()
    sm = C.StateMachine(p)
    deck = np.zeros(12)
    x = np.zeros(12)
    x[2] = 15.0
    assert sm.update(0.0, x, deck) == "APPROACH"
    x[0:2] = [10.0, 0.0]
    assert sm.update(0.1, x, deck) == "TRACKING"
    x[0:3] = [0.1, 0.0, 7.0]
    assert sm.update(0.2, x, deck) == "TRACKING_STABLE"
    assert sm.update(1.5, x, deck) == "DESCENT"
    x[2] = 1.0
    assert sm.update(2.0, x, deck) == "FLARE"
    x[2], x[8] = 0.05, -0.3
    assert sm.update(2.1, x, deck) == "LANDED"


@pytest.mark.slow
def test_linear_plant_on_the_paper_sea_reproduces_the_earlier_landing():
    # Tech Project oracle, trial 1, full QP: 387 steps, position deviation 0.0607 m
    sc = Scenario(deck=GerstnerDeck(1), plant="linear", x0=np.array([-42.0, -18.0, 2.0] + [0.0] * 9),
                  form="soft", keep_log=False)
    r = run_landing(sc)
    assert r["outcome"] == "landed" and r["steps"] + 1 == 387
    assert abs(r["metrics"]["pos_dev"] - 0.0607) < 1e-3
    assert abs(r["metrics"]["vz_rel"] - (-0.3073)) < 2e-3
    assert r["ok_paper"]
