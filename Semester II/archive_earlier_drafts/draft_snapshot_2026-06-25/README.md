# Agile UAV Landing on a Moving Boat — MPC-FAA Reproduction

A clean, modular **MATLAB/Simulink reverse-engineering reproduction** of:

> O. Procházka, F. Novák, T. Báča, P. M. Gupta, R. Pěnička, and M. Saska,
> **"Model predictive control-based trajectory generation for agile landing of an unmanned aerial vehicle on a moving boat,"**
> *Ocean Engineering*, vol. 318, p. 119164, 2024.
> DOI: [10.1016/j.oceaneng.2024.119164](https://doi.org/10.1016/j.oceaneng.2024.119164)

Research Internship (Semester II) · ITMO University · Faculty of Control Systems and Robotics
Author: **Oyetunde Jamiu Olaide** (ID 520194) · Supervisor: **Prof. Sergey M. Vlasov**

---

## Summary

The original paper lands a multirotor UAV on the tilting deck of a moving USV by feeding **predicted** USV states (position, orientation, and their first derivatives) into a linear MPC, and by **dynamically re-weighting** the cost so that roll/pitch synchronisation is *forced* as the UAV nears the deck — a mechanism the authors call **Forcing Attitude Alignment (FAA)**. This repository reconstructs that model and controller exactly as specified and reproduces its single-trial and Monte Carlo landing experiments.

**What is reproduced**

- 12-state hover-linearised UAV model (paper Eqs. 12–20), incl. the exact `B_p` input matrix.
- Input-increment (Δu) augmented MPC with a **2 s / 20-step** horizon (Eqs. 21–32).
- Table 4 state/input weighting, including the FAA exponential terms (Eq. 33).
- NAVIGATION / FOLLOW / LANDING mission state machine (paper Fig. 3).
- 3-component Gerstner-wave USV deck predictor (Eqs. 34–35), Moderate-sea settings.
- Paper-style touchdown plots and 100-run Monte Carlo statistics (cf. Figs. 7–9).

## Repository structure

```
.
├── README.md
├── .gitignore
├── src/                     # MATLAB sources (one file per mathematical object)
│   ├── run_all.m            # >> single entry point: single trial + Monte Carlo
│   ├── initialize_paper_parameters.m
│   ├── build_uav_linear_model.m / discretize_uav_model.m
│   ├── build_prediction_matrices.m / solve_mpc_qp.m
│   ├── faa_weight_matrix.m   # time-varying Q(t) with FAA
│   ├── gerstner_usv_motion.m / generate_usv_prediction.m
│   ├── uav_landing_state_machine.m / create_reference_trajectory.m
│   ├── simulate_landing_trial.m
│   ├── build_simulink_model.m / simulink_landing_step.m
│   └── plot_landing_results.m / plot_monte_carlo_statistics.m
├── simulink/
│   └── uav_landing_mpc_faa_model.slx
├── results/                 # generated figures, logs (.mat), and .fig
├── report/                  # LaTeX thesis report (Abstract + Ch. 1–5 + refs)
│   ├── main.tex             # >> compile this (twice) to get the PDF
│   └── figures/
└── docs/
    ├── references_verified.md            # 24 verified IEEE refs (DOI links)
    ├── reverse_engineering_report.md
    ├── paper_alignment_notes.md          # paper section/equation → code map
    ├── references/                       # source PDFs + previous-semester report
    └── extraction/                       # raw extracted text of paper & prev. report
```

## How to run (MATLAB)

Developed and tested against **MATLAB R2021a**. The **Optimization Toolbox** (`quadprog`) is recommended; a projected-gradient fallback is included for installations without it (use it only for smoke-testing, not for paper-faithful results).

```matlab
cd src
run_all          % single landing trial + 100-run Monte Carlo
```

`run_all` writes figures and `.mat` logs to `../results/` and prints a touchdown summary to the console. To run the pieces individually:

```matlab
run_main         % single highlighted landing trial only
run_monte_carlo  % 100-run statistics only
```

### Simulink harness

```matlab
cd src
build_simulink_model                       % builds ../simulink/uav_landing_mpc_faa_model.slx
open_system('uav_landing_mpc_faa_model')
sim('uav_landing_mpc_faa_model')
```

## Dependencies

| Requirement | Notes |
|---|---|
| MATLAB R2021a+ | core simulation |
| Optimization Toolbox | `quadprog` for the MPC QP (recommended) |
| Simulink | only for the optional executable harness |

## Results summary

| Metric (Moderate sea, 100 runs) | Original paper (Fig. 9) |
|---|---|
| Position deviation (mean) | 0.15 m |
| Horizontal velocity (mean) | 0.36 m/s |
| Roll deviation (std) | 2.85° |
| Pitch deviation (std) | 2.30° |
| Yaw deviation (std) | 0.99° |
| Success rate | 100 % |
| Landing manoeuvre | ~6 s |

Run `run_all` to populate the reproduction column; the full comparison and a discussion of the (expected) deviations are in [report/main.tex](report/main.tex), Chapter 4.

<p align="center">
  <img src="results/single_trial_top_view.png" width="45%">
  <img src="results/monte_carlo_statistics.png" width="45%">
</p>

## Building the report

```bash
cd report
pdflatex main && pdflatex main    # run twice for TOC + references
```
Or upload the `report/` folder to **Overleaf** and compile `main.tex`. The report is a university-thesis-style document (each chapter starts on a new page): Abstract + Chapters 1–5 + IEEE references with DOI links.

## Fidelity & scope

The paper relies on components that are **not published numerically**: the identified Fossen 6-DOF hydrodynamic matrices, the multi-sensor Kalman estimator ([Novák et al. 2025](https://doi.org/10.1016/j.oceaneng.2025.120606)), the Gazebo/VRX simulator, and the MRS/Pixhawk low-level controller. These are replaced by documented engineering approximations (analytical Gerstner predictor; direct application of the MPC input to the linear model). See `docs/paper_alignment_notes.md` and Chapter 4 of the report for the full list and the resulting deviations.

## Citation

If you use this reproduction, please cite the **original paper** above. This repository builds on the author's previous-semester report, *"Uncertainty-Aware Model Predictive Control for Constrained Nonlinear Systems: A UAV Landing Case Study"* (ITMO, 2026), included in `docs/references/`.

## License / academic integrity

Reproduction for academic study. All 24 references in `docs/references_verified.md` were individually verified (DOI / open-access PDF) during this work.
