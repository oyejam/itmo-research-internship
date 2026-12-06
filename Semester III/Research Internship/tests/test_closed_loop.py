"""Closed-loop landings on the nonlinear plant."""
import os
import sys

import numpy as np
import pytest

from landing.closed_loop import Scenario, run_landing, to_heading_frame, from_heading_frame, default_start
from landing.paper_deck import GerstnerDeck
from landing.sea import SeaState
from landing.vessel import Vessel, catamaran


def test_heading_frame_round_trip_and_deck_tilt_rotation():
    rng = np.random.default_rng(0)
    S = rng.standard_normal((5, 12))
    S[:, 3:6] *= 0.3
    psi = 0.9
    back = from_heading_frame(to_heading_frame(S, psi), psi)
    assert np.allclose(back[:, [0, 1, 2, 6, 7, 8, 9, 10, 11]], S[:, [0, 1, 2, 6, 7, 8, 9, 10, 11]], atol=1e-12)
    assert np.allclose((back[:, 5] - S[:, 5] + np.pi) % (2 * np.pi) - np.pi, 0.0, atol=1e-12)
    # a deck whose heading equals the frame heading keeps its roll and pitch
    D = S.copy()
    D[:, 5] = psi
    assert np.allclose(to_heading_frame(D, psi, deck=True)[:, 3:5], D[:, 3:5], atol=1e-12)
    # a deck turned by 90 degrees swaps the tilt axes: (pitch, -roll) -> rotated
    D[:, 5] = psi + np.pi / 2
    out = to_heading_frame(D, psi, deck=True)
    assert np.allclose(out[:, 4], D[:, 3], atol=1e-12) and np.allclose(out[:, 3], -D[:, 4], atol=1e-12)


def test_default_start_is_reproducible():
    assert np.array_equal(default_start(3), default_start(3))
    assert not np.array_equal(default_start(3), default_start(4))


@pytest.mark.slow
def test_nonlinear_plant_lands_on_the_paper_sea():
    sc = Scenario(deck=GerstnerDeck(1), plant="nonlinear", form="soft", seed=1, keep_log=False)
    r = run_landing(sc)
    assert r["outcome"] == "landed"
    m = r["metrics"]
    assert m["pos_dev"] < 0.3 and m["tilt"] < np.deg2rad(5.0) and abs(m["vn"]) < 1.0
    assert r["ok_paper"] and r["ok_strict"]


@pytest.mark.slow
def test_nonlinear_plant_lands_on_an_irregular_sea():
    sea = SeaState(hs=1.0, tp=5.5, mean_dir=np.deg2rad(20.0), seed=2)
    deck = Vessel(sea, catamaran(), seed=2)
    sc = Scenario(deck=deck, plant="nonlinear", form="soft", seed=2, keep_log=False)
    r = run_landing(sc)
    assert r["outcome"] == "landed" and r["ok_paper"]


@pytest.mark.slow
def test_wind_does_not_prevent_the_landing():
    sea = SeaState(hs=1.0, tp=5.5, mean_dir=np.deg2rad(20.0), seed=3)
    deck = Vessel(sea, catamaran(), seed=3)
    sc = Scenario(deck=deck, plant="nonlinear", form="soft", seed=3, keep_log=False,
                  wind_mean=(3.0, 1.0, 0.0), wind_sigma=0.8)
    r = run_landing(sc)
    assert r["outcome"] == "landed" and r["metrics"]["pos_dev"] < 1.0
