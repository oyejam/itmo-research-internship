"""numpy inference for the warm-start network (same arithmetic the C++ port uses)."""
import numpy as np

DU_MAX = 0.35
NF_BLOCK = 168            # gradient block + constrained-row block (asinh-scaled)


class Net:
    def __init__(self, path):
        d = np.load(path)
        self.scale, self.mean, self.std = d["scale"], d["mean"], d["std"]
        n = int(d["nlayers"])
        self.W = [d[f"W{i}"].astype(np.float32) for i in range(n)]
        self.b = [d[f"b{i}"].astype(np.float32) for i in range(n)]
        self.macs = int(sum(w.size for w in self.W))
        self.residual = bool(d["residual"]) if "residual" in d.files else False

    def __call__(self, feat, zshift=None):
        t = np.empty(feat.shape[-1], np.float32)
        t[:NF_BLOCK] = np.arcsinh(feat[:NF_BLOCK] / self.scale)
        t[NF_BLOCK:] = feat[NF_BLOCK:]
        t[-1] = min(max(feat[-1], 0.0), 10.0) / 10.0
        h = (t - self.mean) / self.std
        if self.residual:
            zs = zshift / DU_MAX
            h = np.concatenate([h, zs.astype(np.float32)])
        for i in range(len(self.W) - 1):
            h = np.maximum(self.W[i] @ h + self.b[i], 0.0)
        out = self.W[-1] @ h + self.b[-1]
        if self.residual:
            out = out + zs
        return np.clip(out, -1.0, 1.0) * DU_MAX


class ClsNet:
    """Active-set classifier: inputs as in train_cls.py, output one of -1/0/+1 per variable."""

    TOL = 0.999

    def __init__(self, path):
        d = np.load(path)
        self.scale, self.mean, self.std = d["scale"], d["mean"], d["std"]
        n = int(d["nlayers"])
        self.W = [d[f"W{i}"].astype(np.float32) for i in range(n)]
        self.b = [d[f"b{i}"].astype(np.float32) for i in range(n)]
        self.macs = int(sum(w.size for w in self.W))

    def __call__(self, feat, zshift):
        t = np.empty(feat.shape[-1], np.float32)
        t[:NF_BLOCK] = np.arcsinh(feat[:NF_BLOCK] / self.scale)
        t[NF_BLOCK:] = feat[NF_BLOCK:]
        t[-1] = min(max(feat[-1], 0.0), 10.0) / 10.0
        zs = (zshift / DU_MAX).astype(np.float32)
        cs = np.zeros(zs.shape, np.float32)
        cs[zs >= self.TOL] = 1.0
        cs[zs <= -self.TOL] = -1.0
        h = np.concatenate([(t - self.mean) / self.std, zs, cs])
        for i in range(len(self.W) - 1):
            h = np.maximum(self.W[i] @ h + self.b[i], 0.0)
        out = (self.W[-1] @ h + self.b[-1]).reshape(-1, 3)
        return (out.argmax(1) - 1).astype(np.int8)
