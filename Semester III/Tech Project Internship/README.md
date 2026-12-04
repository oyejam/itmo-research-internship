# Embedded MPC for UAV landing: Semester III, Tech Project Internship

Real-time embedded C++ implementation of the MPC-FAA UAV-landing controller (the
Semester II MATLAB reproduction of Prochazka et al. 2024), validated by software-in-the-loop
and processor-in-the-loop testing on an STM32F103ZET6 (Cortex-M3, 72 MHz, 512 KB flash,
64 KB RAM, no FPU), and then extended with constraint handling, a faster solver, a timing
study on three cores, and a learned warm start.

Setup and run instructions for Windows are in `docs/SETUP_WINDOWS.md`. All result tables are
generated from `results/` into `docs/results_extension.md`. The thesis chapters are in
`thesis/` (LaTeX and Word).

## Correction to the first part of this semester

The first embedded controller solved a box-constrained program without state constraints and
`docs/results.md` said that the state limits were represented through the FAA weighting. That
is not true outside the landing phase. Over 200 randomised landings that controller exceeds a
limit in every landing, with roll and pitch of hundreds of degrees during the approach, and it
fails to land in 2%. The single landing reported earlier (0.030 m) was accurate but not
representative. Section "Constraint handling" below fixes this; the earlier numbers are kept
as history.

## What is in this folder

```
Tech Project Internship/
  cpp/        solver sources: mpc.cpp (baseline), mpc_fast.cpp (structured, factor updating,
              constraints, learned start), tests, CMake
  oracle/     numpy reference model, validation against MATLAB, constant exporters
  tests/      closed-loop tests, Monte Carlo harness (mc_eval.py), studies, PIL host/protocol
  ml/         data generation, GPU training, network export and inference
  emu/        Renode benchmarks for Cortex-M3, M4F and M7 and the calibration analysis
  firmware/   PlatformIO project, three environments for the STM32F103
  results/    JSON and npz outputs of all experiments, emulator results in results/emu
  docs/       figures, results tables, setup guide, scripts that make them
  thesis/     LaTeX thesis (six chapters), its Word version and the scripts that build it
```

## Headline results

All landings are randomised as in Semester II and are different from those used for training.

**Controllers (200 landings).**

| Controller | Landed % | Position dev. m | Peak tilt deg | Limit exceeded % |
|---|---|---|---|---|
| Paper QP, N = 20 | 100 | 0.041 | 45 | 1 |
| Paper QP, N = 14 | 100 | 0.059 | 45 | 0 |
| Condensed, no constraints (first version) | 98 | 0.049 | 1.3e6 | 100 |
| Condensed with penalty (rho 1e5, limits x 0.7) | 100 | 0.041 | 37 | 0 |

**Solver cost.** The Hessian is affine in the twelve state weights, so it is assembled from
stored matrices, the Cholesky factor is updated and reused, and the solver starts from the
shifted previous solution. Mean work per step falls from 387 to 52 thousand multiply-adds
(7.4 times, 2.1 times in the worst step) with identical landings.

**Timing (ms per step, 129 recorded steps).** Cortex-M3 is calibrated against the logged board
run (the emulator reproduces the logged iteration counts exactly and the time ratio is
2.04, spread 0.04). Values for the FPU cores are instruction counts at one instruction per
cycle, so the true time is between one and two times larger.

| Core | Baseline | Structured | Constrained, converged | Constrained + learned start, 3 iterations |
|---|---|---|---|---|
| Cortex-M3, 72 MHz | 1926 | 540 | 2872 | 723 (64-unit network, 10 iterations; the 256-unit network needs 553 kB of flash and was not built) |
| Cortex-M4F, 168 MHz | 176 | 49 | 261 | 39 |
| Cortex-M7, 216 MHz | 17 | 3.6 | 17 (worst 157) | 7.1 (worst 8.6) |

No variant reaches 100 ms on the Cortex-M3. On the Cortex-M7 the constrained controller fits
on average, and the learned start removes the long tail.

**Learned warm start.** A residual network trained on the laptop GPU (1.15 million converged
solutions plus two rounds of closed-loop data aggregation) lets the constrained controller
complete essentially every landing with 2 to 5 inner iterations per step, where the shifted
start needs about 100. It does not reduce the iterations to convergence, and the truncated
solutions overshoot the state limits moderately (see `docs/results_extension.md`).

Approaches that did not help are documented in the thesis (Sections 5.6 and 5.7): block
primal-dual active-set passes, direct regression of the solution, a classifier for the active
set, hybrid starts, and weight retuning in place of constraints.

## Constraint handling

The state limits (roll and pitch 45 deg, speed 8 and 4 m/s, body rates 2 rad/s) are restored
as a quadratic penalty on the violated prediction rows. Each outer pass is a Newton step on
the penalised convex problem solved by the same active-set solver, globalised by a
backtracking line search; a limit back-off of 0.7 and a penalty weight of 1e5 were chosen by
a sweep. Without the line search the iteration did not settle in the hard phases.

## Verification

```powershell
python tests/run_checks.py
```

runs the oracle against the MATLAB result (median command error 1.7e-8), the baseline and the
structured solver against the oracle vectors (the structured solver is bit-identical to the
baseline), the compiled controller in closed loop (lands, 0.030 m), and the C++ network
inference against numpy (2e-6).

## Board

`firmware/platformio.ini` has three environments (`elite_f103ze`, `elite_f103ze_fast`,
`elite_f103ze_fast_con`), all built with the real STM32 framework. RAM use is 58.0 kB for the
original and 48.3 kB for the structured solver; flash 67 kB and 175 kB.

All three were flashed and flown on the STM32F103 (December 2026) with `tests/pil_host.py --port COMx`,
which reports the DWT cycle count of every solve. Every run completed the mission, and the iteration counts
equal those of the laptop solver in 100, 100 and 95.6 % of the steps.

| Firmware | Landing | Solve time per step, mean / typical / worst | Steps inside 100 ms | Emulator replay, steps 1 to 129 (board) |
|---|---|---|---|---|
| `elite_f103ze` (original) | 0.030 m | 1386 / 1167 / 8357 ms | 0 of 591 | 1926 ms (1907 ms) |
| `elite_f103ze_fast` (structured) | 0.030 m | 194 / 64 / 2644 ms | 384 of 591 | 540 ms (529 ms) |
| `elite_f103ze_fast_con` (constrained) | 0.028 m | 1232 / 91 / 23335 ms | 242 of 455 | 3929 ms (3802 ms) |

When the emulator replays the same inputs as the board mission, it is within 1 to 3 % of the board for all
three solvers (mean step 0.99, 0.98 and 0.97 times the emulated value; median per-step error 1.4, 1.3 and
2.9 %). An earlier constrained entry of the emulator replayed a different landing and looked 32 % off;
that was a mismatch of inputs, not of the emulator. The logs are
in `docs/pil_board_run.txt` (original, earlier run), `docs/pil_board_run_fast.txt` and
`docs/pil_board_run_constrained.txt`. The learned-start firmware has not been flashed.

## History (first part of the semester)

- M0: Python oracle matches MATLAB to machine precision.
- M1: C++ port of the condensed controller, matched to the oracle and flown in software.
- M2: horizon N = 14 chosen to fit 64 KB; firmware flashed; full landing flown with the
  board computing every step: 0.030 m deviation, mean 1.39 s and worst 8.35 s per step
  (log in `docs/pil_board_run.txt`).

## Roadmap

- [x] Flash the new firmware environments and compare cycle counts with the emulator.
- [ ] Fly randomised landings through the board (statistics instead of one landing).
- [ ] Flash and time the learned warm start (the 64-unit network builds for the Cortex-M3).
- [ ] Run the processor-in-the-loop loop on a Cortex-M7 board.
- [ ] Give the truncated controller a constraint guarantee (safety filter or tighter reference).
- [ ] Estimator, noise and actuator lag for real flight (Semester IV).
