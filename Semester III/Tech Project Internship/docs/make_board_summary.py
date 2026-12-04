"""
make_board_summary.py - summarise the three STM32F103 board runs and compare them with the emulator.

Reads
    results/board/<name>.csv, <name>.json      board runs (tests/pil_host.py --port COMx --log ...)
    results/board/ref_<name>.csv               the same mission flown by the laptop solver (--dry-run)
(the files are called baseline, fast and constrained)
    results/emu/<variant>_f103.json            emulator rows (step, mode, iterations, instructions, ...)
    results/emu/summary.json                   calibration factor of the emulator
for name in baseline, fast, con, and writes results/board_summary.json.

The emulator replays board steps 1 to 129: step 0 is the cold start and is not part of the replay
(checked by the iteration counts, which agree in all 129 steps at that offset).
"""
import csv
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results")
BOARD = os.path.join(RES, "board")
EMU = os.path.join(RES, "emu")
HZ = 72e6
BUDGET_MS = 100.0
RUNS = {"baseline": "baseline", "fast": "fast64_shift", "con": "con64_pil"}
STEM = {"baseline": "baseline", "fast": "fast", "con": "constrained"}   # file names: "con" is a reserved device name on Windows
OLD_CON = "con64_shift"          # emulator variant that replays a different landing (Monte Carlo trial 1)
FIRST = 129


def load_csv(path):
    with open(path, newline="") as fh:
        rows = list(csv.DictReader(fh))
    return (np.array([r["mode"] for r in rows]), np.array([float(r["solve_ms"]) for r in rows]),
            np.array([int(r["iters"]) for r in rows]))


def emu_rows(variant, kappa):
    path = os.path.join(EMU, f"{variant}_f103.json")
    if not os.path.exists(path):
        return None
    rows = json.load(open(path))["rows"]
    it = np.array([r[2] for r in rows])
    ms = np.array([r[3] for r in rows], float) / HZ * 1e3 * kappa
    return it, ms


def main():
    kappa = json.load(open(os.path.join(EMU, "summary.json")))["kappa_m3"]
    out = {"kappa_m3": kappa, "budget_ms": BUDGET_MS, "runs": {}}
    for name, variant in RUNS.items():
        stem = STEM[name]
        mode, ms, it = load_csv(os.path.join(BOARD, stem + ".csv"))
        meta = json.load(open(os.path.join(BOARD, stem + ".json")))
        _, _, rit = load_csv(os.path.join(BOARD, "ref_" + stem + ".csv"))
        n = min(len(it), len(rit))
        r = {
            "steps": int(len(ms)), "landed": meta["landed"], "position_dev_m": meta["position_dev_m"],
            "touchdown_s": meta["touchdown_s"], "wall_s": meta["wall_s"],
            "iters_mean": float(it.mean()), "iters_max": int(it.max()),
            "iters_same_as_laptop": float(np.mean(it[:n] == rit[:n])),
            "ms_mean": float(ms.mean()), "ms_median": float(np.median(ms)), "ms_p99": float(np.percentile(ms, 99)),
            "ms_max": float(ms.max()), "ms_step0": float(ms[0]),
            "within_budget": int((ms < BUDGET_MS).sum()), "over_5s": int((ms > 5000).sum()),
        }
        # by mission phase
        ph = {}
        for m in ("GET_ALTITUDE", "APPROACH", "TRACKING", "TRACKING_STABLE", "DESCENT", "FLARE"):
            s = mode == m
            if s.any():
                ph[m] = {"steps": int(s.sum()), "median_ms": float(np.median(ms[s])), "mean_ms": float(ms[s].mean()),
                         "max_ms": float(ms[s].max()), "within_budget": int((ms[s] < BUDGET_MS).sum())}
        r["phases"] = ph
        # cost model: time = fixed + per_iteration * iterations
        A = np.vstack([np.ones(len(it)), it]).T
        coef, *_ = np.linalg.lstsq(A, ms, rcond=None)
        pred = A @ coef
        ss = float(((ms - ms.mean()) ** 2).sum())
        r["fit"] = {"fixed_ms": float(coef[0]), "per_iter_ms": float(coef[1]),
                    "r2": float(1 - ((ms - pred) ** 2).sum() / ss) if ss > 0 else None,
                    "floor_ms": float(ms[it == 1].min()) if (it == 1).any() else None}
        # emulator comparison on board steps 1 to 129
        seg = ms[1:1 + FIRST]
        e = emu_rows(variant, kappa)
        if e is not None:
            eit, ems = e
            k = min(len(ems), len(seg))
            r["emulator"] = {
                "variant": variant, "steps": int(k), "iters_agree": float(np.mean(eit[:k] == it[1:1 + k])),
                "board_mean_ms": float(seg[:k].mean()), "emu_mean_ms": float(ems[:k].mean()),
                "ratio": float(seg[:k].mean() / ems[:k].mean()),
                "board_max_ms": float(seg[:k].max()), "emu_max_ms": float(ems[:k].max()),
                "median_abs_rel_err": float(np.median(np.abs(seg[:k] - ems[:k]) / ems[:k])),
                "corr_log": float(np.corrcoef(np.log(seg[:k]), np.log(ems[:k]))[0, 1]),
            }
        if name == "con":
            old = emu_rows(OLD_CON, kappa)
            if old is not None:
                r["emulator_other_landing"] = {"variant": OLD_CON, "emu_mean_ms": float(old[1].mean()),
                                               "ratio": float(seg.mean() / old[1].mean()),
                                               "emu_iters_mean": float(old[0].mean()),
                                               "board_iters_mean_steps_1_129": float(it[1:1 + FIRST].mean())}
        out["runs"][name] = r
    with open(os.path.join(RES, "board_summary.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    for name, r in out["runs"].items():
        e = r.get("emulator", {})
        print(f"{name:9s} mean {r['ms_mean']:7.0f} median {r['ms_median']:7.1f} max {r['ms_max']:7.0f} ms, "
              f"in budget {r['within_budget']}/{r['steps']}, fit {r['fit']['fixed_ms']:.0f} + {r['fit']['per_iter_ms']:.1f}*iters "
              f"(R2 {r['fit']['r2']:.3f}), emulator ratio {e.get('ratio', float('nan')):.2f}")


if __name__ == "__main__":
    main()
