"""
measure.py - build and run benchmark variants in Renode, store per-step results.

Usage:  python emu/measure.py f103:baseline f103:fast64_shift f407:fast32_shift ...
Writes Semester III/results/emu/<variant>_<target>.json
"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build as B
import run_renode as R

OUT = os.path.join(HERE, "..", "results", "emu")


def main():
    os.makedirs(OUT, exist_ok=True)
    args = sys.argv[1:]
    port = 3456
    if args and args[0].startswith("--port="):
        port = int(args[0].split("=")[1]); args = args[1:]
    for i, spec in enumerate(args):
        target, variant = spec.split(":")
        t0 = time.time()
        elf, size = B.build(target, variant)
        rows, done = R.run(elf, target, port=port + i)
        with open(os.path.join(OUT, f"{variant}_{target}.json"), "w") as fh:
            json.dump(dict(target=target, variant=variant, size=size, done=done,
                           rows=rows, mhz=R.MHZ[target]), fh)
        print(f"{spec}: {len(rows)} steps, done={done}, flash {size['flash']} B, ram {size['ram']} B, "
              f"{time.time() - t0:.0f} s", flush=True)


if __name__ == "__main__":
    main()
