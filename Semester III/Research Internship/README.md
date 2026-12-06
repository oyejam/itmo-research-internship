# Research Internship (Semester III)

The research activity of the semester: a model other than the one used in the reproduced paper (Procházka et al.
2024), studied on the same topic (UAV landing on a moving marine platform).

- `RESEARCH_PLAN.md`: direction (calibrated deck-forecast uncertainty for MPC landing), method,
  evaluation protocol, phases and risks.
- `PHASE1_REPORT.md`: Phase 1 result. Independent sea, vessel and nonlinear UAV models, the paper's controller
  reproduced and tested on a ladder of plants with a perfect deck forecast.
- `PHASE2_PROTOCOL.md`: fixed protocol (questions, outcomes, sample sizes, decision rule) for the forecast-error
  sensitivity study, with its amendment log. Written before any Phase 2 run.
- `PHASE2_REPORT.md`: Phase 2 result. The landing gets measurably worse with a realistic forecaster (gate passed, tight level,
  500 paired landings per cell); the size of the effect depends on the success limits.
- `PHASE3_PROTOCOL.md`: fixed protocol for the calibration of the forecast uncertainty and its use as a margin on the touchdown
  limits (adaptive conformal intervals, baselines, decision rule). Written before any Phase 3 code or run.
- `PHASE3_REPORT.md`: Phase 3 result. Adaptive conformal intervals hold their coverage and, used as a margin on the relative vertical
  speed, recover part of the loss (15.8 and 9.4 points at the tight level); they are not better than a Gaussian or a constant margin
  (weak pass by the rule of the protocol).
- `report/`: the full report of the Research Internship (six chapters, `report.tex`, PDF `report.pdf` and Word
  `Report_ResearchInternship.docx`), with its build scripts and the check of the references (`REFERENCE_CHECK.md`).
- `landing/`: the simulator and controller package. `tests/`: 97 tests. `experiments/`: e01 to e15 scripts.
  `results/phase1/`, `results/phase2/`, `results/phase3/` and `figures/`: outputs.
- Run the tests with `python -m pytest` from this folder (about 5 minutes).
- The supporting literature scan is kept locally in `Literature/Gap analysis/RESEARCH_INTERNSHIP_LITERATURE.md`
  (the Literature folder is not tracked by git).
