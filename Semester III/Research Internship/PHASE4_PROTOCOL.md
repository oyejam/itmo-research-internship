# Phase 4 protocol: what the margin of Phase 3 really did

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Written 2026-12-06, before any Phase 4 code or run. Status: complete (2026-12-07); the results are in `PHASE4_REPORT.md`.

This document fixes the questions, the arms, the sample sizes and the decision rules before the data exist. After the first Phase 4
run it may change only through the amendment log in section 12.

## 1. Purpose

Phase 3 (`PHASE3_REPORT.md`) ended in a weak pass: the calibrated margin P recovered 15.8 and 9.4 points of tight-level success, and
it was not better than a Gaussian margin (B2) or a constant margin (B4). A review of the whole study found three weaknesses in how
that result can be read. Phase 4 tests each of them.

1. **A lower speed limit may be all that acted.** The bound is `max(0.3, 0.5 - r)` and the radius `r` is above 0.2 m/s from the second
   lead on, so for most of the horizon P, B2 and B4 all apply a constant limit of 0.3 m/s. The arm that tests this, a constant limit
   of 0.3 m/s with no forecast uncertainty at all, was not run. B4 does not stand in for it, because its table is made from the
   output of P. So it is not known whether the forecast uncertainty did anything.
2. **The margin was saturated, so the calibration was not tested.** Whether a calibrated radius beats a Gaussian or a constant one can
   only be seen in a form of the margin that responds to the radius over its whole range.
3. **The share of the loss that comes from the horizontal forecast was inferred, not measured.** Phase 3 step 0 used synthetic
   errors. No run gave R-AR an exact horizontal forecast.

Three questions follow, each with its own arms, and two additions that were made before any run (section 12): a test of the adaptation itself
and a harsher sea.

- **Q1.** Does the calibrated margin of Phase 3 (P) do better than a constant speed limit of 0.3 m/s with no uncertainty (arm C03)?
- **Q2.** How much of the loss of R-AR against F0 is due to its horizontal forecast (arm B1xy)?
- **Q3.** When the margin is scaled so that it does not saturate (arms Ps, B2s, B4s), does the calibrated radius do better than the
  Gaussian one or the constant one?
- **Q4.** (descriptive) Does the picture change in a harsher sea, Hs 4.0 m (WMO sea state 6 begins at 4 m; Phase 2 and 3 stopped at 3.0 m)?
- **Q5.** Does adapting the level of the interval add anything over a fixed level (arm Pf against Ps)? This is the ablation of the research
  plan ("fixed against adaptive alpha"), and the second part of the question of whether the online adaptation, the core of adaptive
  conformal prediction, matters.

A result in which nothing beats the constant limit is a valid outcome and is reported as such.

## 2. Frozen baseline

- The frozen files of Phase 3 (`controller.py`, `tracker.py`, `uav.py`, `vessel.py`, `sea.py`, `paper_deck.py`, `metrics.py`) do not change.
  `calibration.py` and `uncertainty_mpc.py` do not change either. The hash of them is written into every result file.
- Changes that are allowed are listed here and tested (section 9): `closed_loop.py` gets a margin gain `lam` (default 1, which gives the
  Phase 3 behaviour exactly) and the record of the share of steps at the floor; `forecast.py` gets one new forecaster kind (section 4).
- Replay check before any run: 12 stored Phase 3 landings (arms P and C0 at Hs 2.0 and 3.0, seeds 3000 to 3002) are rerun with the
  extended code and must be identical to the stored ones, and 6 stored Phase 2 landings (F0 and R-AR) as well.
- Plant, sea, vehicle, tracker, horizon and the settings of the margin that Phase 3 tuned (`v_lim` 0.5 m/s, `v_floor` 0.3 m/s,
  `H_on` 2 m, `gamma` 0.02, 90 % target) are those of Phase 3. Catamaran, rung R5, Hs 2.0 and 3.0 m for the decisions and Hs 4.0 m (peak period
  10.0 s, from the pairing Tp = 5 sqrt(Hs) of Phase 1) for the descriptive cells, R-AR forecaster with the same observation noise. The state
  machine uses the true deck as before. The sea and the deck motion at Hs 4.0 m were checked as in Phase 1 before any landing was run
  there (`e19_sea_hs4.py`, `results/phase4/e19_sea_hs4.json`).

## 3. The arms

| Arm | Forecast | Constraint in DESCENT and FLARE below `H_on` | Purpose |
|---|---|---|---|
| F0 | perfect | none | upper bound |
| B1 | R-AR | none | lower bound (Phase 2) |
| P | R-AR | half width `max(0.3, 0.5 - r)`, `r` adaptive conformal | the Phase 3 arm, rerun on the new seeds |
| C03 | R-AR | half width 0.3 m/s, constant | Q1: a lower limit and no uncertainty |
| B1xy | R-AR for heave, roll, pitch; exact x, y, yaw | none | Q2: horizontal share of the loss |
| Ps | R-AR | half width `max(0.3, 0.5 - lam * r)`, `r` adaptive conformal | Q3 |
| B2s | R-AR | the same with `r` Gaussian (`1.645 * RMS` of the window) | Q3 |
| B4s | R-AR | the same with `r` the constant table of Phase 3 (landing-phase mean radius of P, per sea, channel and lead) | Q3 |
| Pf | R-AR | as Ps, but with a fixed level: `gamma` 0, so the radius is the rolling empirical quantile at the 90 % level of the last 1200 scores and the level never moves | Q5 |

The three scaled arms use the same `lam`. The scaling `lam` multiplies the radius, not the coverage level: the intervals stay 90 %
intervals, and the controller uses a fraction of them. The reason is the range: the bound can move only 0.2 m/s (from 0.5 to 0.3),
while the 90 % radius of the heave rate is 0.19 m/s at 0.1 s, 0.58 at 1 s and 0.66 at 2 s (Hs 3.0). With `lam` of 0.3 or less the
bound is still above the floor at a lead of 1 s.

Pf keeps the window, the delayed scoring, the shadow period and `lam` of Ps and removes only the update of the level. The window itself
follows a change in the error scale slowly (1200 scores, 120 s), so Pf is a rolling quantile and not a frozen one; the contrast Ps against Pf
isolates the update of alpha. The sea is stationary, which favours Pf, and this limit is stated with the result.

For B4s the table of Phase 3 is multiplied by `lam`. It is the mean radius of P at `lam` 1, and the radius of P does not depend on
the controller (it is a property of the forecast), so the table is a fair constant version of the scaled P.

## 4. Forecaster for Q2 (B1xy)

`ArForecaster` for the heave, roll, pitch and their rates, built exactly as in B1 (same history, same observation noise stream), so that
these channels are identical to those of B1. The deck position x, y and the yaw, with their rates, are the true future deck values at
each lead, as in F0. B1xy therefore differs from B1 only through the horizontal channels and from F0 only through the three
vertical channels. It is an oracle for the horizontal part, used to measure a share, not a candidate controller.

## 5. Tuning

Once, on seeds 6300 to 6329 (30 landings per setting, catamaran, Hs 3.0, disjoint from every seed used so far), before the
confirmation. The grid and the rule are fixed here.

- `lam` from {0.1, 0.2, 0.3} for arm Ps. The rule is that of Phase 3: the value with the highest tight-level success among those with
  a mean landing time at most 15 % above B1 (B1 is run on the same seeds); ties go to the shorter time. If none satisfies the time limit
  it is relaxed to 25 % and this is logged. The grid stops at 0.3 so that the bound is not at the floor at a lead of 1 s, which is the
  condition for Q3 to be answerable (section 8, diagnostic).
- The same `lam` is used for B2s, B4s and Pf, and for every sea including Hs 4.0 m (it is not retuned there). No other parameter is tuned:
  C03 has none, and the settings of Phase 3 are kept.
- The table of B4s at Hs 4.0 m, which Phase 3 did not have, is the landing-phase mean radius of arm P of Phase 3 (`lam` 1) on the same tuning
  seeds at Hs 4.0 m, built as the tables of Phase 3 (30 landings, one extra cell).

## 6. Cells and sample sizes

Confirmation: 500 landings per cell, seeds 4000 to 4499 (unused so far), catamaran, Hs 2.0 and 3.0, for the nine arms of section 3,
that is 18 cells (the cells of the decisions). Descriptive: the same nine arms at Hs 4.0 m with 200 landings per cell, seeds 4000 to 4199, that
is 9 more cells. All arms run on the same seeds within a sea, so every contrast is paired. F0, B1 and P are run again on these seeds instead of
reusing the Phase 3 cells, so that no comparison crosses seed sets and the new arms are not tested on the data that suggested them.

There is no screening stage. The cells are fixed here, and no cell is added or dropped after seeing a result.

Compute (Phase 3 experience, 18 workers): a 500-landing cell takes about 15 minutes, so the 18 cells take about 4.5 hours, the 9 cells at
Hs 4.0 m (200 landings) about 1 hour, the tuning about 20 minutes, the replay and tests about 10 minutes. No run is started while another is running.

## 7. Outcomes and statistics

Per landing: outcome class, the touchdown quantities, landing time, the failure causes by limit (as `e15_failure_causes.py`), and for the
margin arms the share of landing-mode steps at which the bound sits at the floor, per lead. Success levels, the paired bootstrap
interval (10 000 resamples), the exact McNemar test, the dropping of approach tumbles from both sides of a pair, the exact interval of rates and the
threshold sweep are those of Phase 2 and Phase 3. The gate level is tight. The decision contrasts below are the confirmatory ones;
all others are descriptive and carry uncorrected p values.

## 8. Decision rules

All contrasts are failure-rate differences at the tight level, read in each of the two seas. "Equivalent" means that the 95 % paired
interval lies inside plus or minus 3 points. The margin of 3 points is that of Phase 3, where the intervals of P against B2 and B4
were about plus or minus 2 to 3 points.

**Q1, the value of the uncertainty in the Phase 3 form (P against C03).**

- *Q1a, a lower limit explains the gain.* P and C03 are equivalent in both seas. The Phase 3 gain is the gain of a constant lower limit
  of the relative vertical speed; the forecast uncertainty added nothing, and the conclusion of Phase 3 is revised to say so.
- *Q1b, the early leads carry value.* C03 is worse than P by at least 3 points with an interval excluding zero in at least one sea,
  and not better than P in the other.
- *Q1c, a plain limit is better.* C03 is better than P by at least 3 points with an interval excluding zero in at least one sea.
- *Q1d, inconclusive.* Anything else; the intervals are reported.

Landing times of P and C03 are compared as well. A difference of more than 10 % makes the contrast time-confounded, and it is then read
from the success rate against landing time, with the caveat stated.

**Q2, the horizontal share (B1 against B1xy against F0).** The share is
`(fail(B1) - fail(B1xy)) / (fail(B1) - fail(F0))` with a paired bootstrap interval, in each sea. No threshold is set; the number is the
result. The failures by cause of B1xy are reported next to it. A share above 0.5 means that the horizontal forecast matters more than the
heave forecast for the tight level, and it changes the order of future work (section 11).

**Q3, the value of the calibration in an unsaturated margin (Ps against B2s and B4s).**

- *Diagnostic first.* In the landing-mode steps of Ps, the average share of steps at which the bound sits at the floor at a lead of 1.0 s
  must be below 50 %. If not, Q3 is declared unanswerable in this form and nothing is concluded about calibration.
- *Q3 strong.* Ps is better than both B2s and B4s by at least 3 points, with intervals excluding zero, in at least one sea, and neither
  is better than Ps by 3 points (interval excluding zero) in the other; the mean landing time of Ps is at most 10 % above each of them.
  The calibration has value in this form.
- *Q3 equivalent.* Ps is equivalent to both in both seas. The result of Phase 3 holds in a margin that is not saturated, and the
  conformal direction is not justified by this use.
- *Q3 other.* Ps is worse than one of them, or the intervals are wide. Reported with the intervals.

Whether the scaled margin beats the constant limit (Ps against C03) is also read, in the same way as Q1, because a scaled margin that
does not beat a constant limit has no use.

**Q4, Hs 4.0 m (descriptive).** No decision rests on this sea, and with 200 landings the 95 % intervals are about plus or minus 6 points, so the
margin of 3 points cannot be shown. What is reported: the tight-level success of F0 (if it is far below 99 %, the tight level is not attainable
in this sea and the standard level is read as well), the same contrasts as above, and the readings of Q1, Q3 and Q5 labelled descriptive.

**Q5, adaptive against fixed level (Ps against Pf).**

- *Adaptation adds value.* Ps is better than Pf by at least 3 points, with an interval excluding zero, in at least one of Hs 2.0 and 3.0, and Pf is
  not better than Ps by that rule in the other.
- *Equivalent.* Ps and Pf are equivalent in both seas. The update of the level adds nothing in a stationary sea, and the coverage that Pf holds
  by its window alone is reported (the flight coverage of Pf against 0.90).
- *Other.* Pf better than Ps, or the intervals wide; reported with the intervals.

**Overall reading.** The results are reported separately and then together. The study is closed with the conformal margin on
the vertical speed in either of two ways. If Q1a and Q3 equivalent hold, the margin direction is closed as a negative finding. If Q1b or
Q3 strong holds, the next step is a changing sea (section 11).

## 9. Implementation and tests (written before running)

- `closed_loop.py`: `lam` (default 1) in `_set_margin`, and per landing the share of steps at the floor per lead. `forecast.py`: kind `ar_xy`.
- Tests (19 in `tests/test_phase4.py`): with `lam` 1 the margin and the landing records are identical to Phase 3 (the replay check); with `lam` 0 the bounds equal
  `v_lim`; with a constant radius `c` and `lam` the half width is `max(v_floor, v_lim - lam * c)`; C03 gives a half width of 0.3 at every lead;
  `ar_xy` has heave, roll, pitch and rates equal to those of `ar` on the same seed, and x, y, yaw and rates equal to the true deck at the
  lead; it reads no deck value for the vertical channels other than the observed ones (the causality test of Phase 2); the floor share
  is 1 for a very large radius and 0 for a zero radius; the existing forecasters are unchanged; with `gamma` 0 the level never moves and the radius is the window quantile, and `gamma` 0 reaches the
  estimator through the calibrator; the nine arms are built as section 3 says; the sea at Hs 4.0 m has the target height, its band holds more
  than 99 % of the energy, and the deck heaves by about a quarter of Hs.
- Experiments: `e16_tune4.py` (section 5), `e17_confirm4.py` (section 6), `e18_report4.py` (sections 7 and 8), `e19_sea_hs4.py` (the check of the
  sea at Hs 4.0 m). Each result file records
  the protocol hash, the code hash and the seeds.

## 10. Threats to validity (to be repeated in the report)

- The sea is still stationary and Gaussian, so a method whose strength is adaptation is still not tested where it should win.
- The scaling `lam` is a new design choice made for this study. A different form of the margin (a bound that scales to zero relative
  speed, a margin on the touchdown time) could give another answer; Q3 answers for this form only.
- B1xy is an oracle for the horizontal channels. The share it gives is the upper bound of what a better horizontal forecast could give.
- One forecaster, one tracker, one hull and one peak period per sea (Hs 4.0 m is one more sea, not a range of periods). The monohull showed no
  effect in Phase 3 and is not rerun here.
- Pf is a rolling quantile, not a frozen one, and the sea is stationary, so Q5 can show at most that adaptation is not needed here.
- At Hs 4.0 m the table of B4s comes from 30 tuning landings and `lam` was tuned at Hs 3.0.
- The success limits are those of Phase 2 and 3 and carry their caveat: the gain exists near the tight limits and vanishes at 1.5 times them.
- The state machine and the height use the true deck.
- Tuning on 30 landings per setting is noisy; the grid has three values and the choice among close values is not informative.

## 11. After Phase 4

Not part of this protocol, each needs its own: other peak periods; a changing sea (a step in Hs during the flight, a forecaster that degrades) where adaptation
can matter; the other two uses of the intervals (alignment schedule and wave-off); an interval on the horizontal deck position, if Q2
shows that the horizontal share is large; a justification of the success limits from a real landing gear or vessel requirement; the
coverage theory of the delayed update.

## 12. Amendment log

2026-12-06, after implementation and before any run of the study (details that sections 3 to 9 left open; no rule, parameter or decision
criterion changed). Code: `landing/forecast.py` (kind `ar_xy`), `landing/closed_loop.py` (`lam`, share of steps at the floor), scripts `e16_tune4.py`,
`e17_confirm4.py`, `e18_report4.py`, tests in `tests/test_phase4.py` (14 tests at that point; 19 after item 9). Replay check: the first 3 stored landings of the Phase 3
cells P Hs 2.0, C0 Hs 3.0, B2 Hs 3.0, B4 Hs 2.0 and of the Phase 2 cells F0 and R-AR at both seas are identical to the stored ones (outcome,
steps, every touchdown metric, and the coverage record).

1. `lam` multiplies the radius that the estimator issues, inside `_set_margin`, for all three scaled arms. For B4s the table of Phase 3 is used
   unchanged and `lam` is applied in the same place, so the three arms differ only in the radius. The coverage records show the unscaled 90 %
   radius, which is the one issued.
2. C03 is the method `zero` with `v_lim` 0.3 m/s and the floor of Phase 3 (0.3 m/s), so the half width is 0.3 m/s at every lead. The script
   stops if the floor of Phase 3 is not 0.3.
3. The share of margin steps at the floor is recorded per lead for every arm with a margin. The diagnostic of Q3 reads the lead of 1.0 s
   (index 10) of Ps, and must hold in both seas.
4. Q1: if one sea shows P better than C03 by the rule and the other shows P worse, the reading is Q1d (inconclusive).
5. Q2: the interval of the share is a paired bootstrap over the seeds that are free of approach tumbles in all three cells (F0, B1, B1xy).
6. The scripts were run on 4 landings per cell into a scratch folder to check that they work; no result file of the study exists yet.

2026-12-06, additions before any run of the study (decided by the author after the first version of this protocol; no existing rule, arm or
parameter changed, and no result of the study had been seen).

7. Arm Pf and question Q5 (fixed against adaptive level), the ablation of the research plan that Phase 3 did not run. It needs no new code
   (`gamma` 0), and adds 2 cells of 500 landings.
8. Hs 4.0 m as a descriptive sea (Q4): 9 cells of 200 landings, peak period 10.0 s. The sea and the deck motion were checked first
   (`e19_sea_hs4.py`): Hs from the records 3.988 to 3.998 m, mean wave height within 1.1 % of the Rayleigh value, kurtosis 2.91 to 3.00,
   skewness within 0.02 of zero, 99.7 % of the spectrum energy inside the band of the realisation, heave standard deviation 1.02 m
   (Hs 3.0: 0.77 m), roll and pitch about 3 degrees and vertical speed 0.77 m/s (Hs 3.0: 0.67). The nine arms land in a few-landing trial at
   Hs 4.0 m. The tuning script gets one more cell (arm P at Hs 4.0 m on the tuning seeds) for the table of B4s. The decisions Q1 to Q3
   remain those of Hs 2.0 and 3.0.
9. Tests: 19 in `tests/test_phase4.py` (5 added for items 7 and 8). The analysis script reads the nine arms and the three seas.

2026-12-07, tuning run (`e16_tune4.py`, seeds 6300 to 6329, 30 landings per setting, catamaran, Hs 3.0; rule of section 5 applied as written,
the 15 % limit was not relaxed). Before it, the full suite of 116 tests passed, which includes the replay check of section 2. B1 on these
seeds: tight 70 %, mean landing time 36.5 s. Arm Ps: `lam` 0.1 gives 60 % in 37.6 s, 0.2 gives 73 % in 37.7 s, 0.3 gives 57 % in 37.9 s; share
of margin steps at the floor at a lead of 1 s 0.00, 0.10 and 0.25. Chosen: `lam` = 0.2. The three results are not monotonic in `lam` and
differ by a few landings out of 30, so the choice is not informative about the best value; the rule was followed because it was fixed before
the run. The tuning result is not evidence for or against the margin. The B4s table at Hs 4.0 m (mean landing-phase radius of the heave
rate) is 0.19 m/s at 0.1 s, 0.66 at 1 s and 0.76 at 2 s.

2026-12-07, confirmation run (`e17_confirm4.py`, 18 cells of 500 and 9 cells of 200 landings) and analysis (`e18_report4.py`). All 10 800
landings landed. No cell was added, dropped or repeated, and no rule or parameter changed. The 27 result files record one and the same
protocol hash, which is that of this file before the present entry and the new status line, and one code hash. Readings by section 8:
Q1 inconclusive (1d); Q2 horizontal share 0.39 and 0.38 (0.59 at Hs 4.0 m); Q3 diagnostic met, reading "other" (no difference found,
intervals partly beyond 3 points); Q5 "other" (the same). Neither condition of the overall reading is met. A second count of the success
rates and the decision contrasts from the raw touchdown values gave the same figures.

## 13. References

- Gibbs, I., Candes, E. (2021). Adaptive conformal inference under distribution shift. Advances in Neural Information Processing Systems 34.
- The statistics and the sources of `PHASE2_REPORT.md` and `PHASE3_PROTOCOL.md`.
- Procházka, J. et al. (2024). Ocean Engineering 313, 119164. The controller.
