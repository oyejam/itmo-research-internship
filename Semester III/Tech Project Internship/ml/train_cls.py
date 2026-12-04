"""
train_cls.py - predict which of the 56 input-increment bounds are active.

Each variable is classified as lower bound (0), free (1) or upper bound (2). The
inputs are the solver features plus the previous solution shifted by one step and
its bound pattern. The quantity of interest is the number of wrongly classified
variables per step, compared with simply reusing the shifted bound pattern.

Usage:  python ml/train_cls.py --archs 256x2,256x3 --epochs 120
"""
import argparse
import json
import os
import time

import numpy as np
import torch
import torch.nn as nn

import train as T

HERE = os.path.dirname(os.path.abspath(__file__))
TOL = 0.999


def classes(zn):
    c = np.ones(zn.shape, np.int64)
    c[zn <= -TOL] = 0
    c[zn >= TOL] = 2
    return c


def shift_blocks(a, trial, fill):
    out = np.full_like(a, fill)
    out[1:, :-4] = a[:-1, 4:]
    out[np.r_[True, trial[1:] != trial[:-1]]] = fill
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data", "expert.npz"))
    ap.add_argument("--archs", default="256x2,256x3")
    ap.add_argument("--epochs", type=int, default=120)
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--lr", type=float, default=1e-3)
    ap.add_argument("--hard", type=float, default=10.0)
    ap.add_argument("--tag", default="c1")
    a = ap.parse_args()

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    feat, z, _zs, trial, mode, iters = T.load(a.data)
    zn = (z / T.DU_MAX).astype(np.float32)
    cls = classes(zn)
    zs = shift_blocks(zn, trial, 0.0)
    cs = shift_blocks(cls, trial, 1)
    tr = T.is_train(trial)
    scale, mean, std = T.fit_scales(feat[tr][::4])
    Xn = np.hstack([T.transform(feat, scale, mean, std), zs, (cs - 1).astype(np.float32)])
    mism_shift = (cs != cls).sum(1)
    hard = mism_shift > 6
    X = torch.from_numpy(Xn).to(dev)
    C = torch.from_numpy(cls).to(dev)
    CS = torch.from_numpy(cs).to(dev)
    itr = torch.from_numpy(np.where(tr)[0]).to(dev)
    iva = torch.from_numpy(np.where(~tr)[0]).to(dev)
    SW = torch.from_numpy(1.0 + a.hard * hard).float().to(dev)
    HARD = torch.from_numpy(hard).to(dev)
    print(f"train {len(itr)} val {len(iva)}  mean mismatches of reused pattern: all {mism_shift.mean():.2f}, "
          f"hard steps share {hard.mean():.3f}")
    out_root = os.path.join(HERE, "runs", a.tag)
    os.makedirs(out_root, exist_ok=True)
    summary = {}
    for name in a.archs.split(","):
        arch = T.parse_arch(name)
        torch.manual_seed(0)
        net = T.build(arch, X.shape[1], 56 * 3).to(dev)
        opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-5)
        spe = (len(itr) + a.batch - 1) // a.batch
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.epochs * spe)
        ce = nn.CrossEntropyLoss(reduction="none")
        t0 = time.time()
        for ep in range(a.epochs):
            net.train()
            perm = itr[torch.randperm(len(itr), device=dev)]
            for s in range(0, len(perm), a.batch):
                idx = perm[s:s + a.batch]
                lg = net(X[idx]).view(-1, 56, 3)
                loss = (ce(lg.reshape(-1, 3), C[idx].reshape(-1)).view(-1, 56).mean(1) * SW[idx]).mean()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                sched.step()
            if ep % 20 == 19 or ep == a.epochs - 1:
                net.eval()
                with torch.no_grad():
                    pred = torch.cat([net(X[iva[i:i + 65536]]).view(-1, 56, 3).argmax(2)
                                      for i in range(0, len(iva), 65536)])
                    mis = (pred != C[iva]).sum(1).float()
                    mis_s = (CS[iva] != C[iva]).sum(1).float()
                    h = HARD[iva]
                print(f"  {name:8s} ep {ep + 1:3d} loss {loss.item():.4f}  mismatches/step: net {mis.mean():.3f} "
                      f"(reuse {mis_s.mean():.3f})   hard steps: net {mis[h].mean():.2f} (reuse {mis_s[h].mean():.2f})  "
                      f"({time.time() - t0:.0f} s)", flush=True)
        lin = [m for m in net if isinstance(m, nn.Linear)]
        params = {}
        for i, m in enumerate(lin):
            params[f"W{i}"] = m.weight.detach().cpu().numpy().astype(np.float32)
            params[f"b{i}"] = m.bias.detach().cpu().numpy().astype(np.float32)
        np.savez(os.path.join(out_root, f"cls_{name}.npz"), scale=scale, mean=mean, std=std, nlayers=len(lin), **params)
        summary[name] = dict(mismatch_net=mis.mean().item(), mismatch_reuse=mis_s.mean().item(),
                             hard_net=mis[h].mean().item(), hard_reuse=mis_s[h].mean().item())
    json.dump(summary, open(os.path.join(out_root, "summary.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
