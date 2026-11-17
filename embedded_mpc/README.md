# Embedded MPC — Semester III

Real-time **embedded C++ implementation** of the MPC-FAA UAV-landing controller
(the Semester-II MATLAB reproduction of Prochazka et al. 2024), targeting a
low-cost **STM32F103ZET6** (ALIENTEK "Elite", Cortex-M3 @ 72 MHz, 512 KB flash,
64 KB RAM, **no FPU**), verified by **processor-in-the-loop (PIL)** testing.

## Research gap & contribution
The original paper (and the Semester-II reproduction) run the landing MPC in an
*idealized, high-resource* loop. Nobody has shown whether it can run **in real
time on a low-cost microcontroller**. This work:

1. shows the **paper-scale QP does not fit** such hardware, and re-formulates it
   into a **condensed QP that does**, then
2. quantifies the **accuracy cost of the reduction** against a MATLAB-validated
   reference, and (next) deploys it to the STM32 and measures the real solve time.

## Method: model-based design ladder
`MIL` (MATLAB, Semester II) → **`SIL`** (this C++ on the laptop) →
**`PIL`** (this C++ on the STM32, plant simulated on the laptop over USB-serial)
→ `HIL` (optional live demo). At each rung the output is checked against the
**Python oracle**, which is itself validated against genuine MATLAB output.

---

## Milestone 0 — Python reference oracle ✅ (done)

A faithful numpy port of the MATLAB pipeline (`oracle/mpc_oracle.py`), validated
against the committed `../results/single_trial_result.mat` (trial = 1) by
`oracle/validate_against_matlab.py`.

**Results (verified):**

| Check | Result |
|---|---|
| USV (Gerstner) model vs MATLAB | max err **5.6e-17** (exact) |
| Controller one-step replay vs MATLAB | median \|Δu\| **2.7e-8** (machine precision) |
| Closed-loop landing vs MATLAB | **exact**: lands, touchdown 38.50 s, pos dev 0.058 m |

**QP sizing — why the paper MPC needs re-formulating for the board:**

| Formulation | Decision vars | Hessian RAM (float32) | Fits 64 KB? |
|---|---|---|---|
| Paper-faithful (soft state constraints) | 320 | **400 KB (6.2× RAM)** | ❌ |
| Condensed input-increment (embedded) | 80 | **25 KB (0.39× RAM)** | ✅ |

**Condensed vs full controller (closed-loop, same trial):**

| Metric | Full (paper-scale) | Condensed (embedded) |
|---|---|---|
| Lands | ✓ | ✓ |
| Touchdown time | 38.50 s | 38.60 s |
| Position deviation | 0.058 m | **0.061 m** |
| Horizontal velocity dev | 0.047 m/s | 0.027 m/s |
| Roll / pitch dev | 0.71° / 0.35° | 0.62° / 0.30° |
| QP solve (whole run) | 64.1 s | **1.5 s (~43× faster)** |

> The embedded-scale controller lands with ~3 mm more position error than the
> paper-scale one, while fitting the board and solving ~43× faster.

### Run it
```bash
cd embedded_mpc
python3.12 -m venv oracle-env && source oracle-env/bin/activate
pip install --only-binary=:all: -r requirements.txt
python oracle/validate_against_matlab.py
```

---

## Milestone 1 — C++ controller (SIL) ✅ (done)

The condensed MPC is implemented in portable, dependency-free C++ (`cpp/src/mpc.cpp`,
plain arrays, static buffers, no heap/STL) so the identical source cross-compiles
for the STM32. Each step forms the condensed Hessian and solves the box-QP
`min ½z'Hz+f'z s.t. |dU|≤DU_MAX` with a **primal active-set** method (in-place
Cholesky). Numerics run in `double` (on the FPU-less Cortex-M3 float and double
cost the same; double avoids a single-precision Cholesky breakdown on the stiff
κ≈10⁷ Hessian). Input-magnitude limits are enforced by clamping the applied input.

**Verified:**

| Check | Result |
|---|---|
| C++ vs oracle, 14 vectors, all modes (`cpp/tests/test_oracle.cpp`) | worst \|Δu\| **1.06e-5** |
| Compiled C++ in closed loop via ctypes (`tests/sil_closed_loop.py`) | **lands, pos dev 0.030 m** |

| Controller (closed loop) | Lands | Touchdown | Pos dev | Roll dev |
|---|---|---|---|---|
| C++ (compiled, SIL) | ✓ | 44.2 s | **0.030 m** | 0.05° |
| Python active-set | ✓ | 44.2 s | 0.029 m | 0.05° |
| Full daqp (paper-scale) | ✓ | 38.5 s | 0.058 m | 0.71° |

The ctypes bridge in `sil_closed_loop.py` is the exact PIL structure: for M2 the
per-step call is swapped for a USB-serial exchange with the board.

### Build & run the C++
```bash
cd embedded_mpc/cpp
cmake -S . -B build && cmake --build build
./build/test_oracle                       # unit test vs oracle
cd .. && python tests/sil_closed_loop.py  # closed-loop SIL with compiled C++
```

---

## Milestone 2, step 1 — horizon sizing for the board ✅ (done)

The double-precision solver's RAM is dominated by two N·4 × N·4 matrices (H and
the Cholesky work block). `oracle/horizon_sweep.py` sweeps N against the 64 KB
budget and landing quality:

| N | Horizon | RAM (double) | Fits 64 KB | Lands | Pos dev |
|---|---|---|---|---|---|
| 8 | 0.8 s | 19 KB | ✓ | ✗ diverges | — |
| 10 | 1.0 s | 29 KB | ✓ | ✗ diverges | — |
| 12 | 1.2 s | 41 KB | ✓ | ✓ (slow) | 0.076 m |
| **14** | **1.4 s** | **54.7 KB** | **✓ (~9 KB free)** | **✓** | **0.031 m** |
| 16 | 1.6 s | 70.5 KB | ✗ | ✓ | 0.042 m |
| 20 | 2.0 s | 108 KB | ✗ | ✓ | 0.029 m |

**Chosen embedded horizon: N = 14** — the largest that fits with stack headroom and
still lands cleanly (below N=12 the preview is too short and the loop diverges).
The oracle's MATLAB-validated model stays at N=20; the board build uses N=14
(`EMBED_N` in `oracle/export_cpp_constants.py`). Re-verified at N=14:

| Check | Result |
|---|---|
| C++ vs oracle unit test | worst \|Δu\| 1.6e-3 |
| Compiled C++ closed loop (SIL) | **lands, pos dev 0.030 m, t 59.1 s** |

## Milestone 2 — firmware + PIL host (loopback-validated) ✅

The board-side and host-side of the processor-in-the-loop link are written and
validated **without hardware**, so only flashing + timing remain.

- **`firmware/`** — PlatformIO project (`board = genericSTM32F103ZE`, Arduino
  framework) whose `src/main.cpp` is a thin transport around the *shared, already
  validated* `cpp/src/mpc.cpp` (single source of truth, pulled in via
  `build_src_filter`). It receives the state over USART1 (the CH340 USB port),
  runs `mpc_condensed_step`, times it with the **DWT cycle counter**, and returns
  the increment. Binary protocol in `tests/pil_protocol.py`.
- **`tests/pil_host.py`** — runs the plant/state-machine/reference on the laptop
  and delegates each MPC solve to the board over USB-serial. A built-in
  `--loopback` mode swaps the board for the compiled C++ lib over a pty, so the
  host + protocol are testable now.

**Solver efficiency (for real-time feasibility on the M3):** the active-set uses a
full-step→KKT structure and **warm-starts** from the previous step's active set
(consecutive 10 ms steps barely change it). This cut the per-step iteration count
dramatically:

| | mean iters | max iters |
|---|---|---|
| add-one, cold (initial) | 122.7 | 244 |
| full-step + warm-start (now) | **9.1** | 163 |

**Loopback PIL result:** lands, position deviation **0.030 m**, 591 steps, request
frame 747 B / response 27 B, active-set mean 9.1 iters. (Board solve time is N/A
in loopback — the real DWT cycles come from the STM32 in steps 2–3.)

**Firmware builds and fits the board** (PlatformIO, `pio run`, verified without
hardware):

```
RAM:   88.5%  (58,032 / 65,536 bytes)   ← fits, ~7.5 KB headroom
Flash: 12.9%  (67,660 / 524,288 bytes)
```

So N=14 fits the 64 KB with margin. (If a runtime stack overflow ever appears,
drop to N=12 per the memory note below.)

### Run it
```bash
python tests/pil_host.py --loopback                 # now, no board
python tests/pil_host.py --port /dev/tty.usbserial-XXXX   # later, real board
```

### PIL on the real hardware ✅ (measured)

The firmware was flashed to the ALIENTEK STM32F103ZET6 over the CH340 port and the
full mission was flown with the **board computing every MPC step** (host = laptop
plant, over USB-serial at 460800 baud). macOS 12 recognised the CH340 natively (no
driver install needed); `Serial` was bound to USART1 and the request is sent in
paced chunks so the M3's 64-byte UART ring does not overflow.

| Metric | Desktop SIL | **PIL (real STM32F103)** |
|---|---|---|
| Lands | ✓ | **✓** |
| Position deviation | 0.030 m | **0.030 m** (identical) |
| Touchdown time | 59.1 s | 59.1 s |
| Active-set iters | mean 9.1 | mean 9.1, max 163 |
| **Per-step solve time** | — | **mean ~1.39 s, worst ~8.35 s** |
| Steady hover step (iters=1) | — | ~1.17 s |

**Findings.**
1. *Correctness:* the board reproduces the desktop landing exactly (0.030 m) — the
   identical validated C++ runs on the MCU. The MIL→SIL→PIL chain is closed on
   real hardware.
2. *Real-time:* on the FPU-less Cortex-M3 the double-precision solve is **~1.39 s
   average** vs the 100 ms budget for 10 Hz. Even a 1-iteration step costs ~1.17 s,
   so the bottleneck is **forming the Hessian** `GammaYᵀ diag(w) GammaY` each step
   (~0.5 M double ops), not the QP iterations. Real-time at N=14 in double is ~14×
   short — motivating single-precision math, precomputing/rank-updating H (only the
   FAA weights change between steps), a shorter horizon, or a Cortex-M4F/M7 with an
   FPU. This is the quantified embedded-feasibility result.

### Reproduce (with the board)
```bash
cd embedded_mpc/firmware && pio run -t upload --upload-port /dev/tty.usbserial-XXXX
cd .. && python tests/pil_host.py --port /dev/tty.usbserial-XXXX
```

---

## Roadmap

**Semester-III deliverable = the PIL demo (M0–M2).** A real *flying* demo is a
Semester-IV goal (only pulled forward if the supervisor asks). This scoping keeps
the state estimator, measurement noise and actuator lag **off the critical path**
this semester: in PIL the laptop simulates the plant and supplies the model-based
deck prediction, so no estimator is required. Those realism items become the
Semester-IV robustness contribution (and are prerequisites only for *real flight*,
where the true deck future is unavailable).

- [x] **M0** Python oracle, validated to machine precision vs MATLAB.
- [x] **M1** C++ SIL: condensed MPC in portable C++ (active-set box-QP), matched to
      the oracle and validated in closed loop on the laptop.
- [x] **M2** PIL on the real STM32F103 ✅ — horizon sized to 64 KB (N=14),
      firmware flashed via CH340, full autonomous landing flown with the board
      computing every MPC step. Lands at **0.030 m** (identical to desktop);
      measured board solve time **mean ~1.39 s, worst ~8.35 s**.
      *← Semester-III demo target: DONE.*
- [ ] **M3** (Semester IV / real-flight prerequisite) add realism: measurement
      noise, control-latency compensation, actuator lag, and a deck-motion
      estimator+predictor; quantify the accuracy hit.
- [ ] **M4** (Semester IV, optional) HIL / real flight: HC-SR04 distance sensor +
      1602 LCD status; land on a moving ground platform.

## Layout
```
embedded_mpc/
├── oracle/
│   ├── mpc_oracle.py            # numpy golden model (faithful MATLAB port)
│   └── validate_against_matlab.py
├── cpp/                         # (M1) C++ implementation — to come
│   ├── src/ include/
├── tests/                       # (M1) oracle-vs-C++ vectors
├── requirements.txt
└── README.md
```
