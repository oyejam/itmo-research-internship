# Phase 2 report: how the landing depends on the error of the deck forecast

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Status: Phase 2 complete (runs 2026-12-05 and 2026-12-06). The protocol is `PHASE2_PROTOCOL.md`; it was fixed before any
landing was run and changed afterwards only through its amendment log (section 12 of the protocol).

## 1. Aim and result in one paragraph

Phase 1 gave a test bed on which the paper's controller (B0) lands about 99 % of the time with a perfect forecast of the deck
motion. Phase 2 asked whether the landing gets measurably worse when the forecast has the error of a realistic forecaster. It does.
With the gate level fixed beforehand (the tight level: 0.3 m, 0.5 m/s, 0.5 m/s, 4 degrees), a forecaster that only sees noisy
observations of the deck has a failure rate that is 29 to 55 percentage points higher than the perfect forecast, in 500 paired
landings per cell, with intervals that exclude zero in all four tested cells. The decision of the protocol is therefore **pass**.
The size of the effect depends strongly on the success limits: for the catamaran it is large at the tight level, small (0 to 6 points)
at the standard level, and absent at the level of the paper. On the monohull, which rolls more, it shows at every level in the 100-landing descriptive cells. The
conclusion that follows is that forecast error costs the precision and softness of the touchdown, and, on a harder deck, landings
as well. It did not cause crashes or timeouts in any catamaran cell with a realistic forecaster.

## 2. What was done

Plant: rung R5 of Phase 1 (nonlinear vehicle with tracker, rotor lag 0.05 s, drag, wind of mean 2 m/s and turbulence 0.8 m/s),
catamaran, controller B0 with horizon 20 steps of 0.1 s. Only the forecast of the deck motion changes between cells. The controller
and plant files are frozen; the SHA-256 hash of them is the same in all 43 landing files. The 36 Phase 1 landings replay identically
after the Phase 2 code was added, and 59 tests passed at that point.

Forecasters (`landing/forecast.py`, tests in `tests/test_forecast.py`):

| Name | What it is |
|---|---|
| F0 | the true future deck motion (the reference; the paper's predictor is exact in its setting) |
| S, level rho | the truth plus an error of heave, roll and pitch of size `rho * sd * (h / 2 s)` at lead `h`, correlated in time (Ornstein-Uhlenbeck, correlation time Tp / 2) |
| R-hold | constant velocity extrapolation of the observed deck, observation noise 2 cm in heave and 0.1 degrees in roll and pitch |
| R-AR (B1 of the plan) | autoregressive predictor, order 30, fitted on the last 120 s of the same noisy observations, refitted every second |

Both realistic forecasters read only the past (checked by a test that gives them a deck which raises an error on any other
access). The observation noise levels are assumptions.

Statistics: exact (Clopper-Pearson) intervals for rates, paired comparisons on common seeds with a bootstrap interval (10 000
resamples) and the exact McNemar test, approach tumbles dropped from both sides of a pair. Only the gate contrast is confirmatory.

## 3. Results

### 3.1 Forecast error of the realistic forecasters (step 0, `e04_forecast_error.py`)

20 realisations of 15 minutes per sea and hull. The equivalent `rho` is the RMS error 2 s ahead divided by the standard deviation
of the coordinate. Catamaran, Hs 3.0 m:

| Forecaster | heave 0.5 / 1 / 1.5 / 2 s (m) | roll at 2 s (deg) | pitch at 2 s (deg) | equivalent rho (heave, roll, pitch) |
|---|---|---|---|---|
| R-AR | 0.08 / 0.19 / 0.33 / 0.43 | 2.5 | 2.1 | 0.59, 0.77, 0.70 |
| R-hold | 0.13 / 0.41 / 0.80 / 1.27 | 14.4 | 11.9 | 1.72, 4.52, 4.00 |

R-AR has an equivalent rho of 0.54 to 0.91 in every sea and hull, so it is only moderately better than a forecast that says the deck
stays at its mean (rho of 1). R-hold is much worse because the extrapolation of a noisy rate over 2 s, a large part of a wave period,
is bad; its error grows faster than linearly with the lead time. A check of the R-AR setting on other seeds (order 20 to 100, window
120 and 300 s, `e04b_ar_check.py`) gave 0.37 to 0.72 for the largest setting against 0.46 to 0.81 for the one used, with the gain
mostly in heave, so the setting does not change the picture; the observation noise limits roll and pitch more.

### 3.2 The reference

F0 landed 100 of 100 in each sea at Hs 0.5, 1.0, 2.0 and 3.0 m (screening) and 500 of 500 at Hs 2.0 and 3.0 (confirmation), with no
approach tumble and no crash. Tight-level success is 99.2 % at Hs 2.0 and 99.0 % at Hs 3.0 (500 landings). This fixed the gate level
at tight, before any other cell was analysed.

### 3.3 The gate (confirmation, 500 paired landings per cell, seeds 3000 to 3499)

Failure rate of the forecaster minus that of F0, in percentage points (95 % bootstrap interval):

| Cell | tight level | standard level | loose level | landed |
|---|---|---|---|---|
| R-AR, Hs 2.0 | +28.8 (24.8 to 32.8) | +0.4 (0.0 to 1.0) | 0 | 500 of 500 |
| R-AR, Hs 3.0 | +37.2 (32.8 to 41.6) | +1.4 (0.4 to 2.6) | 0 | 500 of 500 |
| R-hold, Hs 2.0 | +46.8 (42.2 to 51.2) | +4.0 (2.4 to 5.8) | 0 | 500 of 500 |
| R-hold, Hs 3.0 | +54.8 (50.4 to 59.2) | +6.4 (4.4 to 8.6) | 0 | 500 of 500 |
| S, rho 0.2, Hs 3.0 | +7.0 (4.6 to 9.6) | 0.0 | 0 | 500 of 500 |

Tight-level success rates: F0 99.2 and 99.0 %, R-AR 70.4 and 61.8 %, R-hold 52.4 and 44.2 %, S(0.2) 92.0 % (Hs 2.0 and 3.0 where two
values are given). The gate contrast, a difference of at least 5 points with an interval excluding zero, holds in all four
realistic cells and reproduces the screening result (R-AR +33 and +36, R-hold +44 and +49 points).

### 3.4 What changes at touchdown

Confirmation, Hs 3.0, median and 95th percentile of the landings that landed:

| Cell | position error (m) | normal speed (m/s) | horizontal speed (m/s) | tilt mismatch (deg) |
|---|---|---|---|---|
| F0 | 0.053 / 0.126 | 0.368 / 0.413 | 0.115 / 0.340 | 0.44 / 1.02 |
| R-AR | 0.162 / 0.410 | 0.418 / 0.624 | 0.143 / 0.380 | 0.64 / 1.57 |
| R-hold | 0.221 / 0.500 | 0.389 / 0.680 | 0.208 / 0.564 | 1.03 / 3.16 |

The position error of R-AR is about three times that of F0 (paired mean difference +0.126 m, interval 0.116 to 0.137), the normal
speed rises by 0.064 m/s (0.054 to 0.075) and its tail by about 0.2 m/s. The F0 touchdown speed has a worst case of 0.41 m/s, close
below the 0.5 m/s of the tight level, so a modest rise puts many landings above it. At the tight level, R-AR at Hs 3.0 fails the
position limit in 79 and the normal speed limit in 136 of 500 landings (a landing can fail on both). Tilt is almost never the cause.

Where these two kinds of failure come from was found later, in step 0 of Phase 3 (`results/phase3/e10_attribution.md`, 100 landings
per cell, Hs 3.0). A synthetic error on heave alone gives 56 % tight success, on roll alone 99 %, on pitch alone 100 %, on all three
57 %; the failures are all of normal speed. So the normal speed failures come from the error of the heave forecast. The position
failures (20 of 100 for R-AR, 1 of 100 for the synthetic error) do not. They come from the part of R-AR that the synthetic family leaves
exact: R-AR and R-hold extrapolate the deck position x, y and the yaw at constant velocity, and at Hs 3.0 the RMS error of that
extrapolation is 0.41 m in x and 0.57 m in y at 2 s (`results/phase3/e10_horizontal_forecast_error.json`). The Phase 2 conclusion
stands for the forecasters as defined, but the loss has two separate causes, the heave forecast and the horizontal forecast, and
only the first is covered by the synthetic scale.

### 3.5 Synthetic error and the realistic forecasters (screening, 100 landings per cell)

At Hs 3.0 the tight-level success falls from 100 % (rho 0.05) to 88 (0.2), 67 (0.4), 53 (0.8), 26 (1.6) and 16 % (3.2); at Hs 1.0 it
falls later (82 % at rho 0.8, 56 % at 1.6, 28 % at 3.2), because the same rho is a smaller absolute error in a calmer sea. The
level of rho that first gives a difference of 5 points from F0 is 0.2 at Hs 3.0 and 0.8 at Hs 1.0. Standard-level failures become clear at
rho 0.8 at Hs 3.0 (12 points), and the first failures at the loose level come at rho 1.6 (one timeout) and 3.2 (9 of 100 did
not land: 5 crashes and 4 timeouts).

The synthetic scale and R-AR agree in the total (`figures/phase2_screen.png`): at its measured rho of 0.69 at Hs 3.0, R-AR has tight
success of 64 %, between the synthetic values at 0.4 (67 %) and 0.8 (53 %). The agreement is partly a coincidence of the totals
(section 3.4): the synthetic error fails mostly on normal speed, R-AR on normal speed and on position. The synthetic scale does not
predict R-hold. R-hold has a nominal rho of 3.4 at
Hs 3.0 but 51 % tight success, where synthetic rho 3.2 gives 16 %. The error of R-hold has a different shape: the synthetic error is linear in the
lead time, while R-hold grows faster than linearly (heave 0.13 m at 0.5 s and 1.27 m at 2 s), so for the same value at 2 s it is
smaller early in the horizon. Why the controller tolerates that better was not tested. One number per forecaster is therefore a
good summary only for forecasters with a similar error shape.

### 3.6 Horizon (screening, Hs 3.0, one cell of 100 each)

| N (steps of 0.1 s) | F0 tight success | R-AR tight success |
|---|---|---|
| 10 | 93 % | 38 % |
| 20 | 100 % | 64 % |
| 30 | 98 % | 64 % |

A shorter horizon is worse for both, and the gap between F0 and R-AR is largest there. A longer horizon than the paper's does not
help R-AR. These are single cells and descriptive.

### 3.7 How much the conclusion depends on the success limits (`e08_threshold_sweep.py`)

All four tight limits scaled together by a factor k (confirmation landings). Difference from F0 in failure points, Hs 3.0:

| k | limits (m, m/s, m/s, deg) | R-AR | R-hold |
|---|---|---|---|
| 1.0 | 0.30, 0.50, 0.50, 4.0 | +37.2 | +54.8 |
| 1.25 | 0.38, 0.63, 0.63, 5.0 | +11.6 | +26.8 |
| 1.5 | 0.45, 0.75, 0.75, 6.0 | +2.4 | +13.6 |
| 1.67 | 0.50, 0.84, 0.84, 6.7 | +1.2 | +6.4 |
| 2.0 | 0.60, 1.0, 1.0, 8.0 | +0.4 | +2.2 |

For R-AR the margin of 5 points is kept up to about 1.25 times the tight limits and is gone at 1.5 (+1.0 at Hs 2.0, +2.4 at
Hs 3.0). For R-hold it holds up to 1.5 at Hs 2.0 (+10.2) and up to 1.67 at Hs 3.0 (+6.4). So the pass depends on the limits being tight. They were fixed before the data, from the F0 touchdown speed
(median 0.37 m/s), and are not claimed as an engineering limit.

### 3.8 Other plants (descriptive, Hs 3.0, 100 landings each, seeds 2000 to 2099)

| Plant | F0 standard / tight | R-AR standard / tight | R-hold standard / tight |
|---|---|---|---|
| R6 (measurement noise 3 cm, 0.25 deg) | 100 / 94 % | 90 / 52 % | 84 / 43 % |
| Monohull | 84 / 62 % | 64 / 18 % | 75 / 20 % |

With measurement noise the effect is the same size as without (R-AR +42 points at the tight level, R-hold +51), and one landing crash
occurred in each realistic cell. On the monohull, F0 itself does not meet the standard level in 16 % of the landings (the deck rolls
6.6 degrees RMS and the tilt mismatch limit binds), and the forecast error adds 20 points at the standard level for R-AR and 9 for
R-hold (interval 1 to 17), and lowers the loose-level success to 93 and 98 %. On a harder deck the effect is therefore not confined
to the tight level.

## 4. Decision

By section 8 of the protocol: **pass**. The gate contrast holds in confirmation for both realistic forecasters in both seas, at the
level fixed beforehand, and the synthetic error shows the dose response that a calibrated treatment of forecast uncertainty would
act on. The case for going on to Phase 3 rests on these points:

- There is room to improve. The gap between R-AR and F0 is 29 to 37 points at the tight level on the catamaran, so a method that
  closes part of it can be measured with a few hundred landings.
- The error that matters is of the size of a realistic predictor (rho near 0.7), not a contrived one.
- The effect is on the quality of the touchdown, and on landing success where the deck is harder (monohull).

What the result does not support:

- A claim that forecast error makes landings fail at the paper's criterion on the catamaran. It does not (zero loose-level failures
  in 2,400 landings of R-hold and R-AR at Hs 2.0 and 3.0, screening and confirmation together, and no approach tumble in any of the 7,100
  landings of the 43 cells).
- A claim about the size of the effect that does not name the limits it is measured at (section 3.7).
- A claim about real vessels. The sea is a Gaussian sum of sinusoids, the vessel is a linear response model, and the forecaster
  is applied in a stationary state.

## 5. What this means for Phase 3

The next question is whether the controller can use an estimate of how wrong its forecast is. Three things follow from Phase 2.
First, the reference points are known: F0 is the upper bound and R-AR is the lower bound (B1), with 29 to 37 points between them at
the tight level on the catamaran. Second, the monohull is the setting where a gain is worth most for the landing rate, so Phase 3
should include it from the start. Third, the success limits have to be reported together with a sweep, as in section 3.7, because the
size of any gain depends on them in the same way. A protocol for Phase 3 should be written and fixed before it is run, in the same
way as for Phase 2.

## 6. Limitations

- The synthetic error structure (linear growth with the lead, exponentially correlated in time) is a modelling choice, and it
  does not describe R-hold (section 3.5). It perturbs only heave, roll and pitch; the realistic forecasters also carry a horizontal
  forecast error (section 3.4) that it does not represent.
- The sea is a finite sum of 120 sinusoids and the vessel a linear response model. A long-order predictor could exploit the finite
  number of components; R-AR with order 30 does not, but real vessel motion is also nonstationary and nonlinear, so the error of R-AR
  here is probably a lower bound on the error of the same method at sea.
- The controller's state machine and the height above the deck use the true deck motion. In practice they are measured, so the effect
  of a deck estimation error is understated.
- The observation noise (2 cm, 0.1 degrees) is an assumption. The AR check shows that it matters more than the model order.
- The tight level is a choice made for sensitivity (section 3.7). It was fixed from the F0 touchdown speed before the data and tested
  by a sweep, but it is not an engineering requirement.
- The hulls, rotor lag, drag and wind are assumptions (Phase 1 limits apply). One UAV and one tracker were used.
- The screening cells have 100 landings. The horizon and the other-plant cells were not confirmed with 500, and they are descriptive.
- Landings are declared at 0.1 m above the deck. There is no contact model.
- The cause of the three approach tumbles in Phase 1 was not found. None occurred in Phase 2 (7,100 landings counted), but this does not explain
  them.
- Comparisons other than the gate contrasts carry uncorrected p values and are descriptive.

## 7. Changes to the protocol after its first run (all logged in its section 12)

1. The code freeze was narrowed to the controller, plant and deck files, with a replay check, before any run.
2. After step 0 the synthetic grid was extended from 0.8 to 1.6 and 3.2, and the limit in the "fail" outcome raised from 0.4 to 0.8,
   because R-AR lies at rho 0.5 to 0.9. The R-AR setting was kept after a check on other seeds.
3. The gate level (tight) was fixed from the F0 cells and recorded before any other cell was analysed.
4. A check of the protocol against what was run found that the secondary plants had not been run. They were run afterwards as
   descriptive cells and cannot change the decision.

## 8. Reproducing

From the folder `Research Internship/`, with the environment of `requirements.txt` (about 6 minutes for the 116 tests of the whole project; the
experiment times are for 18 workers):

```powershell
python -m pytest
python experiments/e04_forecast_error.py 18          # 1 minute
python experiments/e05_screen.py f0 18 100           # 12 minutes
python experiments/e05_screen.py rest 18 100         # about 4 hours (the N = 30 cells dominate)
python experiments/e07_report.py screen
python experiments/e06_confirm.py 18 500             # 1.7 hours
python experiments/e07_report.py confirm
python experiments/e08_threshold_sweep.py
python experiments/e05_screen.py secondary 18 100    # 18 minutes
```

Results: `results/phase2/`; figures:
`figures/phase2_*.png`.

## 9. References

- Procházka, J. et al. (2024). Ocean Engineering 313, 119164. The reproduced paper.
- Clopper, C. J., Pearson, E. S. (1934). The use of confidence or fiducial limits illustrated in the case of the binomial. Biometrika
  26(4), 404 to 413. Intervals of the success rates.
- McNemar, Q. (1947). Note on the sampling error of the difference between correlated proportions or percentages. Psychometrika
  12(2), 153 to 157. The paired test on the same seeds.
- Efron, B. (1979). Bootstrap methods: another look at the jackknife. Annals of Statistics 7(1), 1 to 26. The paired intervals.
- Wilcoxon, F. (1945). Individual comparisons by ranking methods. Biometrics Bulletin 1(6), 80 to 83. The signed-rank test.
- Rockafellar, R. T., Uryasev, S. (2000). Optimization of conditional value-at-risk. Journal of Risk 2(3), 21 to 41. The mean of the
  worst 5 % (CVaR95).
- Box, G. E. P., Jenkins, G. M., Reinsel, G. C. (2008). Time Series Analysis: Forecasting and Control, 4th ed. Wiley. The
  autoregressive predictor.
