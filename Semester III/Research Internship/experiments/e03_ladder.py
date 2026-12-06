"""
e03_ladder.py - the B0 controller (paper MPC-FAA, perfect deck forecast) on a
ladder of plants, each rung adding one piece of realism (Phase 1, step 3).

  R0  linear plant, 3 Gerstner waves            the reproduction (sea state does not apply)
  R1  linear plant, JONSWAP sea, RAO vessel     only the sea and the vessel change
  R2  nonlinear 6-DOF + tracker, ideal rotors, no drag
  R3  R2 + rotor lag (0.05 s)
  R4  R3 + translational drag
  R5  R4 + wind (mean 2 m/s, turbulence 0.8 m/s)
  R6  R5 + measurement noise (3 cm, 0.25 deg)
  H   R2 with the MPC solved in the world frame (no heading frame)

Each cell is run for the same landing seeds. Output: results/phase1/e03_ladder.json
Usage:  python experiments/e03_ladder.py [n_landings] [workers]
"""
import json
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
from landing.montecarlo import run_cell, summarise

def main():
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 18
    seeds = list(range(1000, 1000 + n))

    SEAS = [(0.5, 3.5), (1.0, 5.0), (2.0, 7.0), (3.0, 8.7)]
    rungs = [
        ("R0", dict(sea="gerstner", plant="linear"), False),
        ("R1", dict(plant="linear"), True),
        ("R2", dict(plant="nonlinear", rotor_lag=False, drag=False), True),
        ("R3", dict(plant="nonlinear", rotor_lag=True, drag=False), True),
        ("R4", dict(plant="nonlinear", rotor_lag=True, drag=True), True),
        ("R5", dict(plant="nonlinear", wind_mean=2.0, wind_sigma=0.8), True),
        ("R6", dict(plant="nonlinear", wind_mean=2.0, wind_sigma=0.8, meas_noise=[0.03, float(np.deg2rad(0.25))]), True),
        ("H", dict(plant="nonlinear", rotor_lag=False, drag=False, heading_frame=False), True),
    ]

    out_path = os.path.join(ROOT, "results", "phase1", "e03_ladder.json")
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    res = dict(n=n, seeds=[seeds[0], seeds[-1]], cells={})
    t0 = time.time()
    for name, upd, by_sea in rungs:
        for hs, tp in (SEAS if by_sea else [(None, None)]):
            cell = dict(upd)
            label = name
            if hs is not None:
                cell.update(hs=hs, tp=tp)
                label = f"{name}_Hs{hs}"
            r = run_cell(cell, seeds, workers)
            s = summarise(r)
            res["cells"][label] = dict(cell=cell, summary=s, landings=r)
            print("%-10s paper %5.1f%%  strict %5.1f%%  crash %2d timeout %2d  pos %.3f tilt %.3f  t=%.0fs" % (
                label, 100 * s["ok_paper"]["rate"], 100 * s["ok_strict"]["rate"], s["crash"], s["timeout"],
                s.get("pos_dev", {}).get("median", np.nan), s.get("tilt", {}).get("median", np.nan), time.time() - t0), flush=True)
            with open(out_path, "w") as f:
                json.dump(res, f)
    print("done", time.time() - t0)


if __name__ == "__main__":
    main()
