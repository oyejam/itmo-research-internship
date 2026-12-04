"""
run_checks.py - run every verification step of the embedded MPC pipeline.

  1  oracle vs the MATLAB result              (python, about 45 s)
  2  C++ baseline vs oracle vectors           (test_oracle)
  3  structured solver vs baseline            (test_fast, must be bit-identical)
  4  compiled baseline in closed loop         (sil_closed_loop, lands)
  5  C++ network inference vs numpy           (test_net_equiv, skipped if no network)

Usage:  python tests/run_checks.py
Needs the C++ library built first:  cmake -S cpp -B cpp/build -G Ninja && cmake --build cpp/build
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
BUILD = os.path.join(ROOT, "cpp", "build")
NET = os.path.join(ROOT, "ml", "runs", "r3", "net_64x2.npz")


def exe(name):
    for ext in (".exe", ""):
        p = os.path.join(BUILD, name + ext)
        if os.path.exists(p):
            return p
    raise SystemExit(f"{name} not built: run cmake --build cpp/build first")


def run(title, cmd):
    t0 = time.time()
    env = dict(os.environ, PYTHONUTF8="1")
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, env=env)
    tail = [ln for ln in (r.stdout + r.stderr).strip().splitlines() if ln.strip()][-1:]
    ok = r.returncode == 0
    print(f"[{'PASS' if ok else 'FAIL'}] {title:48s} {time.time() - t0:6.1f} s   {tail[0] if tail else ''}")
    return ok


def main():
    results = [
        run("oracle vs MATLAB result", [sys.executable, "oracle/validate_against_matlab.py"]),
        run("C++ baseline vs oracle vectors", [exe("test_oracle")]),
        run("structured solver vs baseline", [exe("test_fast")]),
        run("compiled baseline, closed loop", [sys.executable, "tests/sil_closed_loop.py"]),
    ]
    if os.path.exists(NET):
        results.append(run("C++ network inference vs numpy", [sys.executable, "tests/test_net_equiv.py", NET]))
    else:
        print("[skip] network inference check (no trained network found)")
    print("\nall checks passed" if all(results) else "\nSOME CHECKS FAILED")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())
