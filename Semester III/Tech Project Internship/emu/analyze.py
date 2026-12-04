"""
analyze.py - calibrate the emulator against the logged board run and tabulate timings.

Calibration: the Cortex-M3 baseline replays the same solver inputs as the real PIL run
(docs/pil_board_run.txt). The ratio of measured board time to emulated time at one
instruction per cycle is the effective cycles-per-instruction of that code on the
STM32F103; it is applied to the other variants built from the same compiler and
flags. For the FPU targets the instruction count is a lower bound and a CPI band is
reported (stated as an assumption, not a measurement).
"""
import json
import os
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
EMU = os.path.join(HERE, "..", "results", "emu")
LOG = os.path.join(HERE, "..", "docs", "pil_board_run.txt")
BUDGET_MS = 100.0
CPI_BAND = (1.0, 2.0)            # assumed range for the FPU targets


def board_points():
    pts = {}
    for m in re.finditer(r"step\s+(\d+) mode=(\S+)\s+solve=\s*([\d.]+) ms\s+iters=(\d+)", open(LOG).read()):
        pts[int(m.group(1))] = (float(m.group(3)), int(m.group(4)))
    return pts


def load(variant, target):
    p = os.path.join(EMU, f"{variant}_{target}.json")
    return json.load(open(p)) if os.path.exists(p) else None


def calibrate():
    d = load("baseline", "f103")
    pts = board_points()
    rows = {r[0]: r for r in d["rows"]}
    print("calibration: baseline solver on the emulated STM32F103 vs the logged board run")
    print(f"{'step':>5s}{'iters board':>13s}{'iters emu':>11s}{'board ms':>11s}{'emu ms':>10s}{'ratio':>8s}")
    ratios = []
    for k in sorted(pts):
        if k in rows:
            ms_b, it_b = pts[k]
            emu_ms = rows[k][3] / (d["mhz"] * 1e3)
            ratios.append(ms_b / emu_ms)
            print(f"{k:5d}{it_b:13d}{rows[k][2]:11d}{ms_b:11.1f}{emu_ms:10.1f}{ms_b / emu_ms:8.3f}")
    r = np.array(ratios)
    print(f"cycles-per-instruction factor: mean {r.mean():.3f}  min {r.min():.3f}  max {r.max():.3f}")
    return float(r.mean())


def summary(variant, target, kappa=None):
    d = load(variant, target)
    if d is None:
        return None
    c = np.array([r[3] for r in d["rows"]], float)
    ms_emu = c / (d["mhz"] * 1e3)
    out = dict(variant=variant, target=target, steps=len(c), flash=d["size"]["flash"], ram=d["size"]["ram"],
               mean_ms=ms_emu.mean(), p99_ms=np.percentile(ms_emu, 99), max_ms=ms_emu.max(),
               within_budget=float((ms_emu < BUDGET_MS).mean()))
    if kappa is not None:
        for k in ("mean_ms", "p99_ms", "max_ms"):
            out[k] *= kappa
        out["within_budget"] = float((ms_emu * kappa < BUDGET_MS).mean())
    return out


VARIANTS = ("baseline", "fast64_prev", "fast64_shift", "fast32_shift", "con64_shift", "con64_pil",
            "con64_net64_c10", "con64_net64_c20", "con64_net256_c2", "con64_net256_c3", "con64_net256_c5")


def main():
    kappa = calibrate()
    print()
    print(f"{'variant':18s}{'target':7s}{'flash KB':>9s}{'ram KB':>8s}{'mean ms':>10s}{'p99 ms':>10s}{'max ms':>11s}{'<100 ms':>9s}")
    table = []
    for target, k in (("f103", kappa), ("f407", None), ("f746", None)):
        for variant in VARIANTS:
            s = summary(variant, target, k)
            if s:
                tag = "" if k else "*"
                print(f"{variant:18s}{target:7s}{s['flash'] / 1024:9.0f}{s['ram'] / 1024:8.1f}"
                      f"{s['mean_ms']:10.2f}{s['p99_ms']:10.2f}{s['max_ms']:11.2f}{s['within_budget'] * 100:8.0f}%{tag}")
                s["calibrated"] = k is not None
                table.append(s)
    print("* instruction count at one instruction per cycle (lower bound); multiply by", CPI_BAND, "for the assumed CPI band")
    with open(os.path.join(EMU, "summary.json"), "w") as fh:
        json.dump(dict(kappa_m3=kappa, cpi_band=CPI_BAND, budget_ms=BUDGET_MS, rows=table), fh, indent=1)


if __name__ == "__main__":
    main()
