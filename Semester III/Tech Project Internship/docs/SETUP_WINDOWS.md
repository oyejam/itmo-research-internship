# Semester III on Windows: setup and how to run everything

This replaces the macOS steps of `TUTORIAL.md`. Commands are for PowerShell unless
stated. The project folder is the parent folder with `Semester I`, `Semester II`,
`Semester III` and `Literature`. This document belongs to the work in
`Semester III\Tech Project Internship`, which reads
`..\..\Semester II\results\single_trial_result.mat`, so keep `Semester II` next to `Semester III`.

## 1. Tools and where they live

| Tool | Install | Used for |
|---|---|---|
| Python 3.12 | system install | everything |
| `C:\Users\jamiu\envs\mpc-main` | `python -m venv`, then `pip install -r requirements.txt` | oracle, tests, training, figures |
| PyTorch with CUDA | `pip install torch --index-url https://download.pytorch.org/whl/cu128` in `mpc-main` | warm-start training on the RTX 4050 |
| `C:\Users\jamiu\envs\mpc-pio` | `python -m venv`, `pip install platformio` | building and flashing the STM32 firmware |
| WinLibs GCC (MinGW) | `winget install BrechtSanders.WinLibs.POSIX.UCRT` | host builds of the C++ solver |
| Renode | `winget install Renode.Renode` | emulated Cortex-M3 / M4F / M7 timing |
| ARM GCC | `pio pkg install -g --tool "platformio/toolchain-gccarmnoneeabi@~1.120301.0"` | cross-compiling the benchmarks |
| MiKTeX | `winget install MiKTeX.MiKTeX --scope user` | building the thesis PDF |

The MinGW compiler is not on the default PATH. In a new terminal:

```powershell
$env:Path = "$env:LOCALAPPDATA\Microsoft\WinGet\Packages\BrechtSanders.WinLibs.POSIX.UCRT_Microsoft.Winget.Source_8wekyb3d8bbwe\mingw64\bin;C:\Users\jamiu\envs\mpc-main\Scripts;" + $env:Path
$env:PYTHONUTF8 = "1"
```

## 2. Build and check

```powershell
cd "Semester III\Tech Project Internship"
cmake -S cpp -B cpp/build -G Ninja -DCMAKE_CXX_COMPILER=g++
cmake --build cpp/build
python tests/run_checks.py
```

`run_checks.py` runs the oracle against the MATLAB result, the baseline and the structured
solver against the oracle vectors, the closed-loop landing, and the C++ network inference
against numpy. All of them should print PASS.

After changing the model or the horizon, regenerate the header files first:

```powershell
python oracle/export_cpp_constants.py
python oracle/export_structured.py
```

## 3. Experiments

All Monte Carlo runs use the Semester II recipe and write to `results\`.

```powershell
python tests/mc_eval.py reference   --trials 200 --first 3001 --dump   # controllers compared
python tests/mc_eval.py warmstart   --trials 200 --first 3001 --dump   # solver variants
python tests/mc_eval.py constrained --trials 200 --first 3001 --dump   # penalty settings
python tests/mc_eval.py learned --net ml/runs/r3/net_256x2.npz --trials 200 --first 3001 --dump --tag _final
python tests/studies.py conditioning                                    # also: retune, faa
```

Learned warm start (GPU):

```powershell
python ml/gen_data.py --first 1 --last 2400 --out ml/data/expert.npz
python ml/gen_data.py --first 5001 --last 6400 --learner ml/runs/r2/net_256x2.npz --cap 20 --out ml/data/dagger1.npz
python ml/train.py --data ml/data/expert.npz,ml/data/dagger1.npz --archs 128x2,256x2 --epochs 100 --tag r2
python ml/export_net.py ml/runs/r3/net_256x2.npz cpp/include/mpc_net.h   # network for the C++ build
```

Emulated timing (Renode):

```powershell
python emu/gen_vectors.py --set board --steps 130     # inputs of the logged board run
python emu/measure.py f103:baseline f103:fast64_shift f407:con64_shift f746:con64_net256_c3
python emu/analyze.py                                  # calibration against the board log and tables
```

## 4. Figures and thesis

```powershell
python docs/make_figures_ext.py          # new figures into docs\figures and thesis\figures
python docs/make_board_summary.py        # board runs (results\board) against the emulator -> results\board_summary.json
python docs/make_figures_board.py        # board figures (fig15 to fig17)
python thesis/ext_run.py                 # regenerate thesis\ext_chapters.tex (Sections 5.5 to 5.7)
cd thesis
pdflatex main1; pdflatex main1; pdflatex main1     # PDF version (three passes settle all references)
python render_diagrams.py                # TikZ diagrams to PNG for Word
python build_docx.py                     # Word version, with native equations
```

The Word version is built from `main1.tex`, so it always has the same six chapters, numbers and
references as the PDF. Equations become native Word equations (`tex2omml.py`). The last step of
`build_docx.py` runs `finalize_word.ps1`, which opens the file in Microsoft Word, builds the table of
contents, list of figures and list of tables with Word's own field engine and saves the file, so the
document opens with all page numbers in place. This step needs Word installed and the file closed
in Word; `python build_docx.py --no-word` skips it.

## 5. The board

Three firmware environments are defined in `firmware\platformio.ini`.

| Environment | Solver |
|---|---|
| `elite_f103ze` | original, forms the Hessian every step |
| `elite_f103ze_fast` | structured, shifted warm start |
| `elite_f103ze_fast_con` | structured with state constraints, 1000 iteration budget |

```powershell
cd firmware
C:\Users\jamiu\envs\mpc-pio\Scripts\pio.exe run -e elite_f103ze_fast
```

Flashing: install the CH340 driver, set the BOOT0 jumper to 3.3 V, press RESET, then
`pio run -e <environment> -t upload --upload-port COM5` (use the COM number shown in Device
Manager). Return BOOT0 to GND and press RESET. Then run the closed loop with the board
computing every step:

```powershell
python tests/pil_host.py --port COM5
```

The host reports the cycle count of each solve, measured with the DWT counter, so the
emulator predictions in `results\emu\summary.json` can be compared directly. Flash the three
environments in turn to compare the solvers. The `--loopback` option of the host uses a
pseudo-terminal and works only on macOS and Linux.
