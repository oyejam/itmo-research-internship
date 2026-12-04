"""
rounding_test.py - why do board and laptop iteration counts differ in a few steps?

On the board mission the constrained firmware (built with -O2 -ffast-math) needs the same number of
iterations as the laptop solver (built with -O2 only) in 95.6 % of the steps. Both targets do IEEE double
arithmetic with correctly rounded sqrt and division, so a difference should come from the transformations
that -ffast-math allows (reassociation of sums and products). Two tests:

  1. Emulator, identical inputs. The 129 recorded solver inputs of the board mission
     (emu/build/vectors_pilcon.h, recorded from the laptop solver) are replayed on the Cortex-M3 emulator
     with and without -ffast-math, and the iteration count of every step is compared with the one the
     laptop solver needed on the same input.
  2. Laptop, closed loop. The laptop solver is built with -ffast-math as well, flown through the whole
     constrained mission, and its iteration counts are compared with the board's.

Writes results/rounding_test.json.

    python emu/rounding_test.py                 both tests (about 12 minutes, needs Renode)
    python emu/rounding_test.py --laptop-only   test 2 only (about a minute)
"""
import csv
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
OUT = os.path.join(ROOT, "results", "rounding_test.json")
sys.path.insert(0, HERE)


def laptop_iters():
    text = open(os.path.join(HERE, "build", "vectors_pilcon.h")).read()
    m = re.search(r"VEC_ITERS\[\d+\] = \{([^}]*)\}", text)
    return np.array([int(x) for x in m.group(1).split(",")])


def csv_iters(path):
    with open(path, newline="") as fh:
        return np.array([int(r["iters"]) for r in csv.DictReader(fh)])


def emulator_test():
    import build as B
    import run_renode as R
    ref = laptop_iters()
    out = {}
    for i, (key, fm) in enumerate((("with_fast_math", True), ("without_fast_math", False))):
        elf, _ = B.build("f103", "con64_pil", tag="_fm" if fm else "_nofm", fast_math=fm)
        rows, done = R.run(elf, "f103", port=3600 + i)
        it = np.array([r[2] for r in rows])
        r = ref[1:1 + len(it)]            # emulator rows are steps 1 to 129 of the mission
        n = min(len(it), len(r))
        out[key] = {"steps": int(n), "differ": int(np.sum(it[:n] != r[:n])), "same_fraction": float(np.mean(it[:n] == r[:n]))}
        print(f"emulator {key}: {out[key]['differ']} of {n} steps differ from the laptop", flush=True)
    return out


def laptop_test():
    board = csv_iters(os.path.join(ROOT, "results", "board", "constrained.csv"))
    plain = csv_iters(os.path.join(ROOT, "results", "board", "ref_constrained.csv"))
    work = tempfile.mkdtemp(prefix="mpc_fastmath_")
    subprocess.run(["cmake", "-S", os.path.join(ROOT, "cpp"), "-B", work, "-G", "Ninja", "-DCMAKE_CXX_COMPILER=g++",
                    "-DCMAKE_CXX_FLAGS=-ffast-math"], check=True, capture_output=True)
    subprocess.run(["cmake", "--build", work], check=True, capture_output=True)
    log = os.path.join(work, "con_fastmath.csv")
    env = dict(os.environ, MPC_BUILD_DIR=work, PYTHONUTF8="1")
    subprocess.run([sys.executable, os.path.join(ROOT, "tests", "pil_host.py"), "--dry-run", "con", "--log", log],
                   check=True, capture_output=True, env=env)
    fast = csv_iters(log)
    n = min(len(board), len(plain), len(fast))
    res = {"steps": int(n),
           "plain_vs_board_differ": int(np.sum(plain[:n] != board[:n])),
           "fast_math_vs_board_differ": int(np.sum(fast[:n] != board[:n])),
           "plain_vs_fast_math_differ": int(np.sum(plain[:n] != fast[:n]))}
    print("laptop:", res, flush=True)
    return res


def main():
    result = {}
    if os.path.exists(OUT):
        result = json.load(open(OUT))
    if "--laptop-only" not in sys.argv:
        result["emulator_identical_inputs"] = emulator_test()
    result["laptop_closed_loop"] = laptop_test()
    with open(OUT, "w") as fh:
        json.dump(result, fh, indent=1)
    print("written", os.path.relpath(OUT, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
