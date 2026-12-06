"""
e15_failure_causes.py - which tight-level limit each failed landing exceeded (Phase 3 confirmation cells).

Reads the Phase 3 confirmation cells (C0, B2, B4, P) and the Phase 2 reference cells (F0 and R-AR without the relative constraint, called B1)
on the same seeds, and counts for every cell the landings that miss the tight level, split by the limit that is exceeded:
position error, normal speed, horizontal speed, tilt. A landing can exceed several limits, so the columns add up to more than the
failures; "position only" and "normal speed only" count the landings that exceed that limit alone.

It runs no landing. Output: results/phase3/failure_causes.txt and .json.

Usage: python experiments/e15_failure_causes.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

import e14_report3 as e14  # noqa: E402

T = e14.TIGHT


def causes(landings):
    out = dict(n=len(landings), fail=0, pos=0, vn=0, vh=0, tilt=0, pos_only=0, vn_only=0)
    for r in landings:
        m = r["metrics"]
        a = bool(m["pos_dev"] >= T["pos"])
        b = bool(abs(m["vn"]) >= T["vn"])
        c = bool(m["vh"] >= T["vh"])
        t = bool(m["tilt"] >= T["tilt"])
        if a or b or c or t:
            out["fail"] += 1
            out["pos"] += a
            out["vn"] += b
            out["vh"] += c
            out["tilt"] += t
            out["pos_only"] += a and not (b or c or t)
            out["vn_only"] += b and not (a or c or t)
    return out


def main():
    conf = e14.load_dir(os.path.join(ROOT, "results", "phase3", "confirm"))
    ref = e14.load_dir(os.path.join(ROOT, "results", "phase2", "confirm"))
    res, lines = {}, ["cell | landings | failures | position | normal speed | horizontal speed | tilt | position only | normal speed only"]
    for hs in (2.0, 3.0):
        cells = [("F0", ref["F0_Hs%.1f" % hs]), ("B1", ref["ar_Hs%.1f" % hs])]
        cells += [(a, conf["%s_Hs%.1f" % (a, hs)]) for a in ("C0", "B2", "B4", "P")]
        for name, L in cells:
            c = causes(L)
            res["%s_Hs%.1f" % (name, hs)] = c
            lines.append("%s Hs%.1f | %d | %d | %d | %d | %d | %d | %d | %d" % (
                name, hs, c["n"], c["fail"], c["pos"], c["vn"], c["vh"], c["tilt"], c["pos_only"], c["vn_only"]))
    print("\n".join(lines))
    with open(os.path.join(ROOT, "results", "phase3", "failure_causes.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(ROOT, "results", "phase3", "failure_causes.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)


if __name__ == "__main__":
    main()
