# Hands-On Lab: Run the Whole Embedded-MPC Pipeline Yourself

This is a guided, do-it-yourself walkthrough of everything in `embedded_mpc/`,
from a cold start to flashing the STM32 and regenerating the figures. Follow it in
**VS Code** at your own pace. Each part has:

- **Goal** - what you are doing and why,
- **Do this** - the exact commands (copy–paste),
- **You should see** - the checkpoint that tells you it worked,
- **What just happened** - the concept, in plain language.

> The big picture: we take one landing controller and move it down the
> **model-based design ladder** - **MIL → SIL → PIL**:
> **MIL** = the maths in MATLAB (Semester II), **SIL** = the same law in C++ on the
> laptop, **PIL** = that C++ running on the STM32 microcontroller. At each rung we
> check the new version against the previous one.

---

## Part 0 - What you need (once)

- A Mac with **Python 3.12** (`python3.12 --version` should print 3.12.x).
- **VS Code** with the *Python* extension (and, later, the *PlatformIO* extension).
- **CMake** and **Apple clang** (you already have these: `cmake --version`,
  `clang++ --version`).
- The **STM32F103 board** + its USB cable, for Parts 7–8 only.

Two Python virtual environments already exist in `embedded_mpc/` and hold all the
libraries:
- **`oracle-env`** - Python side: numpy, scipy, daqp, matplotlib, pyserial, etc.
  Used for the oracle, the SIL/PIL hosts, and the figures.
- **`pio-env`** - holds **PlatformIO**, used *only* to build/flash the firmware.

> **Rule of thumb:** for any `python ...` command use **`oracle-env`**; for any
> `pio ...` command use **`pio-env`**. Never mix them.

---

## Part 1 - Open the project and meet the folders

**Do this:** In VS Code, **File ▸ Open Folder…** and choose
`Desktop/Research Internship - ITMO Course Work/embedded_mpc`.
Open a terminal with **Terminal ▸ New Terminal** (it opens *inside* `embedded_mpc/`,
so every command below is run from here). Confirm:

```bash
pwd
ls
```

**You should see** the path ending in `/embedded_mpc`, and folders
`oracle/  cpp/  firmware/  tests/  docs/`.

**What just happened:** opening `embedded_mpc` as the workspace means every path in
this lab is short and relative. The map of the project:

| Folder | What lives there |
|---|---|
| `oracle/` | the Python "golden model" + validation + the C++ constant exporter |
| `cpp/` | the portable C++ MPC (`src/mpc.cpp`) + its unit test + CMake |
| `firmware/` | the STM32 program (PlatformIO) that runs the C++ on the board |
| `tests/` | SIL and PIL host scripts + the serial protocol |
| `docs/` | figures, results write-up, the board run log, this tutorial |

---

## Part 2 - Turn on the Python environment

**Do this:**
```bash
source oracle-env/bin/activate
python --version
```

**You should see** your prompt now starts with `(oracle-env)`, and Python is
3.12.x.

**What just happened:** activating a virtual environment makes `python` and `pip`
use *this project's* isolated set of libraries, not your whole computer's. You must
run this once in every new terminal before any `python` command.

---

## Part 3 - MIL check: the oracle vs MATLAB (Milestone 0)

**Goal:** prove our Python reference model reproduces the original MATLAB result
exactly, so we can trust it as the "truth" for everything downstream.

**Do this:**
```bash
python oracle/validate_against_matlab.py
```
(It takes a couple of minutes - it solves ~380 full-size optimisation problems.)

**You should see** a report ending with checks that PASS:
- USV model match `~1e-17`,
- one-step controller replay median error `~2.7e-8`,
- closed-loop landing: lands, touchdown 38.5 s, position deviation 0.058 m,
- a QP-sizing table (paper 400 KB vs 64 KB RAM).

**What just happened:** `oracle/mpc_oracle.py` is a line-for-line Python port of the
MATLAB controller (model → discretisation → prediction matrices → FAA weighting →
QP). The script loads the committed MATLAB result and confirms our Python matches it
to machine precision. This is the reference the C++ must later match.

---

## Part 4 - SIL: build and run the C++ controller (Milestone 1)

### 4a. Generate the constants the C++ needs
**Do this:**
```bash
python oracle/export_cpp_constants.py
```
**You should see** `wrote cpp/include/mpc_constants.h` and
`wrote tests/oracle_vectors.h (14 vectors ...)`.

**What just happened:** the constant matrices (the prediction matrices, weights,
limits) are computed once in Python and written as C `const` arrays the firmware
keeps in flash. It also writes 14 test cases (input → expected output) so the C++
can be checked offline. Note the horizon here is **N=14** (`EMBED_N`), the size that
fits the board.

### 4b. Build the C++
**Do this:**
```bash
cd cpp
cmake -S . -B build
cmake --build build
```
**You should see** `Built target test_oracle` and `Built target mpc_shared`.

**What just happened:** CMake compiled `src/mpc.cpp` (the controller) into a unit
test and a shared library. The *same* `mpc.cpp` will later be cross-compiled for the
STM32 - one source of truth.

### 4c. Unit test: does the C++ match the oracle?
**Do this:**
```bash
./build/test_oracle
```
**You should see** a small table and `RESULT: PASS - C++ matches the oracle within
tolerance.` (worst error ~1e-6 to 1e-3).

### 4d. SIL closed loop: fly the mission with the compiled C++
**Do this:**
```bash
cd ..
python tests/sil_closed_loop.py
```
**You should see** a table where **C++ (compiled, ctypes)** lands with
`posDev 0.030 m` - the same as the Python model.

**What just happened:** the Python plant calls the *compiled C++* controller every
step through `ctypes`. That the landing accuracy is unchanged proves the C++ port is
faithful, not an approximation. This ctypes call is exactly the shape of the later
PIL link - only the "phone line" changes (from a function call to a USB cable).

> **Concept - the solver.** `mpc.cpp` forms the small Hessian `H` and solves a
> box-constrained QP with a **primal active-set** method (Cholesky on the free
> variables, add/drop one bound at a time), **warm-started** from the previous
> step. Warm-starting is why most steps take ~1 iteration.

---

## Part 5 - Choosing the horizon for the board (Milestone 2, step 1)

**Goal:** find the largest preview horizon `N` whose memory fits the board's 64 KB
RAM while still landing.

**Do this:**
```bash
python oracle/horizon_sweep.py
```
**You should see** a table over `N = 8…20` with RAM, "fits 64?", "lands", and
position deviation, ending with **`Recommended horizon: N = 14`**.

**What just happened:** the solver's memory grows as `N²`. Below `N=12` the 1-second
preview is too short and the drone diverges; `N≥16` exceeds RAM. **N=14** is the
sweet spot (≈54.7 KB, lands at 3 cm). This is why `EMBED_N = 14` in the exporter.

---

## Part 6 - Build the firmware (PlatformIO)

**Goal:** compile the same controller for the STM32 and confirm it fits.

**Do this** (note the **different** environment - `pio-env`):
```bash
cd firmware
source ../pio-env/bin/activate
pio run
```
The first build downloads the ARM compiler + STM32 framework (a few minutes; later
builds take seconds).

**You should see**, at the end:
```
RAM:   [========= ]  88.5% (used 58032 bytes from 65536 bytes)
Flash: [=         ]  12.9% (used 67448 bytes from 524288 bytes)
[SUCCESS]
```

**What just happened:** PlatformIO cross-compiled `firmware/src/main.cpp` **together
with the shared `../cpp/src/mpc.cpp`** for the Cortex-M3. The memory report proves
the controller fits the 64 KB RAM (58 KB used). `main.cpp` is only a thin
"receive state → run `mpc_condensed_step` → send result" wrapper around your
controller.

> **Gotcha we fixed for you:** the board's USB port is wired to USART1, and the
> default Arduino `Serial` can point at native USB instead - so `platformio.ini`
> forces `Serial` onto USART1 and disables native USB. You don't need to change
> anything; just know that's why it works.

---

## Part 7 - Flash the STM32 (needs the board)

**Goal:** put the firmware on the microcontroller.

1. **Plug the board** into the Mac via the **USB_232** mini-USB port. Find its port:
   ```bash
   ls /dev/tty.*
   ```
   Note the name, e.g. `/dev/tty.usbserial-1420` (macOS 12 already has the driver).

2. **Enter the bootloader (hardware):** on the board, move the **B0** jumper cap to
   **3.3V** (BOOT0 = 1), leave **B1** at GND, then **press RESET** once.
   > BOOT0 is a *physical jumper*, not a software setting. The chip only reads it at
   > reset, so you must press RESET after moving it.

3. **Flash** (still in `firmware/`, `pio-env` active; use *your* port name):
   ```bash
   pio run -t upload --upload-port /dev/tty.usbserial-1420
   ```
   **You should see** progress `Wrote address … (100.00%) Done.` and `[SUCCESS]`.

4. **Switch to run mode:** move **B0** back to **GND** (BOOT0 = 0) and **press
   RESET** once. The board is now running your controller.

**What just happened:** the STM32 has a built-in serial bootloader that BOOT0=1
selects; `stm32flash` (inside PlatformIO) used it to write your program to flash.
BOOT0=0 makes it boot your program on reset.

---

## Part 8 - PIL: fly the mission with the board in the loop

**Goal:** run the full landing with the **microcontroller computing every MPC step**
and measure how fast it is.

**Do this** (switch back to the Python env; use *your* port):
```bash
cd ..
source oracle-env/bin/activate
python tests/pil_host.py --port /dev/tty.usbserial-1420
```
It prints progress every 25 steps and runs for several minutes (the M3 is slow).

**You should see**, at the end:
```
landed          : 1
position dev    : 0.030 m
active-set iters: mean 9.1, max 163
board solve time: mean ~1385000 us, max ~8352850 us (worst = 8352.85 ms; 100 ms budget @ 10 Hz)
RESULT: PASS - PIL loop closed and landed.
```

**What just happened:** the laptop runs the plant/USV/state-machine and sends the
state to the board over USB; the board solves the MPC and sends back the command;
the laptop integrates and repeats. The landing accuracy (0.030 m) is *identical* to
SIL - the same law runs on the chip. The **solve time** is the headline hardware
measurement: ~1.4 s per step, well above the 100 ms needed for 10 Hz, because the
FPU-less M3 forms the Hessian slowly. That is the honest real-time result.

> **Two gotchas we already handled in the code:** the host sends the request in
> small **chunks** (the board's UART buffer is tiny), and it keeps the serial
> control lines de-asserted (so opening the port doesn't reset the board). You just
> run it.

---

## Part 9 - Regenerate the figures

**Goal:** produce the six figures used in the report/slides.

**Do this** (`oracle-env` active):
```bash
python docs/make_figures.py
```
**You should see** `wrote figures to .../docs/figures` and six `fig*.png` files.
Open `docs/figures/` in VS Code's Explorer and click a PNG to view it.

**What just happened:** the script re-runs the closed loop with the compiled C++
(capturing the per-step iteration counts), combines them with the measured board
timings, and renders: the 3-D landing, tracking error, iteration histogram,
horizon-vs-RAM, board solve-time, and the QP-sizing comparison.

---

## The whole flow at a glance

```
Part 3  MIL   validate_against_matlab.py     Python == MATLAB   (oracle-env)
Part 4  SIL   export → cmake build → test    C++ == oracle      (oracle-env)
        SIL   sil_closed_loop.py             compiled C++ lands
Part 5        horizon_sweep.py               choose N = 14      (oracle-env)
Part 6        pio run                         firmware fits 64 KB (pio-env)
Part 7        pio run -t upload               flash the STM32    (pio-env)
Part 8  PIL   pil_host.py --port …            board flies it     (oracle-env)
Part 9        make_figures.py                 the six figures    (oracle-env)
```

## Quick troubleshooting
- **"command not found: python"** → you didn't activate a venv:
  `source oracle-env/bin/activate`.
- **`pio` not found** → wrong venv: `source pio-env/bin/activate` (only for `pio`).
- **`no such file or directory`** → you're not in `embedded_mpc/`: run `pwd`, then
  open that folder in VS Code (Part 1). Every command is run from `embedded_mpc/`.
- **Flash "Failed to init device, timeout"** → BOOT0 isn't 1, or you didn't press
  RESET after moving it (Part 7, step 2).
- **PIL "serial read timeout"** → board isn't running the firmware (set BOOT0=0 +
  RESET), or wrong `--port` name (re-check `ls /dev/tty.*`).

When you've run all nine parts once, you've reproduced the entire pipeline by hand.
```
