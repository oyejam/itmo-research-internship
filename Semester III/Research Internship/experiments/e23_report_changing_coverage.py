"""
e23_report_changing_coverage.py - Phase 6, part A: analysis (PHASE6_PROTOCOL.md, section 7 and the amendment of 2026-12-10).

Reads results/phase6/partA/*.npz and tables.json. Refuses to run until all blocks of all cells and methods are present and every file
carries the same hashes. Writes results/phase6/e23_changing_coverage.json and .md.

Usage:  python experiments/e23_report_changing_coverage.py
"""
import json
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from e22_changing_coverage import CELLS, DT, LEADS, METHODS, NBLOCKS, BLOCK, OUT, SEED0, T_C, T_END, WINDOWS

TARGET, LO, HI = 0.90, 0.85, 0.95
H2_MARGIN = 0.05
CH = ("heave", "heave rate", "roll", "pitch")
VZ = 1
WNAME = ("W0 0 to 15 s", "W1 25 to 45 s", "W2 45 to 85 s", "W3 185 to 300 s")
N_BOOT = 10000
N_BOOT_REC = 1000


def load(outdir=OUT, nblocks=NBLOCKS, block=BLOCK, seed0=SEED0):
    """data[cell][method] = dict of arrays over flights; checks that nothing is missing and the hashes agree."""
    missing, metas, data = [], set(), {}
    for c in CELLS:
        for m in METHODS:
            parts = []
            for k in range(nblocks):
                p = os.path.join(outdir, "partA", "%s_%s_b%d.npz" % (c, m, k))
                if not os.path.exists(p):
                    missing.append(os.path.basename(p))
                    continue
                with np.load(p) as z:
                    parts.append({key: z[key] for key in z.files})
                    metas.add(str(z["meta"]))
            if len(parts) == nblocks:
                d = {key: np.concatenate([p[key] for p in parts]) for key in ("seeds", "win_sc", "win_miss", "win_rad", "ts_sc", "ts_miss")}
                if list(d["seeds"]) != list(range(seed0, seed0 + nblocks * block)):
                    raise SystemExit("seeds of %s %s are not the planned ones" % (c, m))
                data.setdefault(c, {})[m] = d
    if missing:
        raise SystemExit("%d result files are missing (the first: %s); the analysis does not run on a partial study" % (len(missing), missing[0]))
    if len(metas) != 1:
        raise SystemExit("the result files carry %d different sets of hashes; they must not be combined" % len(metas))
    return data, json.loads(metas.pop())


def coverage(d):
    """Per flight coverage, shape (flights, 4 channels, 3 leads, 4 windows)."""
    return 1.0 - d["win_miss"] / np.maximum(d["win_sc"], 1)


def boot_mean(x, rng, n_boot=N_BOOT):
    x = np.asarray(x, float)
    b = x[rng.integers(0, len(x), size=(n_boot, len(x)))].mean(axis=1)
    return float(x.mean()), (float(np.percentile(b, 2.5)), float(np.percentile(b, 97.5)))


def in_range(v):
    return bool(np.all((np.asarray(v) >= LO) & (np.asarray(v) <= HI)))


def recovery(d, t_end, rng, n_boot=N_BOOT_REC):
    """Recovery time (s after the end of the ramp) per lead from the pooled coverage; inf if there is none. With a bootstrap interval."""
    nf = d["ts_sc"].shape[0]
    first = int(np.ceil(t_end + 10.0))
    last = int(T_END) - 20

    def one(w):
        sc = np.tensordot(w, d["ts_sc"].astype(float), axes=(0, 0))      # (3 leads, 300)
        ms = np.tensordot(w, d["ts_miss"].astype(float), axes=(0, 0))
        out = []
        for j in range(sc.shape[0]):
            cs, cm = np.concatenate([[0.0], np.cumsum(sc[j])]), np.concatenate([[0.0], np.cumsum(ms[j])])
            ends = np.arange(10, int(T_END) + 1)
            cov = 1.0 - (cm[ends] - cm[ends - 10]) / np.maximum(cs[ends] - cs[ends - 10], 1.0)
            ok = (cov >= LO) & (cov <= HI)
            t_rec = np.inf
            for tau in range(first, last + 1):
                if ok[tau - 10:tau - 10 + 21].all():
                    t_rec = tau - t_end
                    break
            out.append(t_rec)
        return np.array(out)

    point = one(np.ones(nf))
    boots = np.array([one(np.bincount(rng.integers(0, nf, nf), minlength=nf).astype(float)) for _ in range(n_boot)])
    ci = [(float(np.percentile(boots[:, j], 2.5, method="inverted_cdf")), float(np.percentile(boots[:, j], 97.5, method="inverted_cdf")))
          for j in range(boots.shape[1])]       # no interpolation, so that a recovery that never happens stays infinite
    return [float(v) for v in point], ci


def analyse(data, tables):
    rng = np.random.default_rng(0)
    res = dict(cells={})
    for c, (hs_a, hs_b, ramp) in CELLS.items():
        t_end = T_C + ramp
        tabB = np.array(tables[str(hs_b)])                                  # (20, 4)
        cell = dict(hs_a=hs_a, hs_b=hs_b, ramp=ramp, methods={})
        for m in METHODS:
            d = data[c][m]
            cov = coverage(d)
            width = (d["win_rad"].sum(axis=0) / np.maximum(d["win_sc"].sum(axis=0), 1))          # (4, 3, 4)
            ref = np.array([[tabB[h - 1, ch] for h in LEADS] for ch in range(4)])               # (4, 3)
            rec, rec_ci = recovery(d, t_end, rng)
            a_, b_ = int(T_C), int(t_end)                     # the change itself, from the start of the ramp to its end (not a window of the protocol)
            ramp_cov = 1.0 - d["ts_miss"][:, :, a_:b_].sum(axis=(0, 2)) / np.maximum(d["ts_sc"][:, :, a_:b_].sum(axis=(0, 2)), 1)
            cell["methods"][m] = dict(
                coverage=cov.mean(axis=0).tolist(),                      # (4, 3, 4)
                coverage_sd=cov.std(axis=0, ddof=1).tolist(),
                radius=width.tolist(), radius_over_table_b=(width / ref[:, :, None]).tolist(),
                recovery_s=rec, recovery_ci=rec_ci, ramp_coverage=ramp_cov.tolist())
        res["cells"][c] = cell
    # primary decision, cell R10, heave rate, W1 (index 1) and W2 (index 2)
    covs = {m: coverage(data["R10"][m]) for m in METHODS}
    mean = {m: covs[m].mean(axis=0) for m in METHODS}
    h1 = {w: in_range(mean["P"][VZ, :, w]) for w in (1, 2)}
    H1 = h1[1] and h1[2]
    H2, h2_detail = {}, {}
    for b in ("B2", "Pf"):
        dev = np.abs(covs["P"][:, VZ, :, 1] - TARGET) - np.abs(covs[b][:, VZ, :, 1] - TARGET)         # (flights, 3 leads)
        det = []
        for j in range(len(LEADS)):
            m_, ci = boot_mean(dev[:, j], rng)
            det.append(dict(lead_s=DT * LEADS[j], diff=m_, ci=ci))
        h2_detail[b] = det
        H2[b] = all(x["ci"][1] < -H2_MARGIN for x in det)
    base_in = {b: in_range(mean[b][VZ, :, 1]) for b in ("B2", "Pf")}
    if H1 and H2["B2"] and H2["Pf"]:
        reading = "adaptation protects the coverage"
    elif not H1:
        reading = "the interval does not hold"
    elif base_in["B2"] or base_in["Pf"]:
        reading = "no advantage shown"
    else:
        reading = "mixed"
    covF = coverage(data["F10"]["P"]).mean(axis=0)
    f10 = in_range(covF[VZ, :, 1]) and in_range(covF[VZ, :, 2])
    res["primary"] = dict(cell="R10", channel="heave rate", H1=H1, H1_by_window={"W1": h1[1], "W2": h1[2]}, H2=H2, H2_detail=h2_detail,
                          baseline_in_range_W1=base_in, reading=reading, F10_check=bool(f10),
                          P_coverage_W1=mean["P"][VZ, :, 1].tolist(), P_coverage_W2=mean["P"][VZ, :, 2].tolist())
    # check 4 of the secondary outcomes: the late window against 0.90
    res["late_window"] = {c: {m: [float(x) for x in np.array(res["cells"][c]["methods"][m]["coverage"])[VZ, :, 3]] for m in METHODS} for c in CELLS}
    return res


def markdown(res, meta):
    P = res["primary"]
    f = lambda v: " / ".join("%.2f" % x for x in v)
    L = ["# Phase 6, part A: coverage of the interval when the sea changes\n",
         "200 flights of 300 s per cell and method, seeds %d to %d, the same flights for every method. Target 0.90; 'holds' means 0.85 to 0.95. "
         "Hashes: protocol %s, frozen code %s.\n" % (SEED0, SEED0 + NBLOCKS * BLOCK - 1, meta["protocol_sha256"][:12], meta["frozen_code_sha256"][:12]),
         "## Primary reading (cell R10, heave rate)\n",
         "**%s.**\n" % P["reading"],
         "- H1 (P holds at 0.5, 1.0 and 2.0 s in both W1 and W2): %s (W1 %s, W2 %s). Coverage of P: W1 %s, W2 %s." % (
             "yes" if P["H1"] else "no", "yes" if P["H1_by_window"]["W1"] else "no", "yes" if P["H1_by_window"]["W2"] else "no",
             f(P["P_coverage_W1"]), f(P["P_coverage_W2"]))]
    for b in ("B2", "Pf"):
        L.append("- H2 against %s (interval of the difference of deviations wholly below -0.05 at all leads in W1): %s. Baseline holds in W1: %s." % (
            b, "yes" if P["H2"][b] else "no", "yes" if P["baseline_in_range_W1"][b] else "no"))
        L.append("  Difference of `|coverage - 0.90|`, P minus %s, at 0.5 / 1.0 / 2.0 s: %s" % (
            b, "; ".join("%.3f (%.3f to %.3f)" % (x["diff"], x["ci"][0], x["ci"][1]) for x in P["H2_detail"][b])))
    L.append("- Check after the sea calms (cell F10, P holds in W1 and W2): %s.\n" % ("yes" if P["F10_check"] else "no"))
    for c, cell in res["cells"].items():
        L.append("## Cell %s: Hs %.1f to %.1f m, ramp %g s, heave rate\n" % (c, cell["hs_a"], cell["hs_b"], cell["ramp"]))
        L.append("Coverage at 0.5 / 1.0 / 2.0 s, then radius over the table of sea B at the same leads.\n")
        L.append("| Method | " + " | ".join(WNAME) + " | recovery after the ramp (s) at 0.5 / 1.0 / 2.0 s |")
        L.append("|---|" + "---|" * 5)
        for m in METHODS:
            r = cell["methods"][m]
            cols = []
            for w in range(4):
                cols.append("%s<br>%s" % (f([r["coverage"][VZ][j][w] for j in range(3)]), f([r["radius_over_table_b"][VZ][j][w] for j in range(3)])))
            rec = " / ".join("never" if not np.isfinite(v) else "%.0f" % v for v in r["recovery_s"])
            L.append("| %s | %s | %s |" % (m, " | ".join(cols), rec))
        L.append("")
        L.append("Coverage of the heave rate during the change itself (from %g s to %g s, at 0.5 / 1.0 / 2.0 s; descriptive, added after the run): " % (T_C, T_C + cell["ramp"])
                 + "; ".join("%s %s" % (m, f(cell["methods"][m]["ramp_coverage"])) for m in METHODS) + "\n")
        for ch, name in ((0, "heave"), (2, "roll"), (3, "pitch")):
            L.append("Coverage of %s at 0.5 / 1.0 / 2.0 s, W1 and W2: " % name + "; ".join(
                "%s %s and %s" % (m, f([cell["methods"][m]["coverage"][ch][j][1] for j in range(3)]), f([cell["methods"][m]["coverage"][ch][j][2] for j in range(3)]))
                for m in ("P", "Pf", "B2")) + "\n")
    return "\n".join(L) + "\n"


def main(outdir=OUT, nblocks=NBLOCKS):
    data, meta = load(outdir, nblocks)
    with open(os.path.join(outdir, "tables.json")) as fh:
        tables = json.load(fh)["tables"]
    res = analyse(data, tables)
    res["meta"] = meta
    with open(os.path.join(outdir, "e23_changing_coverage.json"), "w") as fh:
        json.dump(res, fh, indent=1)
    md = markdown(res, meta)
    with open(os.path.join(outdir, "e23_changing_coverage.md"), "w") as fh:
        fh.write(md)
    print(md[:2600])


if __name__ == "__main__":
    main()
