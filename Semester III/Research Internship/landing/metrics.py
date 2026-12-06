"""
metrics.py - what is measured at touchdown and when a landing counts as a success.

Two sets of criteria are used.

paper   the criteria of the Semester II / Tech Project Monte Carlo runs:
        horizontal position deviation below 1 m and relative vertical speed
        (world axes) below 1.2 m/s.
strict  limits chosen for this study, meant to say whether the vehicle would
        sit down safely on a tilting deck: horizontal offset below 0.5 m,
        speed relative to the deck along the deck normal below 0.8 m/s,
        horizontal relative speed below 1.0 m/s, and angle between the vehicle
        and deck normals below 8 degrees. They are parameters, not facts: the
        sensitivity of the conclusions to them is studied in the later phases.
"""

from __future__ import annotations

import numpy as np

from .vessel import rot_zyx

CRITERIA = {
    "paper": dict(pos=1.0, vz=1.2),
    "strict": dict(pos=0.5, vn=0.8, vh=1.0, tilt=np.deg2rad(8.0)),
}


def wrap(a):
    return (a + np.pi) % (2.0 * np.pi) - np.pi


def touchdown_metrics(x, deck, body_rate=None):
    """x: UAV 12-state, deck: deck 12-state, both at the touchdown instant."""
    rel = x[0:3] - deck[0:3]
    vrel = x[6:9] - deck[6:9]
    Rd = rot_zyx(deck[3], deck[4], deck[5])
    Ru = rot_zyx(x[3], x[4], x[5])
    nd, nu = Rd[:, 2], Ru[:, 2]
    tilt = float(np.arccos(np.clip(nd @ nu, -1.0, 1.0)))
    vn = float(nd @ vrel)
    vh = float(np.linalg.norm(vrel - nd * vn))
    return dict(
        pos_dev=float(np.linalg.norm(rel[0:2])),
        offset_deck=[float(v) for v in (Rd.T @ rel)[0:2]],
        vz_rel=float(vrel[2]),
        vn=vn, vh=vh, tilt=tilt,
        roll_dev=float(wrap(x[3] - deck[3])),
        pitch_dev=float(wrap(x[4] - deck[4])),
        yaw_dev=float(wrap(x[5] - deck[5])),
        rate_dev=float(np.linalg.norm(x[9:12] - deck[9:12])),
    )


def is_success(m, criteria="paper"):
    c = CRITERIA[criteria]
    if criteria == "paper":
        return bool(m["pos_dev"] < c["pos"] and abs(m["vz_rel"]) < c["vz"])
    return bool(m["pos_dev"] < c["pos"] and abs(m["vn"]) < c["vn"]
                and m["vh"] < c["vh"] and m["tilt"] < c["tilt"])
