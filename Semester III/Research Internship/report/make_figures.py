"""
make_figures.py - the figures of the report.

Copies the result figures of the three phases into report/figures and draws the two diagrams (architecture of
the simulated loop, modes of the controller). The result figures are made by the experiment scripts; this
script only gathers them, so that the report folder is self-contained.

Usage: python report/make_figures.py
"""
import os
import shutil

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "figures")
DST = os.path.join(HERE, "figures")

COPY = ["phase1_sea_spectrum.png", "phase1_rao.png", "phase1_deck_compare.png",
        "phase1_uav_tracker.png", "phase1_ladder.png", "phase2_forecast_error.png", "phase2_screen.png",
        "phase2_threshold_sweep.png", "phase3_calibration.png", "phase3_frontier.png",
        "phase3_confirm.png", "phase3_sweep.png"]


def box(ax, x, y, w, h, text, fc="#f2f2f2", ec="#333333", fs=9):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.02,rounding_size=0.05", fc=fc, ec=ec, lw=1.2))
    ax.text(x + w / 2, y + h / 2, text, ha="center", va="center", fontsize=fs)


def arrow(ax, p, q, text=None, color="#333333", ls="-", off=(0, 0.1), fs=8):
    ax.annotate("", xy=q, xytext=p, arrowprops=dict(arrowstyle="-|>", lw=1.2, color=color, ls=ls))
    if text:
        ax.text((p[0] + q[0]) / 2 + off[0], (p[1] + q[1]) / 2 + off[1], text, ha="center", va="bottom", fontsize=fs,
                style="italic", color=color)


def architecture(path):
    nl = chr(10)
    fig, ax = plt.subplots(figsize=(11, 4.9))
    ax.set_xlim(0, 11)
    ax.set_ylim(0, 4.9)
    ax.axis("off")
    W, H = 1.75, 0.8
    top, mid, low = 3.8, 2.2, 0.55
    box(ax, 0.1, top, W, H, "Sea" + nl + "(JONSWAP, Airy" + nl + "components)")
    box(ax, 2.4, top, W, H, "Vessel" + nl + "(RAO response)")
    box(ax, 4.7, top, W, H, "Deck state" + nl + "(true)", fc="#e8eef7")
    box(ax, 7.0, top, W, H, "Observation" + nl + "noise")
    box(ax, 9.2, top, 1.7, H, "Forecaster" + nl + "(R-AR)")
    box(ax, 9.2, mid, 1.7, H, "Calibrator" + nl + "(radius r per" + nl + "lead and channel)", fc="#fdf0d5")
    box(ax, 6.7, mid, 2.1, H, "Relative speed limit" + nl + "max(floor, v_lim - r)", fc="#fdf0d5")
    box(ax, 4.2, mid, 2.0, H, "MPC with FAA" + nl + "(QP, N = 20)", fc="#e3f1e3")
    box(ax, 4.2, low, 2.0, H, "Tracker" + nl + "(position, SO(3))")
    box(ax, 1.4, low, 2.0, H, "UAV, nonlinear" + nl + "+ wind")
    arrow(ax, (1.85, top + H / 2), (2.4, top + H / 2))
    arrow(ax, (4.15, top + H / 2), (4.7, top + H / 2))
    arrow(ax, (6.45, top + H / 2), (7.0, top + H / 2))
    arrow(ax, (8.75, top + H / 2), (9.2, top + H / 2))
    arrow(ax, (10.05, top), (10.05, mid + H), "forecast", off=(0.5, -0.1))
    arrow(ax, (9.2, mid + H / 2), (8.8, mid + H / 2))
    ax.text(9.0, mid - 0.32, "forecast and r", fontsize=8, style="italic", ha="center", color="#333333")
    arrow(ax, (6.7, mid + H / 2), (6.2, mid + H / 2))
    arrow(ax, (5.2, mid), (5.2, low + H), "reference", off=(0.5, -0.05))
    arrow(ax, (4.2, low + H / 2), (3.4, low + H / 2))
    ax.text(3.8, low + H / 2 - 0.3, "rotor" + chr(10) + "commands", fontsize=8, style="italic", ha="center", va="top", color="#333333")
    ax.plot([2.4, 2.4, 3.9], [low + H, mid + 0.55, mid + 0.55], color="#555555", lw=1.1)
    ax.annotate("", xy=(4.2, mid + 0.55), xytext=(3.9, mid + 0.55), arrowprops=dict(arrowstyle="-|>", lw=1.1, color="#555555"))
    ax.text(2.3, mid + 0.65, "UAV state", fontsize=8, style="italic", color="#555555", ha="center")
    arrow(ax, (6.3, top), (9.5, mid + H), color="#1f4e9b", ls=":")
    ax.text(6.3, 3.12, "true deck, scored" + chr(10) + "h steps later", fontsize=8, style="italic", color="#1f4e9b", ha="center", va="bottom")
    ax.text(5.5, 0.1, "The controller sees the deck only through the forecast; the true deck is read by the state machine"
            " and by the scoring of the calibrator.", fontsize=8, ha="center", color="#333333")
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


def statemachine(path):
    fig, ax = plt.subplots(figsize=(5.2, 5.6))
    ax.set_xlim(0, 5.2)
    ax.set_ylim(0, 5.6)
    ax.axis("off")
    names = ["GET_ALTITUDE", "APPROACH", "TRACKING", "TRACKING_STABLE", "DESCENT", "FLARE", "LANDED"]
    ys = [5.0, 4.2, 3.4, 2.6, 1.8, 1.0, 0.2]
    for n, y in zip(names, ys):
        fc = "#fdf0d5" if n in ("DESCENT", "FLARE") else "#f2f2f2"
        box(ax, 1.2, y, 2.2, 0.5, n, fc=fc, fs=9)
    notes = ["altitude 15 m", "horizontal distance below 18 m", "within 1.2 m, 7 m above deck", "within 0.7 m for 1 s",
             "height below 1.2 m", "height below 0.10 m, speed ok"]
    for i in range(6):
        arrow(ax, (2.3, ys[i]), (2.3, ys[i + 1] + 0.5))
        ax.text(2.45, (ys[i] + ys[i + 1] + 0.5) / 2 - 0.04, notes[i], fontsize=7, style="italic", va="center")
    ax.annotate("", xy=(1.2, ys[2] + 0.25), xytext=(1.2, ys[4] + 0.25), arrowprops=dict(arrowstyle="-|>", lw=1.0, color="#555555",
                connectionstyle="arc3,rad=-0.45"))
    ax.text(0.15, 2.55, "horizontal" + chr(10) + "error above 2 m", fontsize=7, style="italic")
    fig.tight_layout()
    fig.savefig(path, dpi=170)
    plt.close(fig)


def main():
    os.makedirs(DST, exist_ok=True)
    for f in COPY:
        src = os.path.join(SRC, f)
        if os.path.exists(src):
            shutil.copy2(src, os.path.join(DST, f))
        else:
            print("missing (made later):", f)
    architecture(os.path.join(DST, "diagram_architecture.png"))
    statemachine(os.path.join(DST, "diagram_statemachine.png"))
    print("figures written to", DST)


if __name__ == "__main__":
    main()
