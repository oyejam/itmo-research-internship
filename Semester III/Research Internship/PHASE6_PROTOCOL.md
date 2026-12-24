# Phase 6 protocol: does the interval keep its coverage when the sea changes?

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Written 2026-12-09, before any Phase 6 code was added to the repository and before any run of the study. Status: parts A and B run (see the amendment log and results/phase6).

This document fixes the questions, the cells, the sample sizes and the decision rules before the data exist. After the first run of the study it
may change only through the amendment log in section 11.

## 1. Why this test

The report ends with one open objection: the sea never changes in any of the runs of Phases 1 to 5. The adaptive interval (arm P) is meant for
conditions that change, and the only evidence of its adaptation so far is a unit test in which the coverage returns to the target after a change
of the error scale (the discussion chapter of the report, section on what the results do not show). The literature points to the same place. Tamuly et al. find that
the coverage of an online-updated interval recovers late after an abrupt change of conditions, and de Paula et al. state that the error estimate of
their landing controller is reliable only once it has adapted after a turn. So the first thing to establish is simple and has not been measured
here: after a change of sea state, does the interval of P keep its coverage, and do the Gaussian interval, the fixed-level conformal interval and a
constant table fail to do so?

## 2. The pilot, and what it changed in the plan

Before this protocol was written, a pilot ran with prototype code kept outside the repository, to learn what a changing sea does to the existing
arms. It used seeds 90000 and up, which the study does not use, and it is design information only. No decision of the study rests on it.

**Landings (24 per cell, catamaran, plant R5).** The sea changed between Hs 1.0 m (peak period 5.0 s) and Hs 3.0 m (8.7 s), starting 15 s or 25 s
after take-off and taking 10 s.

| Cell | F0 | B1 | C03 | P |
|---|---|---|---|---|
| calm to rough, start 15 s | 100 | 67 | 71 | 67 |
| calm to rough, start 25 s | 100 | 42 | 71 | 71 |
| rough to calm, start 15 s | 100 | 71 | 96 | 96 |
| rough to calm, start 25 s | 100 | 71 | 79 | 79 |

Tight-level success in per cent. P and C03 give the same result in all four cells. The reason is the one found in Phase 4: the bound
`max(0.3, 0.5 - r)` is at its floor in 97 to 100 % of the margin steps from a lead of 0.5 s on, in every changing cell, so P applies a constant
limit of 0.3 m/s. The margin starts 33 to 38 s after take-off. Constant limits from 0.45 to 0.1 m/s in the calm and the rough sea (24 landings per
setting) showed no gain from limits tighter than 0.3 m/s, while the landing time grew from +3 s (0.3) to +14 s (0.1) over a run with no limit.
A limit of 0.45 m/s gave most of the gain in the calm sea, so a margin that follows the radius could save about 2 s of landing time there and
nothing more. A landing-level study of a changing sea with this form of margin would therefore reproduce the equivalence of Phase 5 at a cost of
many hours, and it cannot show whether the interval itself works.

**Forecast and interval, no landings (60 flights of 300 s per cell, same seas, change at 15 s).** The coverage of the 90 % interval of the heave
rate, in the window 25 to 45 s (the 20 s after the change is complete), calm to rough:

| Method | 0.5 s | 1.0 s | 2.0 s |
|---|---|---|---|
| P (adaptive conformal) | 0.94 | 0.94 | 0.93 |
| fixed-level conformal (gamma 0) | 0.56 | 0.47 | 0.65 |
| Gaussian | 0.63 | 0.58 | 0.70 |
| constant table of the calm sea | 0.46 | 0.35 | 0.66 |
| constant table of the rough sea | 0.72 | 0.75 | 0.82 |

In the window 45 to 85 s, P is at 0.91 to 0.93 and the fixed-level and Gaussian intervals at 0.83 to 0.89. P gets there by widening: its radius is 2.2
to 2.7 times that of a stationary rough sea in the first window and 1.4 to 2.0 times in the second. Rough to calm, P, the fixed-level interval and the
Gaussian interval stay at or above 0.90 (P at 0.90 to 0.91, the other two slightly above, at 0.90 to 0.96), and only the table of the calm sea
under-covers (0.61 to 0.72 at the shorter leads). A window of 300 steps instead of 1200 changed little, so the online adaptation of the level does the
work, not the window.

The pilot therefore changed the design in two ways. The primary study is at the forecast level and needs no landings, which makes it cheap (4 s per
flight). The landing-level part is kept small and descriptive.

## 3. Questions

- **Q6 (primary).** After a change of sea state, does the 90 % interval of P keep a coverage close to 0.90 over the heave rate, and is it closer to
  0.90 than the Gaussian interval (B2) and the fixed-level conformal interval (Pf)?
- **Q7 (secondary).** What does the interval cost in width and in recovery time, in the other direction of change, for a slow change, for a smaller
  step, and for the other channels (heave, roll, pitch)?
- **Q8 (descriptive, landings).** With the margin of Phase 4 unchanged, does a changing sea separate P from the constant limit C03?

A result in which P does not keep its coverage is a valid outcome and is reported as such.

## 4. Frozen baseline and new code

The frozen files of Phase 3 (`controller.py`, `tracker.py`, `uav.py`, `vessel.py`, `sea.py`, `paper_deck.py`, `metrics.py`), `calibration.py`,
`uncertainty_mpc.py` and `closed_loop.py` do not change. The hash of them is written into every result file. New code is limited to one module,
`landing/changing.py`, with the changing deck of section 5, its tests, and the scripts of section 10.

Replay check before any run: with the start of the change set beyond the end of the flight, the deck must equal the stationary deck of the same
seed exactly, and 6 stored landings of Phase 5 (arms P and C03, Hs 2.0 and 3.0) rerun with it must be identical to the stored ones.

## 5. The changing sea

Sea A is the stationary sea of the same seed, built as in the earlier phases. Sea B is an independent realisation (phase seed offset 700000, mean
direction drawn independently) with the same vessel and the same slow heading change. The wave-induced motion is cross-faded: position, roll and
pitch are `mean + a(t) * motion_A + b(t) * motion_B`, with `a = cos(pi s / 2)`, `b = sin(pi s / 2)` and `s` a smoothstep from 0 to 1 over the ramp
that starts at `t_c`. Because `a^2 + b^2 = 1`, the variance moves from that of A to that of B without a dip. Velocities and angular rates contain
the derivative of the weights, so they remain the time derivatives of positions and angles (tested against finite differences). Yaw is the same in
both seas. The pre-flight watch of the calibrator (122 s) is in sea A. A ramp of 10 s is a harsh change on purpose; real changes take minutes, and
the slow cells below use 60 s.

| Cell | Sea A to sea B | Ramp | Start |
|---|---|---|---|
| R10 | Hs 1.0 (5.0 s) to Hs 3.0 (8.7 s), calm to rough | 10 s | 15 s |
| F10 | Hs 3.0 to Hs 1.0, rough to calm | 10 s | 15 s |
| R60 | as R10 | 60 s | 15 s |
| F60 | as F10 | 60 s | 15 s |
| M10 | Hs 2.0 (7.0 s) to Hs 3.0, moderate step up | 10 s | 15 s |
| M10f | Hs 3.0 to Hs 2.0 | 10 s | 15 s |

## 6. Part A: forecast and interval, no landings

Catamaran, R-AR forecaster with the observation noise of the earlier phases, 300 s of flight at 10 Hz, horizon of 20 steps, target coverage 0.90.
Six methods, each run on the same flights:

| Method | Interval |
|---|---|
| P | adaptive conformal, window 1200 steps, level adapted with gamma 0.02 (the arm of Phases 3 to 5) |
| Pw | as P with a window of 300 steps |
| Pf | as P with a fixed level (gamma 0) |
| B2 | Gaussian, 1.645 times the running root mean square, window 1200 steps |
| B4old | constant table of sea A |
| B4new | constant table of sea B (uses knowledge that a real system does not have; a reference) |

The tables are the mean radius per lead and channel of P over flights of 300 s in the stationary seas Hs 1.0, 2.0 and 3.0, on tuning seeds 70000 to
70039. **Sample:** 200 flights per cell, seeds 20000 to 20199, the same seeds for all methods, so contrasts are paired. 6 cells, 6 methods, 7200
flights, run in four blocks of 50 seeds so that an interrupted run can resume. The analysis refuses to run until all blocks are present.

Each forecast is scored when it falls due, in the window that contains its target time. Windows: W0 = 0 to 15 s (before the change), W1 = 25 to 45 s,
W2 = 45 to 85 s, W3 = 185 to 300 s (late, stationary in sea B). Leads: 0.5, 1.0 and 2.0 s. The primary channel is the heave rate, the one the
margin uses. Heave, roll and pitch are reported as well. For each flight the coverage is the share of forecasts in the window whose error is within
the radius, and the radius is recorded.

## 7. Part A: statistics and decision

All contrasts are paired over flights, with a bootstrap 95 % interval of 10 000 resamples. Primary cell: R10, heave rate, windows W1 and W2, three
leads.

- **H1, the coverage holds.** The mean coverage of P lies from 0.85 to 0.95 at all three leads in both windows. Above 0.95 is reported as
  conservative; below 0.85 means the interval does not hold.
- **H2, better than the baselines.** For B2 and for Pf separately, the mean over flights of `|coverage - 0.90|` for P minus the same for the baseline
  has an interval wholly below -0.05 at all three leads in W1.

Reading for R10:

- **Adaptation protects the coverage:** H1 holds for P, and H2 holds against both B2 and Pf.
- **No advantage shown:** B2 or Pf also lies from 0.85 to 0.95 at all three leads in W1. P is then reported as no better.
- **The interval does not hold:** H1 fails for P. Its coverage, recovery time and width are reported, with no claim of adaptation.
- **Mixed:** anything else; the intervals are reported and no verdict is claimed.

Check in the other direction, cell F10: P lies from 0.85 to 0.95 at all leads in W1 and W2 (the interval does not fail after the sea calms).

Secondary outcomes, fixed now and reported whatever the primary reading is:

1. The same measures for all six cells and for Pw, in all channels.
2. Width: the mean radius in W1, W2 and W3 divided by the radius of the stationary sea B (the table B4new), per method.
3. Recovery time: the first time after the end of the ramp at which the coverage over a sliding 10 s window stays within 0.85 to 0.95 for 20 s.
4. Coverage of the late window W3 against 0.90, to confirm that the methods agree again in the stationary sea B.

**Sample size.** In the pilot the standard deviation of the coverage of one flight in W1 was 0.04 to 0.06 for P and 0.11 to 0.14 for B2 and Pf, so the
interval of a paired difference with 200 flights is about 0.03 wide in total, and the effect of 0.05 of H2 is tested with ample margin (the pilot
differences were above 0.2). The size is chosen for the secondary cells and channels.

## 8. Part B: landings, descriptive

Arms F0, B1, P and C03, defined exactly as in Phase 4, plant R5, catamaran, cells R10 and F10 (start 15 s). 300 landings per cell and arm, seeds
21000 to 21299, the same seeds for all arms: 8 combinations of cell and arm, 2400 landings. Reported: failure rate at the tight and the standard level (the levels of
Phase 2; seeds with an approach tumble are dropped from pairs, as before) with Clopper-Pearson intervals, the paired contrasts P minus C03, C03 minus
B1 and P minus B1 with paired bootstrap intervals, the share of seeds on which P and C03 differ in pass or fail, mean landing time, the start of the
margin and the share of margin steps at the floor, per lead.

**Prediction, written before the run:** the share at the floor is at least 0.9 from a lead of 0.5 s on, and P minus C03 lies within 3 points in
both cells. Three hundred landings cannot establish equivalence (the half width of the interval is about 3 points when the arms disagree on 8 % of
the seeds), so no equivalence is claimed whatever the result. If P minus C03 is 5 points or more with an interval that excludes zero, in either
direction, the explanation by saturation is not enough for a changing sea, and this is stated.

## 9. What the study cannot show

- The interval covers the forecast of the deck. It is not a bound on the touchdown error (the tracker and the wind add their own error, and so does
  the horizontal forecast).
- A change of sea state is one kind of change. The forecaster is R-AR only; a forecaster that adapts more slowly or more quickly would change the
  picture, and so would a real, nonstationary sea (this one is two stationary seas joined by a ramp).
- Part A shows what the interval does, not what a controller gains from it. With the margin of this study (0.3 to 0.5 m/s) the interval cannot move
  the limit, as the pilot and Phase 4 show. If Part A reads "adaptation protects the coverage", the next step is a form of margin with a range wide
  enough to use it, compared with constant limits at equal landing time. That is a separate study with its own protocol and tuning.
- The pilot used 60 flights and 24 landings per cell. Its figures are indications, and the study may differ from them.

## 10. Implementation

`landing/changing.py` (the deck), `tests/test_changing.py` (weights, power sum equal to one, velocities against finite differences, equality with the
stationary deck before the start, variance of each sea after the change), `experiments/e22_changing_coverage.py` (tables, then Part A in blocks),
`experiments/e23_report_changing_coverage.py` (analysis of Part A), `experiments/e24_changing_landing.py` and
`experiments/e25_report_changing_landing.py` (Part B). Results in `results/phase6/`. Each result file records the protocol hash, the code hash and
the seeds. The order of the runs is the tuning flights, Part A, then Part B; one heavy job runs at a time. Part A is expected to take about one hour
and Part B about the same, on the machine of the earlier phases.

## 11. Amendment log

2026-12-09. First version, after the pilot of section 2. No run of the study has been made.

2026-12-10, after the implementation of part A and before any run of the study. `landing/changing.py`, its tests (8 fast tests and the replay of six
stored Phase 5 landings, which is exact) and `e22_changing_coverage.py` were written; a scratch run on seeds 99000 and 70000 to 70001, outside the
study, checked the counts and the tables. Four points that section 7 left open are fixed here. (a) The readings are evaluated in this order:
"adaptation protects the coverage"; else "the interval does not hold" if H1 fails for P; else "no advantage shown" if B2 or Pf lies from 0.85 to
0.95 at all three leads in W1; else "mixed". (b) The recovery time is computed from the coverage pooled over the flights of a cell, per method and
lead, over sliding windows of 10 s with one-second steps; it is the first window end, not earlier than 10 s after the end of the ramp, such that
every window end up to 20 s later is within 0.85 to 0.95. It is censored if there is none before 300 s. Its 95 % interval is a bootstrap over flights
(1000 resamples). (c) The width in a window uses the radius that was issued for each forecast target in that window, and the reference radius is the
table of sea B at the same lead, which is the mean radius of P over the whole flight in the stationary sea. (d) The tables come from the tuning
flights as `mean(radius_mean)` of the calibrator summary. No rule, cell, method or sample size changed.

2026-12-10, part A run completed (7200 flights, four blocks, about 54 minutes on 22 workers; one tuning step of 120 flights before it). The analysis was run as written. The only change after seeing the output is in the code, not in a rule: the bootstrap interval of the recovery time uses percentiles without interpolation, so that a recovery that never happens stays infinite instead of giving NaN. Recovery times of 10 s are the earliest value the definition can give (the first window end is 10 s after the end of the ramp); in the 60 s cells this means that coverage was already inside 0.85 to 0.95 at that point, not that it recovered in 10 s.

2026-12-10, before the part B run. `e24_changing_landing.py` and `e25_report_changing_landing.py` were written after part A and checked: the arm cells equal the Phase 4 cells at Hs 3.0, and the landing record is that of `montecarlo.one`. The run follows section 8 as written (arms P, C03, B1, F0; cells R10 and F10; 300 landings per cell and arm on seeds 21000 to 21299, in three blocks of 100). The analysis reports, per cell and arm, the failure rates at both levels with Clopper-Pearson intervals, the tumbles, the mean landing time, the start of the margin and the share of margin steps at the floor at leads of 0.1, 0.5 and 1.0 s, and the paired contrasts P minus C03, C03 minus B1 and P minus B1 with bootstrap intervals.

2026-12-10, part B run completed (2400 landings, all landed, no tumbles). The analysis was run as written; the reading is "not as predicted": the floor share holds in both cells, and P minus C03 at the tight level is within 3 points in R10 but not in F10 (+3.7 points, interval +0.3 to +7.0, McNemar p 0.052). The difference is below the 5 points that would make the explanation by saturation insufficient. After seeing this, a block of diagnostics was added to `e25_report_changing_landing.py` (failing criterion per arm, paired touchdown metrics, the radius of P at the first leads during the margin). These were not planned and are reported as an explanation found after the run, not as a test.

2026-12-24, while writing the results into the report. Drawing the coverage over time showed that coverage falls during the change itself for every method, adaptive included, and the windows of section 6 all start after the ramp. A descriptive row was therefore added to the analysis: the coverage of the heave rate over the targets from the start to the end of the ramp. It is not a decision window and changes no rule. The figure of the report (coverage of the heave rate at a lead of 1 s over a sliding window of 10 s) is drawn from the same files.
