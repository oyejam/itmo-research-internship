# Phase 2 protocol: sensitivity of the landing to deck-forecast error

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Written 2026-12-05, before any Phase 2 run. Status: run and reported in `PHASE2_REPORT.md` (2026-12-06); decision: pass.

This document fixes the questions, the outcome measures, the sample sizes and the decision rule before the data exist.
After the first Phase 2 run it may change only through the amendment log in section 12.

## 1. Purpose and decision

Phase 1 showed that the paper's controller (B0) with a perfect deck forecast lands about 99 % of the time on the new plant
(`PHASE1_REPORT.md`). Phase 2 asks the question on which the research direction depends:

> Does landing quality get measurably worse when the deck forecast has the error of a realistic forecaster, and how fast
> does it get worse as the error grows?

The result is a gate. If there is no practically relevant degradation, calibrating forecast uncertainty has nothing to
improve, and the direction has to be re-scoped (section 8). The sensitivity study is also a result of its own.

## 2. Frozen baseline

- Controller B0: the Phase 1 code (48 tests passing). The files that define the controller, the plant and the deck
  (`controller.py`, `tracker.py`, `uav.py`, `vessel.py`, `sea.py`, `paper_deck.py`, `metrics.py`) are frozen. Their SHA-256 hash
  (concatenated in file name order) is written into every Phase 2 results file, and runs with different hashes are not combined.
  `forecast.py`, `closed_loop.py` and `montecarlo.py` are extended for Phase 2 (forecaster factory, cell options). After that
  extension the 36 Phase 1 landings replayed in the Phase 1 check must still be identical, which proves that B0 did not change.
- Main plant: rung R5 of the ladder (nonlinear vehicle, tracker, rotor lag 0.05 s, drag, wind with mean 2 m/s and
  turbulence 0.8 m/s, no measurement noise), catamaran. Reason: it is the most realistic rung with no failure in 160 landings,
  so failures can be attributed to the forecast.
- Secondary plants, used only for the forecasters of section 3.2: R6 (measurement noise) and the monohull.
- Perfect forecast F0 is the reference in every comparison.
- The controller's use of the true deck for the state machine and for the height above the deck in the FAA weights is kept as
  in Phase 1. Only the forecast is degraded (see section 11).

## 3. Forecasters

### 3.1 Synthetic error, to control the error level (family S)

Forecast of the deck pose at lead time `h`: the true pose plus an error on heave, roll and pitch (the three coordinates that
matter for the touchdown):

```
error_c(t, h) = rho * sd_c * (h / H) * a_c(t)
```

- `sd_c` is the standard deviation of coordinate `c` of the deck motion in that sea state (from the Phase 1 statistics).
- `H` = 2 s, the horizon of the paper. The error grows linearly with the lead time, a conservative simplification.
- `a_c(t)` is a unit-variance Ornstein-Uhlenbeck process, independent per coordinate, with correlation time `Tp / 2`, so that
  the error persists over consecutive control steps instead of being white.
- The rates are perturbed consistently, by the time derivative of the pose error. The other deck coordinates are exact.
- Levels `rho` = 0, 0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2 (the last two added by the amendment of section 12). The value 0 is F0.

`rho` is the relative error at the end of the horizon. For the interpretation, each realistic forecaster below is mapped to the
`rho` that gives the same RMS error at `h` = 2 s (section 5, step 0).

### 3.2 Realistic forecasters (family R)

All observe the deck pose with measurement noise (heave 2 cm, roll and pitch 0.1 degrees, white, independent); these values
are assumptions of the study.

- R-hold: constant velocity extrapolation of the last observed state (already in `landing/forecast.py`).
- R-AR (this is B1 of the research plan): per coordinate, an autoregressive predictor of order 30 at 10 Hz, refitted by least
  squares on the last 120 s of observations every 1 s, applied recursively over the horizon. Other coordinates use R-hold. It
  uses only past observations (tested, section 9). A neural predictor is out of scope for Phase 2.

## 4. Factors and cells

| Factor | Levels |
|---|---|
| Sea state (Hs m, Tp s) | (0.5, 3.5), (1.0, 5.0), (2.0, 7.0), (3.0, 8.7) |
| Synthetic error `rho` | 0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2 on Hs 1.0 and 3.0 only |
| Realistic forecaster | R-hold, R-AR on all four seas |
| Reference | F0 on all four seas |
| Horizon `N` (steps of 0.1 s) | 20 (the paper); 10 and 30 only for F0 and R-AR at Hs 3.0 |

Screening: 4 (F0) + 14 (synthetic) + 8 (realistic) + 4 (horizon) = 30 cells of 100 landings. Confirmation: section 7.

## 5. Procedure

0. **Forecast error characterisation** (no landings). For each sea, both hulls and each realistic forecaster, 20 realisations of
   15 minutes: RMS error of heave, roll and pitch at `h` = 0.5, 1.0, 1.5, 2.0 s, and the equivalent `rho`. If the realistic
   forecasters lie above `rho` = 0.4 in some sea, the grid is extended upward (an amendment, section 12). If they lie below
   0.05 everywhere, the grid is extended downward.
1. F0 cells (screening). From them the gate level (section 6) is fixed.
2. Synthetic and realistic cells, screening.
3. Horizon cells.
4. Confirmation cells chosen by the rule of section 7.
5. Analysis exactly as in section 6, then the report.

## 6. Outcomes, analysis and the gate

**Per landing**: outcome class (landed, approach tumble, landing crash, timeout), horizontal position error, speed along the
deck normal, horizontal relative speed, tilt mismatch, landing time. Approach tumbles are reported separately and excluded
from the forecast analysis (they happen far from the deck); their count is always shown.

**Success levels**, fixed now:

| Level | Position | Normal speed | Horizontal speed | Tilt mismatch |
|---|---|---|---|---|
| loose (paper) | 1.0 m | 1.2 m/s (vertical, world axes) | not used | not used |
| standard (Phase 1 strict) | 0.5 m | 0.8 m/s | 1.0 m/s | 8 degrees |
| tight (new) | 0.3 m | 0.5 m/s | 0.5 m/s | 4 degrees |

The tight level is chosen so that it lies within a factor of two of the typical Phase 1 touchdown speed (median 0.37 m/s)
and is therefore sensitive to degradation. It is not claimed as an engineering limit. Results are also shown as success rate
against threshold (tilt and normal speed swept), so no conclusion rests on one cutoff.

**Statistics.**
- Rates: exact (Clopper-Pearson) 95 % intervals. Paired contrasts against F0 on the same seeds: exact McNemar test and the
  paired difference with a bootstrap 95 % interval (10 000 resamples).
- Continuous outcomes: paired differences against F0 with bootstrap intervals, Wilcoxon signed-rank test, the 95th percentile
  and the mean of the worst 5 % (CVaR95).
- Seeds: screening 2000 to 2099, confirmation 3000 to 3499. Disjoint from the Phase 1 evaluation seeds (1000 to 1039) and the
  tuning seeds (1 to 3). In every cell landing `i` uses the same start, sea and wind; the forecast error stream is seeded from
  the landing seed and is independent of the other random numbers.
- Only the gate contrasts below are confirmatory. All other comparisons are descriptive; if tested, p values are Holm-corrected
  and labelled exploratory.

**Gate level.** The gate uses the tight level if F0 success at the tight level is at least 90 % in the cell (Hs 2.0 and 3.0, both
checked on the F0 screening cells before any other cell is analysed). Otherwise it uses the standard level.

**Gate contrast.** In at least one sea with Hs of 2.0 or 3.0 m, a realistic forecaster (R-hold or R-AR) has a failure rate at the
gate level that exceeds that of F0 by at least 5 percentage points, with the 95 % paired interval excluding zero.

## 7. Confirmation

The 500-landing confirmation uses F0, R-hold and R-AR at Hs 2.0 and 3.0 (6 cells), plus the synthetic level that is the first to
reach a 5 point difference in screening, in the sea where it first does so. Confirmation is where the gate is decided. A screening
difference that does not reproduce in confirmation does not count.

## 8. Decision

- **Pass.** The gate contrast holds in confirmation. Calibrating the forecast uncertainty has something to improve. Go to
  Phase 3 (calibration and its three uses).
- **Conditional.** The contrast holds only for synthetic `rho` above the highest realistic equivalent value. The problem exists
  only for forecasters worse than those tested. Then the next step is a better, data-driven forecaster (and a check whether
  such forecasters would be worse in real sea data), before any conformal work.
- **Fail.** No relevant degradation for R-hold, for R-AR, or for any synthetic level up to `rho` = 0.8 (all paired differences
  within 2 points and intervals that include zero, at every level; the original limit of 0.4 was raised by the amendment of section 12). B0 with this plant is robust to forecast error. Stop the conformal direction as framed, and report this as a
  result. Candidate re-scopes: the harder deck (monohull, Hs above 3 m), the approach phase, wave-off decisions, or a
  different failure mechanism.
- A difference that appears only in continuous outcomes (tilt, speed) and not in any success rate is reported as such and
  discussed; it does not by itself pass the gate.

## 9. Implementation and tests (to be written before running)

- `landing/forecast.py`: `SyntheticErrorForecaster`, `ArForecaster`, noisy observation wrapper. `run_landing` passes the
  forecaster a noisy copy of the deck (the state machine and the metrics keep the true deck).
- Tests: F0 returns the truth; the synthetic error has RMS `rho * sd * h / H` within 5 % over a long record; the error is
  correlated over time; rates equal the derivative of the pose error; the AR forecaster is causal (changing future samples
  does not change its output); it predicts a sum of sinusoids with small error; every forecaster is reproducible from its seed.
- Experiments: `e04_forecast_error.py` (step 0), `e05_screen.py`, `e06_confirm.py`, `e07_report.py`. Results in
  `results/phase2/`, each with the protocol file hash, the code hash and the seed list.

## 10. Compute

From Phase 1: a 40-landing nonlinear cell takes about 80 to 160 s on 18 workers. Screening (30 cells of 100) takes about 2 to
4 hours. Confirmation (7 cells of 500) takes about 3 to 4 hours. The `N` = 30 cells are slower than the others.

## 11. Threats to validity (to be repeated in the report)

- The synthetic error structure (linear growth with lead, Ornstein-Uhlenbeck persistence) is a modelling choice.
- R-AR is applied to a stationary Gaussian sea, a favourable case. Real vessel motion is nonstationary and nonlinear, so the
  degradation found here is probably a lower bound for the realistic forecasters.
- The controller's height above the deck and the state machine use the true deck. In practice they are measured, so the effect of
  a deck estimation error is understated.
- The hull parameters, rotor lag, drag and the wind are assumptions (Phase 1 limitations apply).
- A single UAV and a single tracker. Another tracker could change how much of the forecast error reaches the touchdown.
- Landing is declared at 0.1 m above the deck. There is no contact model.

## 12. Amendment log

2026-12-05, before the first run: the code freeze of section 2 was narrowed from all of `landing/` to the controller, plant and
deck files, and the replay check added, because the forecasters have to be added to `landing/forecast.py`. No decision rule changed.

2026-12-05, after step 0 (`e04_forecast_error.py`, run under the text above) and before any landing was run. Step 0 gave an equivalent
`rho` of 0.54 to 0.91 for R-AR and 1.7 to 7.7 for R-hold, so both lie above the planned highest level, and the rule of section 5 applies.
The synthetic levels are extended to 0, 0.05, 0.1, 0.2, 0.4, 0.8, 1.6, 3.2 (sections 3.1 and 4). R-hold in roll and pitch (4.0 to 7.7)
stays above the new top level, and R-hold is judged by its own landings, not by the synthetic mapping. The synthetic screening grows
from 10 to 14 cells (7 levels on Hs 1.0 and 3.0), the screening total from 26 to 30 cells of 100 landings. A check of the R-AR settings
on separate seeds (5000 and up; order 20 to 100, window 120 and 300 s, noise on and off, Hs 1.0 and 3.0, catamaran) showed that
nothing is gained by changing them: with the observation noise the equivalent `rho` is 0.46 to 0.81 for the chosen setting (order
30, 120 s) and 0.37 to 0.72 for the largest setting tried (order 100, 300 s), mostly a gain in heave, which is a larger and slower predictor and
runs the risk of exploiting the finite number of sinusoids that make up the simulated sea. R-AR is kept as specified in section 3.2.
Because R-AR sits at `rho` 0.5 to 0.9, the limit in the "fail" outcome of section 8 is raised from 0.4 to 0.8, so that a pass or fail
cannot rest on levels below the realistic forecaster. This makes failing harder, not easier.

2026-12-05, gate level fixed (not an amendment, the rule of section 6 applied). F0 screening cells (seeds 2000 to 2099, 100 landings
each): 100 of 100 landed in all four seas, no tumble, no crash. Tight-level success: Hs 0.5 100, Hs 1.0 99, Hs 2.0 99, Hs 3.0 100
landings. It is at least 90 % at Hs 2.0 and 3.0, so the gate level is **tight**. No other cell had been looked at.

2026-12-06, screening analysed (`e07_report.py screen`, all 30 cells, 100 landings each, seeds 2000 to 2099, same code hash in every
file; the four F0 files carry the protocol hash from before this log entry, nothing in the rules changed). At the tight level the
failure rate exceeds F0 by 33 and 36 points (R-AR) and 44 and 49 points (R-hold) at Hs 2.0 and 3.0, all intervals excluding zero,
so the gate contrast holds in screening. At the standard level the differences are 0 to 6 points, at the loose level 0. The first
synthetic level to reach the 5 point margin in screening is `rho` = 0.2 at Hs 3.0 (12 points; at Hs 1.0 the first is 0.8). The
confirmation cells follow from section 7: F0, R-hold and R-AR at Hs 2.0 and 3.0, and the synthetic cell rho 0.2 at Hs 3.0, 500
landings each, seeds 3000 to 3499. Screening is not evidence for the decision, only confirmation is.

2026-12-06, confirmation run and read (7 cells, 500 landings, seeds 3000 to 3499, same code hash). Before the report, a cross-check of
the protocol against what was run found that section 2 names two secondary plants (R6 with measurement noise, and the monohull) for
the realistic forecasters, and that neither section 4 nor the cell count lists them. They are run as descriptive robustness cells:
F0, R-hold and R-AR at Hs 3.0 on each, 100 landings, seeds 2000 to 2099 (`e05_screen.py secondary`). They cannot change the gate
decision, which rests on the confirmation cells alone, and they are reported as such.

## 13. Out of scope

Conformal calibration and its uses, neural forecasters, hardware, and any change to B0 or to the tracker (including the
approach-phase tumbles).

## 14. Relation to `RESEARCH_PLAN.md`

This protocol is the "Sensitivity study B0 and B1" phase of the plan and its go/no-go test (clear degradation with forecast
error). Deliberate differences from the general evaluation protocol of the plan, section 4:

- Sea states: one peak period per sea state (as in Phase 1) and Hs 0.5 to 3.0 m, not three peak periods and Hs up to 4 m.
  The full grid belongs to the publishable sensitivity study and to Phase 3, after the gate.
- Sample size: the plan asks for at least 500 landings per cell. Phase 2 uses 100 for screening and 500 only for the cells that
  decide the gate (section 7). The 500-landing grid is added if the gate passes.
- Plants: the nonlinear plant only. The linear plant was already used as the reproduction check in Phase 1.
- B0 is the paper's controller with its own predictor. In the paper's setting that predictor is exact, so B0 is F0 here. B1 is the
  same controller with the autoregressive forecaster (R-AR). B2, B3 and P belong to Phase 3.
- Coverage, wave-off rate and interval width are Phase 3 metrics and are not used here.
