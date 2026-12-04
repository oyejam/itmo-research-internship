"""
make_board_experiments.py - summary of the three extra board experiments (randomised landings, solver
ablation, DAQP) and the figures of the thesis.

Reads  board_experiment/logs/{landings,ablation,daqp}   (written by board_experiment/run_experiments.ps1)
       results/board_batch_laptop                        (the same trials flown with the laptop solver)
       results/daqp_laptop.json, results/daqp_laptop_warm.json
       results/board/*.csv                               (the reference landing of the three firmwares)
Writes results/board_experiments/ (copies of the per-landing logs), results/board_experiments.json and
       docs/figures/fig18_board_landings.png, fig19_board_ablation.png, fig20_daqp_vs_structured.png
Run from the project folder:  python docs/make_board_experiments.py
"""
import csv
import glob
import json
import os
import shutil

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
LOGS = os.path.join(ROOT, "board_experiment", "logs")
RES = os.path.join(ROOT, "results")
OUT = os.path.join(RES, "board_experiments")
FIG = os.path.join(HERE, "figures")
BUDGET = 100.0

VARIANTS = [("shift_reuse", "shifted start, factor reuse"),
            ("shift_norefactor", "shifted start, refactor every step"),
            ("prev_reuse", "previous solution, factor reuse"),
            ("prev_norefactor", "previous solution, refactor every step")]


def read_csv(path):
    with open(path) as fh:
        return list(csv.DictReader(fh))


def landing_rows(folder, label):
    """per-trial summaries and the pooled per-step arrays of one variant"""
    with open(os.path.join(folder, f"{label}_summary.json")) as fh:
        rows = json.load(fh)["rows"]
    ms, it = [], []
    for r in rows:
        d = read_csv(os.path.join(folder, f"{label}_trial{r['trial']}.csv"))
        ms.append(np.array([float(x["solve_ms"]) for x in d]))
        it.append(np.array([int(x["iters"]) for x in d]))
    return rows, ms, it


def stats(ms_list):
    a = np.concatenate(ms_list)
    return dict(steps=int(a.size), mean_ms=float(a.mean()), median_ms=float(np.median(a)),
                p95_ms=float(np.percentile(a, 95)), max_ms=float(a.max()),
                within_budget=float(np.mean(a <= BUDGET)))


def laptop_rows(label):
    folder = os.path.join(RES, "board_batch_laptop")
    path = os.path.join(folder, f"{label}_summary.json")
    if not os.path.exists(path):
        return None, None
    with open(path) as fh:
        rows = json.load(fh)["rows"]
    its = [np.array([int(x["iters"]) for x in read_csv(os.path.join(folder, f"{label}_trial{r['trial']}.csv"))]) for r in rows]
    return rows, its


def compare_with_laptop(board_rows, board_it, label):
    lrows, lit = laptop_rows(label)
    if lrows is None:
        return None
    lmap = {r["trial"]: (r, i) for r, i in zip(lrows, lit)}
    same_steps = tot = same_success = n = 0
    for r, bi in zip(board_rows, board_it):
        if r["trial"] not in lmap:
            continue
        lr, li = lmap[r["trial"]]
        n += 1
        same_success += int(lr["success"] == r["success"])
        k = min(len(bi), len(li))
        same_steps += int(np.sum(bi[:k] == li[:k])); tot += k
    return dict(trials=n, same_success=same_success, same_iteration_share=same_steps / max(tot, 1))


def copy_logs(src, names):
    os.makedirs(OUT, exist_ok=True)
    for n in names:
        for f in glob.glob(os.path.join(src, n)):
            shutil.copy(f, OUT)


def main():
    out = {}
    os.makedirs(FIG, exist_ok=True)

    # ---------------- randomised landings, standard configuration
    folder = os.path.join(LOGS, "landings")
    if os.path.exists(os.path.join(folder, "shift_reuse_summary.json")):
        rows, ms, it = landing_rows(folder, "shift_reuse")
        copy_logs(folder, ["shift_reuse_*"])
        by_mode = {}
        for r in rows:
            for x in read_csv(os.path.join(folder, f"shift_reuse_trial{r['trial']}.csv")):
                m = by_mode.setdefault(x["mode"], dict(steps=0, over=0, ms=[]))
                m["steps"] += 1; m["over"] += int(float(x["solve_ms"]) > BUDGET); m["ms"].append(float(x["solve_ms"]))
        tot_over = sum(m["over"] for m in by_mode.values())
        by_mode = {k: dict(steps=m["steps"], over_budget=m["over"], share_of_phase=m["over"] / m["steps"],
                           share_of_all_over=m["over"] / max(tot_over, 1), median_ms=float(np.median(m["ms"])))
                   for k, m in by_mode.items()}
        pos = np.array([r["pos"] for r in rows]); vv = np.array([abs(r["vvert"]) for r in rows])
        out["landings"] = dict(
            n=len(rows), successes=int(sum(r["success"] for r in rows)),
            pos_median=float(np.median(pos)), pos_max=float(pos.max()), vvert_median=float(np.median(vv)),
            vvert_max=float(vv.max()), touchdown_median=float(np.median([r["t_touch"] for r in rows])),
            iters_mean=float(np.mean([r["iters_mean"] for r in rows])),
            per_landing_mean_ms=[float(a.mean()) for a in ms], per_landing_median_ms=[float(np.median(a)) for a in ms],
            wall_median_s=float(np.median([r["wall_s"] for r in rows])),
            pooled=stats(ms), by_mode=by_mode, vs_laptop=compare_with_laptop(rows, it, "shift_reuse"))
        fig, ax = plt.subplots(1, 2, figsize=(9.0, 3.6))
        a = np.concatenate(ms)
        ax[0].hist(np.clip(a, 1, 1e5), bins=np.logspace(0, 4.4, 60), color="#3b6fb6")
        ax[0].set_xscale("log"); ax[0].axvline(BUDGET, ls="--", color="k", lw=1)
        ax[0].set_xlabel("solve time of a step [ms]"); ax[0].set_ylabel("steps")
        ax[0].set_title("All steps of %d landings" % len(rows), fontsize=10)
        ax[1].boxplot(ms, showfliers=False)
        ax[1].set_yscale("log"); ax[1].axhline(BUDGET, ls="--", color="k", lw=1)
        ax[1].set_xlabel("landing"); ax[1].set_ylabel("solve time of a step [ms]")
        ax[1].set_xticks(range(1, len(rows) + 1, 2)); ax[1].set_xticklabels([str(r["trial"] - rows[0]["trial"] + 1) for r in rows][::2])
        ax[1].set_title("Spread per landing (outliers hidden)", fontsize=10)
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "fig18_board_landings.png"), dpi=200); plt.close(fig)

    # ---------------- ablation
    folder = os.path.join(LOGS, "ablation")
    abl = {}
    for label, text in VARIANTS:
        if not os.path.exists(os.path.join(folder, f"{label}_summary.json")):
            continue
        rows, ms, it = landing_rows(folder, label)
        copy_logs(folder, [f"{label}_*"])
        abl[label] = dict(text=text, n=len(rows), successes=int(sum(r["success"] for r in rows)),
                          iters_mean=float(np.mean([r["iters_mean"] for r in rows])), pooled=stats(ms),
                          trials=[r["trial"] for r in rows], vs_laptop=compare_with_laptop(rows, it, label),
                          steps_per_landing=[r["steps"] for r in rows], _ms=ms)
    if abl:
        fig, ax = plt.subplots(1, 2, figsize=(9.0, 3.6))
        labs = [k for k, _ in VARIANTS if k in abl]
        ax[0].bar(range(len(labs)), [abl[k]["pooled"]["mean_ms"] for k in labs], color="#3b6fb6", label="mean")
        ax[0].plot(range(len(labs)), [abl[k]["pooled"]["median_ms"] for k in labs], "o", color="#d1572b", label="median")
        ax[0].set_xticks(range(len(labs))); ax[0].set_xticklabels(["shift\nreuse", "shift\nrefactor", "previous\nreuse", "previous\nrefactor"][:len(labs)], fontsize=8)
        ax[0].set_ylabel("solve time of a step [ms]"); ax[0].legend(fontsize=8)
        ax[1].bar(range(len(labs)), [abl[k]["iters_mean"] for k in labs], color="#4c9a6a")
        ax[1].set_xticks(range(len(labs))); ax[1].set_xticklabels(["shift\nreuse", "shift\nrefactor", "previous\nreuse", "previous\nrefactor"][:len(labs)], fontsize=8)
        ax[1].set_ylabel("active-set iterations per step")
        fig.tight_layout(); fig.savefig(os.path.join(FIG, "fig19_board_ablation.png"), dpi=200); plt.close(fig)
        for v in abl.values():
            v.pop("_ms", None)
        out["ablation"] = abl

    # ---------------- DAQP
    folder = os.path.join(LOGS, "daqp")
    dq = {}
    ref_csv = os.path.join(LOGS, "daqp.csv")
    ref_json = os.path.join(LOGS, "daqp.json")
    if not os.path.exists(ref_csv):                      # written by run_experiments.ps1
        ref_csv = os.path.join(LOGS, "daqp", "reference.csv")
        ref_json = os.path.join(LOGS, "daqp", "reference.json")
    if os.path.exists(ref_csv):
        d = read_csv(ref_csv)
        hz = 72e6
        tot = np.array([float(r["solve_ms"]) for r in d])
        su = np.array([int(r["setup_cycles"]) for r in d]) / hz * 1e3
        so = np.array([int(r["solve_cycles"]) for r in d]) / hz * 1e3
        itn = np.array([int(r["iters"]) for r in d])
        fl = np.array([int(r["exit_flag"]) for r in d])
        modes = np.array([r["mode"] for r in d])
        with open(ref_json) as fh:
            summ = json.load(fh)
        fast = np.array([float(r["solve_ms"]) for r in read_csv(os.path.join(RES, "board", "fast.csv"))]) \
            if os.path.exists(os.path.join(RES, "board", "fast.csv")) else None
        dq["reference"] = dict(steps=len(d), landed=summ["landed"], pos_dev_m=summ["position_dev_m"],
                               touchdown_s=summ["touchdown_s"], optimal_steps=int(np.sum(fl == 1)),
                               total=dict(mean=float(tot.mean()), median=float(np.median(tot)), p95=float(np.percentile(tot, 95)),
                                          max=float(tot.max())),
                               setup_median_ms=float(np.median(su)), solve_median_ms=float(np.median(so)),
                               iters_median=float(np.median(itn)), iters_mean=float(itn.mean()), iters_max=int(itn.max()),
                               tracking_median_ms=float(np.median(tot[modes == "TRACKING"])),
                               descent_median_ms=float(np.median(tot[modes == "DESCENT"])),
                               wall_s=summ["wall_s"])
        os.makedirs(OUT, exist_ok=True)
        shutil.copy(ref_csv, os.path.join(OUT, "daqp.csv")); shutil.copy(ref_json, os.path.join(OUT, "daqp.json"))
    if os.path.exists(os.path.join(folder, "daqp_summary.json")):
        rows, ms, it = landing_rows(folder, "daqp")
        copy_logs(folder, ["daqp_*"])
        dq["randomised"] = dict(n=len(rows), successes=int(sum(r["success"] for r in rows)), pooled=stats(ms),
                                setup_median_ms=[r.get("setup_ms_median") for r in rows],
                                solve_median_ms=[r.get("solve_ms_median") for r in rows],
                                not_optimal=[r.get("not_optimal") for r in rows], trials=[r["trial"] for r in rows])
    for name in ("daqp_laptop", "daqp_laptop_warm"):
        p = os.path.join(RES, name + ".json")
        if os.path.exists(p):
            with open(p) as fh:
                dq[name] = json.load(fh)["summary"]
    if dq:
        out["daqp"] = dq
        if "reference" in dq and fast is not None:
            fig, ax = plt.subplots(figsize=(6.2, 3.8))
            data = [fast, tot]
            ax.boxplot(data, showfliers=False, tick_labels=["structured\n(this work)", "DAQP\n(double)"])
            ax.set_yscale("log"); ax.axhline(BUDGET, ls="--", color="k", lw=1)
            ax.set_ylabel("solve time of a step on the board [ms]")
            fig.tight_layout(); fig.savefig(os.path.join(FIG, "fig20_daqp_vs_structured.png"), dpi=200); plt.close(fig)

    with open(os.path.join(RES, "board_experiments.json"), "w") as fh:
        json.dump(out, fh, indent=1)
    print(json.dumps({k: (v if k != "daqp" else "...") for k, v in out.items()}, indent=1)[:3000])


if __name__ == "__main__":
    main()
