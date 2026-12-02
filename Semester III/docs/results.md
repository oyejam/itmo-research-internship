> **Note (added later).** The condensed program in this first version has no state constraints. Over
> 200 randomised landings it exceeds a limit in every landing and fails to land in 2%, so the single
> landing reported here (0.030 m) is not representative. The constraint-aware controller, the faster
> solver, the timing study and the learned warm start are in `results_extension.md` and the thesis.

# Embedded MPC - results (report/slides section)

Real-time embedded C++ implementation and **processor-in-the-loop (PIL)** validation
of the MPC-FAA UAV-landing controller (Semester-II MATLAB reproduction of
Prochazka et al. 2024) on a low-cost **STM32F103ZET6** (Cortex-M3, 72 MHz, 64 KB
RAM, **no FPU**).

## Research gap & contribution
The paper's landing MPC has only been demonstrated on high-end research UAVs with a
powerful onboard computer. Whether it can run on a low-cost microcontroller was
unknown. This work: (1) shows the paper-scale QP does **not** fit such hardware and
reformulates it into one that does; (2) implements it as portable C++; and (3)
**flies the full autonomous landing with the STM32 computing every MPC step**,
quantifying the achievable accuracy and the real-time limit.

## Method (model-based design ladder)
`MIL` (MATLAB, Sem II) → `SIL` (C++ on laptop) → **`PIL` (C++ on the STM32)**. Each
stage is verified against a Python oracle that itself matches genuine MATLAB output
to machine precision (median per-step command error **2.7e-8**; closed-loop landing
reproduced exactly at 0.058 m).

## Key results

**1. The paper QP does not fit the board - reformulation is required.** (Fig 6)
The paper's soft-constrained QP needs a **400 KB** Hessian (6.2× the 64 KB RAM). A
condensed input-increment reformulation (no state constraints in the online
program, input magnitude clamped on the applied input; see the note below) reduces it to **25 KB** (N=20) / a
**55 KB** solver footprint at the board horizon N=14.

**2. Horizon chosen to fit 64 KB while still landing.** (Fig 4)
Sweeping N: below N=12 the 1-second preview is too short and the loop diverges;
N≥16 exceeds RAM. **N=14 (1.4 s horizon, 54.7 KB)** is the largest that fits with
stack headroom and lands cleanly.

**3. The board reproduces the desktop landing exactly.** (Fig 1, 2)
Flying the full mission with the STM32 in the loop, the UAV converges onto the
wave-oscillating USV deck and lands at **0.030 m position deviation - identical to
the desktop SIL** (same validated C++ runs on the MCU). Cruise tracking error is at
the centimetre level.

**4. Warm-starting keeps the solver cheap.** (Fig 3)
A full-step active-set with warm-starting across the 10 ms steps holds **~460 of 591
steps at a single iteration** (mean 9.1, max 163), versus 122 mean for a naive cold
solver.

**5. Real-time limit quantified.** (Fig 5)
On the FPU-less Cortex-M3 the double-precision solve takes **mean ~1.39 s, worst
~8.35 s** per step. Even a 1-iteration step costs ~1.17 s, so the bottleneck is
**forming the Hessian** each step (~0.5 M double ops), not the QP iterations. Against
the 100 ms budget for 10 Hz, N=14 in double is ~14× short. Paths to real-time:
single-precision math (with regularised Cholesky), precomputing/rank-updating H
(only the FAA weights change between steps), a shorter horizon, or a Cortex-M4F/M7
with an FPU.

## Headline numbers
| Quantity | Value |
|---|---|
| Oracle vs MATLAB (per-step command) | median 2.7e-8 |
| C++ vs oracle (unit test) | worst 1.6e-3 |
| Landing (desktop SIL and **real STM32 PIL**) | **0.030 m**, lands ✓ |
| Board horizon / solver RAM | N=14 / 54.7 KB (firmware total 58 KB of 64 KB) |
| Board flash | 12.9 % of 512 KB |
| Solver iterations (warm) | mean 9.1, max 163 |
| **Board solve time** | **mean ~1.39 s, worst ~8.35 s** (100 ms = 10 Hz budget) |

## Figures (docs/figures/)
1. `fig1_trajectory_3d.png` - agile landing on the moving USV, flown by the STM32 controller.
2. `fig2_tracking_error.png` - closed-loop position tracking error.
3. `fig3_solver_iters.png` - active-set iterations per step (warm-started).
4. `fig4_horizon_ram.png` - horizon vs RAM and landing accuracy (N=14 chosen).
5. `fig5_board_solve_time.png` - measured STM32 solve time vs iterations + 10 Hz budget.
6. `fig6_qp_sizing.png` - paper vs condensed Hessian vs 64 KB RAM.

Raw board run log: `docs/pil_board_run.txt`. Regenerate figures: `python docs/make_figures.py`.
