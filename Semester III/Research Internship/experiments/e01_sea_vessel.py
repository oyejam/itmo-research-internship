"""
e01_sea_vessel.py - validation of the sea and vessel models (Phase 1, step 1).

Writes results/phase1/e01_sea_vessel.json and figures/phase1_sea_*.png,
figures/phase1_rao.png, figures/phase1_deck_compare.png.

Run from the Research Internship folder:   python experiments/e01_sea_vessel.py
"""
import json
import os
import sys

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, ROOT)
from landing.sea import SeaState, jonswap, G
from landing.vessel import Vessel, catamaran, monohull, rao, natural_frequencies
from landing.paper_deck import GerstnerDeck

OUT = os.path.join(ROOT, "results", "phase1")
FIG = os.path.join(ROOT, "figures")
os.makedirs(OUT, exist_ok=True)
os.makedirs(FIG, exist_ok=True)
res = {}

# 1. spectrum of a long record against the target JONSWAP spectrum -----------------
hs, tp = 2.0, 7.0
sea = SeaState(hs, tp, mean_dir=np.deg2rad(30), seed=21, n_comp=200)
dt, T = 0.25, 6 * 3600.0
t = np.arange(0.0, T, dt)
eta = sea.elevation(t)
nseg = 36
seg = len(t) // nseg
w_axis = 2 * np.pi * np.fft.rfftfreq(seg, dt)
psd = np.zeros(len(w_axis))
win = np.hanning(seg)
for i in range(nseg):
    f = np.fft.rfft((eta[i * seg:(i + 1) * seg] - eta[i * seg:(i + 1) * seg].mean()) * win)
    psd += np.abs(f) ** 2
psd /= nseg
psd *= 2.0 * dt / np.sum(win ** 2) / (2 * np.pi)           # one-sided, in m^2 s/rad
m0 = np.trapezoid(psd, w_axis)
res["spectrum"] = dict(hs_target=hs, hs_from_record=float(4 * np.sqrt(np.var(eta))),
                       tp_target=tp, tp_from_record=float(2 * np.pi / w_axis[np.argmax(np.convolve(psd, np.ones(9) / 9, 'same'))]),
                       tz_spectral=float(sea.tz))
fig, ax = plt.subplots(figsize=(6.5, 3.6))
ax.plot(w_axis, psd, lw=0.8, label="record (6 h, averaged segments)")
ww = np.linspace(0.2, 4, 800)
ax.plot(ww, jonswap(ww, hs, tp), "k--", label="JONSWAP target")
ax.set_xlim(0.2, 3.0)
ax.set_xlabel("frequency (rad/s)")
ax.set_ylabel("S (m$^2$ s/rad)")
ax.legend()
fig.tight_layout()
fig.savefig(os.path.join(FIG, "phase1_sea_spectrum.png"), dpi=160)
plt.close(fig)

# 2. wave height distribution against Rayleigh ------------------------------------
up = np.where((eta[:-1] < 0) & (eta[1:] >= 0))[0]
H = np.array([eta[up[i]:up[i + 1]].max() - eta[up[i]:up[i + 1]].min() for i in range(len(up) - 1)])
hrms = np.sqrt(np.mean(H ** 2))
x = np.linspace(0, H.max(), 200)
exc = np.array([(H > v).mean() for v in x])
res["wave_heights"] = dict(n_waves=int(len(H)), h_mean=float(H.mean()), h_13=float(np.sort(H)[-len(H) // 3:].mean()),
                           rayleigh_h_mean=float(0.886 * hrms), h_max=float(H.max()))
fig, ax = plt.subplots(figsize=(6.5, 3.6))
ax.semilogy(x, exc, label="record")
ax.semilogy(x, np.exp(-(x / hrms) ** 2), "k--", label="Rayleigh")
ax.set_ylim(1e-4, 1.2)
ax.set_xlabel("wave height (m)")
ax.set_ylabel("exceedance probability")
ax.legend()
fig.tight_layout()
fig.savefig(os.path.join(FIG, "phase1_sea_heights.png"), dpi=160)
plt.close(fig)

# 3. directional spread -------------------------------------------------------------
big = SeaState(1.0, 6.0, mean_dir=np.deg2rad(40), spread=15.0, n_comp=4000, seed=1)
d = np.degrees(((big.theta - np.deg2rad(40) + np.pi) % (2 * np.pi)) - np.pi)
res["direction"] = dict(mean_deg=float(40 + np.average(d, weights=big.amp ** 2)),
                        std_deg=float(np.sqrt(np.average(d ** 2, weights=big.amp ** 2))))

# 4. RAO of both vessels -------------------------------------------------------------
w = np.linspace(0.3, 4.0, 400)
fig, axs = plt.subplots(1, 3, figsize=(10.5, 3.3))
for name, make, ls in (("catamaran", catamaran, "-"), ("monohull", monohull, "--")):
    vp = make()
    for mu, col in ((0.0, "C0"), (np.pi / 4, "C1"), (np.pi / 2, "C2")):
        h, r, p = rao(vp, w, np.full_like(w, mu))
        axs[0].plot(w, np.abs(h), ls, color=col)
        axs[1].plot(w, np.abs(r) / (w ** 2 / G), ls, color=col)
        axs[2].plot(w, np.abs(p) / (w ** 2 / G), ls, color=col)
axs[0].set_title("heave, m per m")
axs[1].set_title("roll / wave slope")
axs[2].set_title("pitch / wave slope")
for a in axs:
    a.set_xlabel("frequency (rad/s)")
    a.grid(alpha=0.3)
axs[0].plot([], [], "C0", label="head")
axs[0].plot([], [], "C1", label="45 deg")
axs[0].plot([], [], "C2", label="beam")
axs[0].plot([], [], "k-", label="catamaran")
axs[0].plot([], [], "k--", label="monohull")
axs[0].legend(fontsize=7)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "phase1_rao.png"), dpi=160)
plt.close(fig)
res["natural_frequencies_rad_s"] = dict(catamaran=[float(v) for v in natural_frequencies(catamaran())],
                                        monohull=[float(v) for v in natural_frequencies(monohull())])

# 5. deck motion statistics: paper sea against irregular seas -------------------------
tt = np.arange(0.0, 900.0, 0.1)
rows = {}
g = GerstnerDeck(1).deck_state(tt)
rows["paper (3 Gerstner waves)"] = g
for hs_, tp_ in ((0.5, 3.5), (1.0, 5.0), (2.0, 7.0), (3.0, 8.7)):
    for vname, make in (("catamaran", catamaran), ("monohull", monohull)):
        accum = []
        for sd in range(8):
            s = SeaState(hs_, tp_, mean_dir=np.deg2rad(20) + 0.7 * sd, seed=sd)
            accum.append(Vessel(s, make(), seed=sd).deck_state(tt))
        rows[f"Hs {hs_} Tp {tp_} {vname}"] = np.vstack(accum)
stats = {}
for k, v in rows.items():
    stats[k] = dict(heave_std=float(v[:, 2].std()), roll_std_deg=float(np.degrees(v[:, 3].std())),
                    pitch_std_deg=float(np.degrees(v[:, 4].std())), vz_std=float(v[:, 8].std()),
                    roll_rate_std_dps=float(np.degrees(v[:, 9].std())), pitch_rate_std_dps=float(np.degrees(v[:, 10].std())),
                    max_tilt_deg=float(np.degrees(np.maximum(abs(v[:, 3]), abs(v[:, 4])).max())))
res["deck_statistics"] = stats
fig, axs = plt.subplots(2, 1, figsize=(8, 4.8), sharex=True)
s = SeaState(2.0, 7.0, mean_dir=np.deg2rad(20), seed=3)
d2 = Vessel(s, catamaran(), seed=3).deck_state(tt[:900])
axs[0].plot(tt[:900], g[:900, 2] - 1.3, label="paper, 3 Gerstner waves")
axs[0].plot(tt[:900], d2[:, 2] - 1.3, label="JONSWAP Hs 2 m, Tp 7 s, catamaran")
axs[0].set_ylabel("deck height (m)")
axs[0].legend(fontsize=7, ncol=2)
axs[1].plot(tt[:900], np.degrees(g[:900, 4]), label="pitch, paper")
axs[1].plot(tt[:900], np.degrees(d2[:, 4]), label="pitch, JONSWAP")
axs[1].set_ylabel("pitch (deg)")
axs[1].set_xlabel("time (s)")
axs[1].legend(fontsize=7, ncol=2)
for a in axs:
    a.grid(alpha=0.3)
fig.tight_layout()
fig.savefig(os.path.join(FIG, "phase1_deck_compare.png"), dpi=160)
plt.close(fig)

with open(os.path.join(OUT, "e01_sea_vessel.json"), "w") as f:
    json.dump(res, f, indent=1)
print(json.dumps({k: res[k] for k in ("spectrum", "wave_heights", "direction", "natural_frequencies_rad_s")}, indent=1))
for k, v in stats.items():
    print("%-40s heave %.2f roll %.2f pitch %.2f deg  vz %.2f  max tilt %.1f" % (k, v["heave_std"], v["roll_std_deg"], v["pitch_std_deg"], v["vz_std"], v["max_tilt_deg"]))
