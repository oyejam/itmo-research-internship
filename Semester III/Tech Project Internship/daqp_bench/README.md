# DAQP comparison

Code for the comparison of the controller's solver with DAQP (thesis Section 5.6.9).

| File | Purpose |
|---|---|
| `daqp/` | the DAQP 0.11.2 sources (MIT licence, see `daqp/LICENSE` and `daqp/VERSION.txt`), unchanged |
| `daqp_wrap.c`, `daqp_wrap.h` | one-call front end for the 56-variable box QP; used by the board firmware and by the laptop tests |
| `build_laptop.ps1` | compiles the wrapper with DAQP into `build\daqp64.dll` (double) and `build\daqp32.dll` (single precision) |
| `laptop_test.py` | flies a landing with the structured solver and hands every QP to DAQP in both precisions (`--warm 1` starts DAQP from the shifted active set); writes `results/daqp_laptop*.json` |
| `objective_check.py` | compares the objective reached by the two solvers on the same QPs; writes `results/daqp_objective.json` |

Board firmware: `firmware/src/main_daqp.cpp`, environment `elite_f103ze_daqp`. It is built and flashed like the other firmware environments, as described in the Board section of the project README.
