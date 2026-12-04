"""
train.py - fit the warm-start network on the GPU.

Input  : the 173-dimensional solver feature vector (gradient f, free response of the
         constrained rows, phase one-hot, deck distance).
Output : the 56 optimal input increments divided by the slew limit, so in [-1, 1].
The network is a plain ReLU MLP with a linear output; the solver clamps its output.

Usage:  python ml/train.py --archs 64x2,128x2,256x2,128x3 --epochs 40
"""
import argparse
import json
import os
import sys
import time

import numpy as np
import torch
import torch.nn as nn

HERE = os.path.dirname(os.path.abspath(__file__))
DU_MAX = 0.35
NF_F, NF_Y = 56, 112          # gradient block, constrained-row block
def is_train(trial):
    return ~(((trial >= 2201) & (trial <= 2400)) | ((trial >= 6201) & (trial <= 6400)) | (trial >= 8201))


def load(path):
    """Load one or several (comma separated) data sets; returns features, optimal
    solutions, the shifted-previous-solution input, trial ids, modes, iterations."""
    F_, Z_, S_, T_, M_, I_ = [], [], [], [], [], []
    for p in path.split(","):
        d = np.load(p)
        z, trial = d["z"], d["trial"]
        if "zs" in d.files:
            zs = d["zs"]
        else:
            zs = np.zeros_like(z)
            zs[1:, :-4] = z[:-1, 4:]
            zs[np.r_[True, trial[1:] != trial[:-1]]] = 0
        F_.append(d["feat"]); Z_.append(z); S_.append(zs); T_.append(trial); M_.append(d["mode"]); I_.append(d["iters"])
    return (np.concatenate(F_), np.concatenate(Z_), np.concatenate(S_), np.concatenate(T_),
            np.concatenate(M_), np.concatenate(I_))


def fit_scales(feat):
    """asinh scale per feature (median magnitude), then mean/std of the result."""
    n = NF_F + NF_Y
    scale = np.median(np.abs(feat[:, :n]), axis=0) + 1e-3
    t = np.arcsinh(feat[:, :n] / scale)
    mean = np.concatenate([t.mean(0), np.zeros(5)])
    std = np.concatenate([t.std(0) + 1e-6, np.ones(5)])
    return scale.astype(np.float32), mean.astype(np.float32), std.astype(np.float32)


def transform(feat, scale, mean, std):
    out = np.empty_like(feat, dtype=np.float32)
    n = NF_F + NF_Y
    out[:, :n] = np.arcsinh(feat[:, :n] / scale)
    out[:, n:] = feat[:, n:]
    out[:, -1] = np.clip(feat[:, -1], 0, 10) / 10.0
    return (out - mean) / std


def build(arch, nin, nout):
    width, depth = arch
    layers, d = [], nin
    for _ in range(depth):
        layers += [nn.Linear(d, width), nn.ReLU()]
        d = width
    layers.append(nn.Linear(d, nout))
    return nn.Sequential(*layers)


def parse_arch(s):
    w, d = s.split("x")
    return int(w), int(d)


def block_weights(device):
    k = torch.arange(14, dtype=torch.float32, device=device)
    w = torch.exp(-0.12 * k)
    w = (w / w.mean()).repeat_interleave(4)
    return w


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=os.path.join(HERE, "data", "expert.npz"))
    ap.add_argument("--archs", default="64x2,128x2,256x2,128x3")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=8192)
    ap.add_argument("--lr", type=float, default=2e-3)
    ap.add_argument("--tag", default="v1")
    ap.add_argument("--residual", type=int, default=1)
    ap.add_argument("--hard", type=float, default=10.0, help="extra weight of steps where the shifted solution is far off")
    a = ap.parse_args()

    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    print("device:", dev, torch.cuda.get_device_name(0) if dev.type == "cuda" else "")
    feat, z, zs, trial, mode, iters = load(a.data)
    tr = is_train(trial)
    scale, mean, std = fit_scales(feat[tr][::4])
    Xn = transform(feat, scale, mean, std)
    zs = (zs / DU_MAX).astype(np.float32)
    zt = (z / DU_MAX).astype(np.float32)
    shift_err = np.sqrt(((zt - zs) ** 2).mean(1))
    if a.residual:
        Xn = np.hstack([Xn, zs])
        Yn = zt - zs
    else:
        Yn = zt
    X = torch.from_numpy(Xn).to(dev)
    Y = torch.from_numpy(Yn.astype(np.float32)).to(dev)
    Zt = torch.from_numpy(zt).to(dev)
    Zs = torch.from_numpy(zs).to(dev)
    SW = torch.from_numpy(1.0 + a.hard * (shift_err > 0.3)).float().to(dev)
    HARD = torch.from_numpy(shift_err > 0.3).to(dev)
    itr = torch.from_numpy(np.where(tr)[0]).to(dev)
    iva = torch.from_numpy(np.where(~tr)[0]).to(dev)
    print(f"train {len(itr)}  val {len(iva)}  features {X.shape[1]}")
    bw = block_weights(dev)

    out_root = os.path.join(HERE, "runs", a.tag)
    os.makedirs(out_root, exist_ok=True)
    summary = {}
    for name in a.archs.split(","):
        arch = parse_arch(name)
        torch.manual_seed(0)
        net = build(arch, X.shape[1], Y.shape[1]).to(dev)
        opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-5)
        steps_per_epoch = (len(itr) + a.batch - 1) // a.batch
        sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=a.lr, total_steps=a.epochs * steps_per_epoch)
        t0 = time.time()
        for ep in range(a.epochs):
            net.train()
            perm = itr[torch.randperm(len(itr), device=dev)]
            for s in range(0, len(perm), a.batch):
                idx = perm[s:s + a.batch]
                pred = net(X[idx])
                loss = ((((pred - Y[idx]) ** 2) * bw).mean(1) * SW[idx]).mean()
                opt.zero_grad(set_to_none=True)
                loss.backward()
                opt.step()
                sched.step()
            if ep % 10 == 9 or ep == a.epochs - 1:
                net.eval()
                with torch.no_grad():
                    pv = torch.cat([net(X[iva[i:i + 65536]]) for i in range(0, len(iva), 65536)])
                    if a.residual:
                        pv = pv + Zs[iva]
                    pv = pv.clamp(-1, 1)
                    yv = Zt[iva]
                    rmse = ((pv - yv) ** 2).mean().sqrt().item()
                    rmse0 = ((pv[:, :4] - yv[:, :4]) ** 2).mean().sqrt().item()
                    h = HARD[iva]
                    rmse_hard = ((pv[h] - yv[h]) ** 2).mean().sqrt().item()
                    base_hard = ((Zs[iva][h] - yv[h]) ** 2).mean().sqrt().item()
                print(f"  {name:8s} epoch {ep + 1:3d}  loss {loss.item():.5f}  val rmse {rmse:.4f}  first-move {rmse0:.4f}  "
                      f"hard-steps {rmse_hard:.4f} (shift {base_hard:.4f})  ({time.time() - t0:.0f} s)", flush=True)
        net.eval()
        lin = [m for m in net if isinstance(m, nn.Linear)]
        params = {}
        for i, m in enumerate(lin):
            params[f"W{i}"] = m.weight.detach().cpu().numpy().astype(np.float32)
            params[f"b{i}"] = m.bias.detach().cpu().numpy().astype(np.float32)
        np.savez(os.path.join(out_root, f"net_{name}.npz"), scale=scale, mean=mean, std=std,
                 nlayers=len(lin), residual=np.array(bool(a.residual)), **params)
        npar = sum(p.numel() for p in net.parameters())
        summary[name] = dict(params=int(npar), val_rmse=rmse, first_move_rmse=rmse0, hard_rmse=rmse_hard,
                             train_s=time.time() - t0, macs=int(sum(m.weight.numel() for m in lin)))
    with open(os.path.join(out_root, "summary.json"), "w") as fh:
        json.dump(summary, fh, indent=1)
    print(json.dumps(summary, indent=1))


if __name__ == "__main__":
    main()
