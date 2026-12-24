"""
e22_changing_coverage.py - Phase 6, part A (PHASE6_PROTOCOL.md, sections 5 to 7): coverage of the 90 % interval of the R-AR forecast
when the sea changes during the flight. No landings.

Step 1 (tuning flights): the constant tables B4 from stationary flights of 300 s in Hs 1.0, 2.0 and 3.0 m, seeds 70000 to 70039.
Step 2 (the study): six cells, six methods, 200 flights of 300 s per cell and method, seeds 20000 to 20199, in blocks of 50 seeds.
Every flight is scored when each forecast falls due, in the windows of the protocol, for four channels and three leads.

Output: results/phase6/tables.json and results/phase6/partA/<cell>_<method>_b<k>.npz, one file per block, skipped if present, so the run can
be resumed. The analysis is e23_report_changing_coverage.py.
Usage:  python experiments/e22_changing_coverage.py [workers]
"""
import json
import os
import sys
import time
from multiprocessing import Pool

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)
from _meta import _sha, meta
from e12_screen3 import tuned
from landing.calibration import Calibrator, NAMES
from landing.changing import changing_deck, stationary_deck
from landing.forecast import make_forecaster

DT, N_STEPS, T_END = 0.1, 20, 300.0
N_T = int(round(T_END / DT))
LEADS = (5, 10, 20)                                  # steps: 0.5, 1.0 and 2.0 s
WINDOWS = ((0.0, 15.0), (25.0, 45.0), (45.0, 85.0), (185.0, 300.0))        # W0 to W3 of the protocol, on the target time
T_C = 15.0
SEAS = {1.0: 5.0, 2.0: 7.0, 3.0: 8.7}                # Hs: peak period
CELLS = {                                            # name: (hs A, hs B, ramp)
    "R10": (1.0, 3.0, 10.0), "F10": (3.0, 1.0, 10.0),
    "R60": (1.0, 3.0, 60.0), "F60": (3.0, 1.0, 60.0),
    "M10": (2.0, 3.0, 10.0), "M10f": (3.0, 2.0, 10.0),
}
METHODS = ("P", "Pw", "Pf", "B2", "B4old", "B4new")
TUNE_SEEDS = list(range(70000, 70040))
SEED0, BLOCK, NBLOCKS = 20000, 50, 4
META_KW = dict(protocol="PHASE6_PROTOCOL.md", phase3=True)
OUT = os.path.join(ROOT, "results", "phase6")


def method_spec(method, T, cell=None, tables=None):
    aci = dict(method="aci", alpha=0.10, gamma=T["gamma"])
    if method == "P":
        return aci
    if method == "Pw":
        return dict(aci, W=300)
    if method == "Pf":
        return dict(aci, gamma=0.0)
    if method == "B2":
        return dict(method="gauss", alpha=0.10)
    hs_a, hs_b, _ = CELLS[cell]
    hs = hs_a if method == "B4old" else hs_b
    return dict(method="const", table=tables[str(hs)])


class _LogCal(Calibrator):
    """The calibrator, with a record of the radius issued at every step."""

    def observe(self, t, state):
        self._k = int(round(t / DT))
        super().observe(t, state)

    def _issue(self, pred):
        rad = super()._issue(pred)
        if self.flight and hasattr(self, "rad_issue"):
            self.rad_issue[self._k] = rad[[h - 1 for h in LEADS], :]
        return rad


def run_flight(spec, deck, seed):
    """Flight of T_END s. Returns the miss, scored and radius records indexed by TARGET step, shape (N_T, 4 channels, 3 leads)."""
    tt = np.arange(N_T) * DT
    D = deck.deck_state(tt)
    base = make_forecaster(dict(kind="ar"), deck, seed)
    cal = _LogCal(base, deck, seed, spec, n=N_STEPS, dt=DT, forecaster_spec=dict(kind="ar"))
    cal.rad_issue = np.zeros((N_T, len(LEADS), 4))
    miss = np.zeros((N_T, 4, len(LEADS)), np.int8)
    scored = np.zeros((N_T, 4, len(LEADS)), np.int8)
    update = cal.est.update

    def logged(h, c, reg, err, m):
        if cal.flight and (h + 1) in LEADS:
            j = LEADS.index(h + 1)
            miss[cal._k, c, j] = m
            scored[cal._k, c, j] = 1
        update(h, c, reg, err, m)

    cal.est.update = logged
    for k in range(N_T):
        cal.observe(tt[k], D[k])
        cal.predict(tt[k], N_STEPS, DT)
    rad = np.zeros((N_T, 4, len(LEADS)))                 # the radius issued h steps before the target step
    for j, h in enumerate(LEADS):
        rad[h:, :, j] = cal.rad_issue[:N_T - h, j, :]
    return miss, scored, rad, cal.summary()


def summarise(miss, scored, rad):
    """Per flight: counts in the four windows, and one-second bins of the heave rate."""
    nw = len(WINDOWS)
    w_sc = np.zeros((4, len(LEADS), nw), np.int32)
    w_ms = np.zeros_like(w_sc)
    w_rad = np.zeros((4, len(LEADS), nw))
    for w, (a, b) in enumerate(WINDOWS):
        s0, s1 = int(round(a / DT)), int(round(b / DT))
        w_sc[:, :, w] = scored[s0:s1].sum(axis=0)
        w_ms[:, :, w] = miss[s0:s1].sum(axis=0)
        w_rad[:, :, w] = (rad[s0:s1] * scored[s0:s1]).sum(axis=0)
    nb = int(T_END)
    per = int(round(1.0 / DT))
    ts_sc = scored[:, 1, :].reshape(nb, per, len(LEADS)).sum(axis=1).T          # (3 leads, 300 s), heave rate
    ts_ms = miss[:, 1, :].reshape(nb, per, len(LEADS)).sum(axis=1).T
    return w_sc, w_ms, w_rad, ts_sc.astype(np.int16), ts_ms.astype(np.int16)


def flight_job(args):
    kind, cell, method, seed, spec = args
    if kind == "tune":
        hs = cell
        deck = stationary_deck(seed, hs, SEAS[hs])
        miss, scored, rad, summ = run_flight(spec, deck, seed)
        return (kind, cell, method, seed, np.array(summ["radius_mean"]))
    hs_a, hs_b, ramp = CELLS[cell]
    deck = changing_deck(seed, (hs_a, SEAS[hs_a]), (hs_b, SEAS[hs_b]), T_C, ramp)
    miss, scored, rad, _ = run_flight(spec, deck, seed)
    return (kind, cell, method, seed, summarise(miss, scored, rad))


def tuning_tables(workers, T, outdir):
    path = os.path.join(outdir, "tables.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)["tables"]
    spec = method_spec("P", T)
    jobs = [("tune", hs, "P", s, spec) for hs in SEAS for s in TUNE_SEEDS]
    t0 = time.time()
    with Pool(workers) as p:
        res = p.map(flight_job, jobs, chunksize=1)
    tables = {str(hs): np.mean([r[4] for r in res if r[1] == hs], axis=0).tolist() for hs in SEAS}
    with open(path, "w") as f:
        json.dump(dict(meta=_meta(), seeds=[TUNE_SEEDS[0], TUNE_SEEDS[-1]], flights_per_sea=len(TUNE_SEEDS), tables=tables,
                       wall_s=time.time() - t0), f, indent=1)
    print("tuning tables written (%d flights, %.0f s)" % (len(jobs), time.time() - t0), flush=True)
    return tables


def _meta():
    m = meta(**META_KW)
    m["changing_code_sha256"] = _sha([os.path.join(ROOT, "landing", "changing.py")])
    return m


def run(workers=18, block=BLOCK, nblocks=NBLOCKS, seed0=SEED0, outdir=OUT):
    T = tuned()
    os.makedirs(os.path.join(outdir, "partA"), exist_ok=True)
    tables = tuning_tables(workers, T, outdir)
    m = _meta()
    for k in range(nblocks):
        seeds = list(range(seed0 + k * block, seed0 + (k + 1) * block))
        todo = [(c, mt) for c in CELLS for mt in METHODS
                if not os.path.exists(os.path.join(outdir, "partA", "%s_%s_b%d.npz" % (c, mt, k)))]
        if not todo:
            print("block %d exists, skipped" % k, flush=True)
            continue
        jobs = [("chg", c, mt, s, method_spec(mt, T, c, tables)) for c, mt in todo for s in seeds]
        t0 = time.time()
        got = {}
        with Pool(workers) as p:
            for kind, c, mt, s, r in p.imap_unordered(flight_job, jobs, chunksize=1):
                got.setdefault((c, mt), {})[s] = r
        for (c, mt), d in got.items():
            rows = [d[s] for s in seeds]
            np.savez_compressed(os.path.join(outdir, "partA", "%s_%s_b%d.npz" % (c, mt, k)),
                                seeds=np.array(seeds), win_sc=np.stack([r[0] for r in rows]), win_miss=np.stack([r[1] for r in rows]),
                                win_rad=np.stack([r[2] for r in rows]), ts_sc=np.stack([r[3] for r in rows]),
                                ts_miss=np.stack([r[4] for r in rows]), meta=np.array(json.dumps(m)),
                                names=np.array(NAMES), leads_s=np.array([DT * h for h in LEADS]), windows=np.array(WINDOWS))
        print("block %d: %d flights in %.0f s" % (k, len(jobs), time.time() - t0), flush=True)


if __name__ == "__main__":
    run(workers=int(sys.argv[1]) if len(sys.argv) > 1 else 18)
