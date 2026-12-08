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
- `PHASE4_PROTOCOL.md`: fixed protocol of a follow-up study that tests whether the gain of Phase 3 comes from the forecast
  uncertainty or from a lower speed limit, how much of the loss is due to the horizontal forecast, whether the calibration helps when
  the margin is not saturated, whether adapting the level beats a fixed level, and what happens in a harsher sea (Hs 4.0 m).
- `PHASE4_REPORT.md`: Phase 4 result. A constant limit of 0.3 m/s with no uncertainty does about as well as the calibrated margin of
  Phase 3; no benefit of the calibration was found in a scaled margin; about 38 % of the loss is due to the horizontal forecast.
- `PHASE5_PROTOCOL.md` and `PHASE5_REPORT.md`: equivalence test with 2500 paired landings per sea. The calibrated margin and the constant
  limit of 0.3 m/s are equivalent within 3 points, so the gain of Phase 3 is the gain of a lower speed limit.
- `report/`: the full report of the Research Internship, all five phases (six chapters, `report.tex`, PDF `report.pdf` and Word
  `Report_ResearchInternship.docx`), with its build scripts and the check of the references (`REFERENCE_CHECK.md`).
- `landing/`: the simulator and controller package. `tests/`: 116 tests (97 up to Phase 3, 19 for Phase 4). `experiments/`: e01 to e21 scripts (e16 to e19 belong to Phase 4, e20 and e21 to Phase 5).
  `results/phase1/` to `results/phase5/` and `figures/`: outputs.
- Run the tests with `python -m pytest` from this folder (about 5 minutes).
- The supporting literature scan is kept locally in `Literature/Gap analysis/RESEARCH_INTERNSHIP_LITERATURE.md`
  (the Literature folder is not tracked by git).
