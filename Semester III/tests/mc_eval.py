"""
mc_eval.py - Monte Carlo closed-loop evaluation of the MPC solver variants (SIL).

Each trial uses the Semester II recipe: UAV start at (-42, -18, 2) m plus
N(0, 5^2) / N(0, 3^2) m offsets, wave phase set by the trial index. Success means
LANDED, position deviation < 1 m and |vertical velocity| < 1.2 m/s.

Usage:  python tests/mc_eval.py <experiment> [--trials 100] [--workers 20]
Experiments: warmstart | caps | precision
Results are written to Semester III/results/<experiment>.json
"""
import argparse
import json
import os
import sys
import time
from multiprocessing import Pool

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "oracle"))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "..", "ml"))
import mpc_oracle as O
import fastlib as F
import netlib

RESULTS = os.path.join(HERE, "..", "results")
_ctx = {}
_nets = {}


def get_cls(path):
    if ("cls", path) not in _nets:
        _nets[("cls", path)] = netlib.ClsNet(path)
    return _nets[("cls", path)]


def get_net(path):
    if path not in _nets:
        _nets[path] = netlib.Net(path)
    return _nets[path]


def _setup(N=F.N):
    if N not in _ctx:
        p = O.default_params()
        p["mpc"]["N"] = N
        model = O.build_model(p)
        _ctx[N] = dict(p=p, model=model, pred=O.build_prediction(model, p))
    c = _ctx[N]
    return c["p"], c["model"], c["pred"]


class OracleSolver:
    """Python reference controllers (paper-faithful soft QP or condensed QP)."""

    def __init__(self, N, variant):
        self.N, self.variant = N, variant
        self.p, self.model, self.pred = _setup(N)

    def reset(self):
        pass

    def step(self, x, uPrev, ref, mode, dd, maxIter=0):
        fn = O.solve_full_soft_qp if self.variant == "full" else O.solve_condensed_qp
        self.last_iters = 0
        return fn(self.p, self.pred, x, uPrev, ref, mode, dd)

    def stats(self):
        return np.zeros(8, np.int64)


def limit_reference(ref, x, vlim, vzlim, Ts=0.1):
    """Reference limiter: no reference point further than the vehicle can travel at
    speed vlim (horizontal) / vzlim (vertical) within the prediction time."""
    r = ref.reshape(-1, 12).copy()
    for k in range(r.shape[0]):
        reach = (k + 1) * Ts
        dxy = r[k, 0:2] - x[0:2]
        n = np.linalg.norm(dxy)
        if vlim and n > vlim * reach:
            r[k, 0:2] = x[0:2] + dxy * (vlim * reach / n)
        if vzlim:
            dz = r[k, 2] - x[2]
            lim = vzlim * reach
            r[k, 2] = x[2] + max(-lim, min(lim, dz))
    return r.reshape(-1)


def make_solver(cfg):
    if cfg["kind"] == "oracle":
        return OracleSolver(cfg.get("N", F.N), cfg["variant"])
    if cfg["kind"] == "baseline":
        return F.Baseline()
    return F.Fast(bits=cfg.get("bits", 64), ws=cfg.get("ws", F.WS_PREV),
                  scale=cfg.get("scale", 1.0), cache=cfg.get("cache", 1),
                  rho=cfg.get("rho", 0.0), margin=cfg.get("margin", 1.0), outer=cfg.get("outer", 12),
                  snap=cfg.get("snap", 0.97), pdas_after=cfg.get("pdas_after", -1),
                  pdas_passes=cfg.get("pdas_passes", 8), best_tau=cfg.get("best_tau", 0.0))


def run_trial(args):
    cfg, trial = args
    p, model, _ = _setup(cfg.get("N", F.N))
    rng = np.random.RandomState(trial)
    x = np.zeros(12)
    x[0:3] = [-42 + 5 * rng.randn(), -18 + 3 * rng.randn(), 2.0]
    solver = make_solver(cfg)
    solver.reset()
    cap = cfg.get("cap", 0)
    sm = O.StateMachine(p)
    nu = 4
    uPrev = np.zeros(nu)
    umin = (p["uav"]["minOmegaSq"] - 1) * np.ones(nu)
    umax = (p["uav"]["maxOmegaSq"] - 1) * np.ones(nu)
    own_z = None
    steps = []
    peak = np.zeros(4)            # max |roll,pitch|, |vxy|, |vz|, |rates|
    last = solver.stats()
    t = 0.0
    xs, usvs, mode = None, None, "GET_ALTITUDE"
    for k in range(p["sim"]["maxSteps"]):
        t = k * p["sim"]["dt"]
        usv = O.gerstner_usv(t, p, trial)
        mode = sm.update(t, x, usv)
        xs, usvs = x.copy(), usv["fullState"].copy()
        if mode == "LANDED":
            break
        dd = x[2] - usv["position"][2]
        ref = O.reference_trajectory(x, O.usv_prediction(t, p, trial), mode, p).reshape(-1)
        if cfg.get("vlim") or cfg.get("vzlim"):
            ref = limit_reference(ref, x, cfg.get("vlim"), cfg.get("vzlim"))
        if cfg.get("cap_modes") is None or mode in cfg["cap_modes"]:
            mi = cap
        else:
            mi = 0
        net_macs = 0
        if cfg.get("cls"):
            cn = get_cls(cfg["cls"])
            net_macs = cn.macs
            solver.prepare(x, uPrev, ref, mode, dd)
            solver.set_flags(cn(solver.features(), solver.shifted()))
            du = solver.solve(mi)
        elif cfg.get("net"):
            net = get_net(cfg["net"])
            net_macs = net.macs
            solver.prepare(x, uPrev, ref, mode, dd)
            if cfg.get("policy_only"):
                zs = (np.concatenate([own_z[4:], np.zeros(4, np.float32)]) if own_z is not None
                      else np.zeros(F.NDU, np.float32))
                z0 = net(solver.features(), zs)
                own_z = z0
                du = z0[:4].astype(float)
                solver.last_iters = 0
            else:
                z0 = net(solver.features(), solver.shifted())
                solver.set_z0(z0)
                du = solver.solve(mi)
        else:
            du = solver.step(x, uPrev, ref, mode, dd, mi)
        now = solver.stats()
        row = [F.MODE_CODE[mode], solver.last_iters] + list(now - last)
        row[2] += net_macs
        steps.append(row)
        last = now
        uPrev = np.clip(uPrev + du, umin, umax)
        x = model["A"] @ x + model["B"] @ uPrev
        x[5] = (x[5] + np.pi) % (2 * np.pi) - np.pi
        peak = np.maximum(peak, [np.degrees(np.abs(x[3:5]).max()), np.abs(x[6:8]).max(),
                                 abs(x[8]), np.abs(x[9:12]).max()])

    def wrap(a):
        return (a + np.pi) % (2 * np.pi) - np.pi
    pos = float(np.linalg.norm(xs[0:2] - usvs[0:2]))
    vv = float(xs[8] - usvs[8])
    landed = (mode == "LANDED")
    return dict(trial=trial, landed=landed,
                success=bool(landed and pos < 1.0 and abs(vv) < 1.2),
                pos=pos, vvert=vv,
                roll=float(np.degrees(abs(wrap(xs[3] - usvs[3])))),
                pitch=float(np.degrees(abs(wrap(xs[4] - usvs[4])))),
                yaw=float(np.degrees(abs(wrap(xs[5] - usvs[5])))),
                t=float(t), peak=peak, steps=np.array(steps, np.int64))


def summarize(res):
    ok = [r for r in res if r["success"]]
    S = np.concatenate([r["steps"] for r in res])      # mode, iters, mac, div, sqrt, iters2, refac, app, del, fail
    it = S[:, 1]
    mac = S[:, 2]
    land = S[:, 0] >= 4
    d = dict(
        n=len(res), success=len(ok) / len(res),
        pos_mean=float(np.mean([r["pos"] for r in ok])) if ok else None,
        pos_p95=float(np.percentile([r["pos"] for r in ok], 95)) if ok else None,
        vvert_abs=float(np.mean([abs(r["vvert"]) for r in ok])) if ok else None,
        roll=float(np.mean([r["roll"] for r in ok])) if ok else None,
        pitch=float(np.mean([r["pitch"] for r in ok])) if ok else None,
        t_td=float(np.mean([r["t"] for r in ok])) if ok else None,
        iters_mean=float(it.mean()), iters_p99=float(np.percentile(it, 99)), iters_max=int(it.max()),
        mac_mean=float(mac.mean()), mac_p99=float(np.percentile(mac, 99)), mac_max=int(mac.max()),
        mac_landing_mean=float(mac[land].mean()) if land.any() else None,
        mac_landing_max=int(mac[land].max()) if land.any() else None,
        div_mean=float(S[:, 3].mean()), sqrt_mean=float(S[:, 4].mean()),
        refactor_per_step=float(S[:, 6].mean()), fails=int(S[:, 9].sum()),
        steps=int(len(S)))
    P = np.array([r["peak"] for r in res])
    d.update(peak_rp_deg_p50=float(np.median(P[:, 0])), peak_rp_deg_max=float(P[:, 0].max()),
             peak_vxy_max=float(P[:, 1].max()), peak_vz_max=float(P[:, 2].max()),
             peak_rate_max=float(P[:, 3].max()),
             viol_rate=float(np.mean((P[:, 0] > 45.5) | (P[:, 1] > 8.1) | (P[:, 2] > 4.1) | (P[:, 3] > 2.05))))
    return d


def run_config(cfg, trials, workers, first=1):
    t0 = time.time()
    with Pool(workers) as pool:
        res = pool.map(run_trial, [(cfg, i) for i in range(first, first + trials)], chunksize=2)
    out = summarize(res)
    out["wall_s"] = time.time() - t0
    return out, res


def table(rows, cols):
    head = f"{'config':34s}" + "".join(f"{c[1]:>{c[2]}s}" for c in cols)
    print(head)
    for name, d in rows:
        line = f"{name:34s}"
        for key, _, w, fmt in [(c[0], c[1], c[2], c[3]) for c in cols]:
            v = d.get(key)
            line += f"{(fmt % v) if v is not None else 'n/a':>{w}s}"
        print(line)


CCOLS = [("success", "succ", 7, "%.2f"), ("pos_mean", "pos[m]", 8, "%.3f"),
         ("peak_rp_deg_p50", "rp_p50", 8, "%.0f"), ("peak_rp_deg_max", "rp_max", 8, "%.0f"),
         ("peak_vxy_max", "vxy_max", 9, "%.1f"), ("peak_rate_max", "rate_max", 10, "%.1f"),
         ("viol_rate", "viol", 6, "%.2f"), ("t_td", "t_td", 7, "%.1f"),
         ("iters_mean", "it_mean", 9, "%.1f"), ("iters_max", "it_max", 8, "%d")]

COLS = [("success", "succ", 7, "%.2f"), ("pos_mean", "pos[m]", 8, "%.3f"), ("pos_p95", "p95", 7, "%.3f"),
        ("roll", "roll", 6, "%.2f"), ("pitch", "pitch", 7, "%.2f"),
        ("iters_mean", "it_mean", 9, "%.1f"), ("iters_p99", "it_p99", 8, "%.0f"), ("iters_max", "it_max", 8, "%d"),
        ("mac_mean", "kMAC_mean", 11, "%.1f"), ("mac_max", "kMAC_max", 10, "%.0f"), ("fails", "fails", 6, "%d")]


def scale_k(d):
    d = dict(d)
    for k in ("mac_mean", "mac_p99", "mac_max", "mac_landing_mean", "mac_landing_max"):
        if d.get(k) is not None:
            d[k] = d[k] / 1000.0
    return d


EXPERIMENTS = {
    "pdas": [("constrained, primal only", dict(kind="fast", bits=64, ws=F.WS_SHIFT, rho=1e5, margin=0.7, cap=4000))] +
            [("constrained, block pass after %d" % k,
              dict(kind="fast", bits=64, ws=F.WS_SHIFT, rho=1e5, margin=0.7, cap=4000, pdas_after=k, pdas_passes=p))
             for k, p in ((0, 8), (2, 8), (4, 8), (8, 8), (16, 8), (4, 4), (4, 16))] +
            [("unconstrained, primal only", dict(kind="fast", bits=64, ws=F.WS_SHIFT, cap=4000))] +
            [("unconstrained, block after %d" % k, dict(kind="fast", bits=64, ws=F.WS_SHIFT, cap=4000, pdas_after=k))
             for k in (0, 4, 8)],
    "tau": [("tau=%g cap=%s" % (tau, "full" if c == 4000 else c),
             dict(kind="fast", bits=64, ws=F.WS_BEST, rho=1e5, margin=0.7, cap=c, best_tau=tau,
                  net="ml/runs/r3/net_256x2.npz"))
            for tau in (0.0, 0.05, 0.2, 1.0, 5.0) for c in (20, 40, 4000)],
    "cls": [("shift cap=%s" % ("full" if c == 4000 else c), dict(kind="fast", bits=64, ws=F.WS_SHIFT, rho=1e5, margin=0.7, cap=c))
            for c in (10, 20, 40, 100, 4000)] +
           [("predicted active set cap=%s" % ("full" if c == 4000 else c),
             dict(kind="fast", bits=64, ws=F.WS_FLAGS, rho=1e5, margin=0.7, cap=c, cls="ml/runs/c1/cls_256x3.npz"))
            for c in (10, 20, 40, 100, 4000)],
    "backoff": [("net cap=%d margin=%.1f" % (c, mg),
                 dict(kind="fast", bits=64, ws=F.WS_BEST, rho=1e5, margin=mg, cap=c, net="ml/runs/r3/net_256x2.npz"))
                for c in (2, 5, 10, 20) for mg in (0.7, 0.6, 0.5, 0.4)],
    "reference": [
        ("paper QP, soft constraints, N=20", dict(kind="oracle", variant="full", N=20)),
        ("paper QP, soft constraints, N=14", dict(kind="oracle", variant="full", N=14)),
        ("condensed QP, no constraints (Sem III)", dict(kind="fast", bits=64, ws=F.WS_SHIFT)),
        ("condensed QP + penalty (1e5, 0.7)", dict(kind="fast", bits=64, ws=F.WS_SHIFT, rho=1e5, margin=0.7, cap=4000)),
    ],
    "constrained": [("unconstrained (as before)", dict(kind="fast", bits=64, ws=F.WS_SHIFT))] +
                   [("penalty rho=%.0e margin=%.1f" % (r, mg), dict(kind="fast", bits=64, ws=F.WS_SHIFT, rho=r, margin=mg))
                    for r, mg in ((1e4, 0.7), (1e5, 0.8), (1e5, 0.7), (1e5, 0.6), (1e6, 0.7))],
    "constraints": [("no limiter" if not v else "limiter v=%g vz=%g" % (v, vz),
                     dict(kind="fast", bits=64, ws=F.WS_SHIFT, vlim=v, vzlim=vz))
                    for v, vz in ((None, None), (8, 4), (5, 3), (4, 2), (3, 2), (2, 1.5), (1.5, 1))],
    "warmstart": [
        ("baseline (form H, prev start)", dict(kind="baseline")),
        ("fast64 prev start", dict(kind="fast", bits=64, ws=F.WS_PREV)),
        ("fast64 prev start, no factor cache", dict(kind="fast", bits=64, ws=F.WS_PREV, cache=0)),
        ("fast64 shifted start", dict(kind="fast", bits=64, ws=F.WS_SHIFT)),
        ("fast64 cold start", dict(kind="fast", bits=64, ws=F.WS_COLD)),
    ],
    "caps": [("fast64 shift cap=%s" % (c or "none"), dict(kind="fast", bits=64, ws=F.WS_SHIFT, cap=c))
             for c in (1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 0)] +
            [("fast64 prev  cap=%s" % (c or "none"), dict(kind="fast", bits=64, ws=F.WS_PREV, cap=c))
             for c in (2, 4, 8, 16, 0)],
    "precision": [
        ("fast64 shift, FAA x1", dict(kind="fast", bits=64, ws=F.WS_SHIFT)),
        ("fast32 shift, FAA x1", dict(kind="fast", bits=32, ws=F.WS_SHIFT)),
        ("fast32 shift, FAA x0.3", dict(kind="fast", bits=32, ws=F.WS_SHIFT, scale=0.3)),
        ("fast32 shift, FAA x0.1", dict(kind="fast", bits=32, ws=F.WS_SHIFT, scale=0.1)),
        ("fast32 shift, FAA x0.03", dict(kind="fast", bits=32, ws=F.WS_SHIFT, scale=0.03)),
        ("fast64 shift, FAA x0.1", dict(kind="fast", bits=64, ws=F.WS_SHIFT, scale=0.1)),
    ],
}


def learned_experiment(net, caps=(2, 5, 10, 20, 40, 100, 4000), snap=0.97):
    ex = [("shift   cap=%s" % ("full" if c == 4000 else c),
           dict(kind="fast", bits=64, ws=F.WS_SHIFT, rho=1e5, margin=0.7, cap=c)) for c in caps]
    ex += [("net     cap=%s" % ("full" if c == 4000 else c),
            dict(kind="fast", bits=64, ws=F.WS_EXT, rho=1e5, margin=0.7, cap=c, net=net, snap=snap)) for c in caps]
    ex += [("best-of-two cap=%s" % ("full" if c == 4000 else c),
            dict(kind="fast", bits=64, ws=F.WS_BEST, rho=1e5, margin=0.7, cap=c, net=net)) for c in caps]
    ex += [("net only (no solve)", dict(kind="fast", bits=64, ws=F.WS_EXT, rho=1e5, margin=0.7, net=net,
                                         policy_only=True, snap=snap))]
    return ex


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("experiment", choices=sorted(EXPERIMENTS) + ["learned"])
    ap.add_argument("--net", default=None)
    ap.add_argument("--first", type=int, default=1)
    ap.add_argument("--snap", type=float, default=0.97)
    ap.add_argument("--dump", action="store_true", help="also save per-trial and per-step arrays")
    ap.add_argument("--tag", default="")
    ap.add_argument("--trials", type=int, default=100)
    ap.add_argument("--workers", type=int, default=20)
    a = ap.parse_args()
    os.makedirs(RESULTS, exist_ok=True)
    rows = []
    exps = learned_experiment(a.net, snap=a.snap) if a.experiment == "learned" else EXPERIMENTS[a.experiment]
    for name, cfg in exps:
        d, res = run_config(cfg, a.trials, a.workers, a.first)
        rows.append((name, scale_k(d)))
        if a.dump:
            safe = "".join(ch if ch.isalnum() else "_" for ch in name)
            np.savez_compressed(os.path.join(RESULTS, f"{a.experiment}{a.tag}__{safe}.npz"),
                                trial=[r["trial"] for r in res], success=[r["success"] for r in res],
                                pos=[r["pos"] for r in res], t=[r["t"] for r in res],
                                roll=[r["roll"] for r in res], pitch=[r["pitch"] for r in res],
                                peak=np.array([r["peak"] for r in res]),
                                steps=np.concatenate([r["steps"] for r in res]),
                                nsteps=[len(r["steps"]) for r in res])
        print(f"  done {name}  ({d['wall_s']:.1f} s)", flush=True)
    print()
    table(rows, CCOLS if a.experiment.startswith("constr") or a.experiment in ("learned", "pdas", "backoff") else COLS)
    with open(os.path.join(RESULTS, a.experiment + a.tag + ".json"), "w") as fh:
        json.dump({n: d for n, d in rows}, fh, indent=1)


if __name__ == "__main__":
    main()
