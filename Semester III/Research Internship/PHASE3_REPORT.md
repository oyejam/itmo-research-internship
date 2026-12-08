# Phase 3 report: calibrated forecast uncertainty inside the landing controller

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Status: Phase 3 complete (runs 2026-12-06). The protocol is `PHASE3_PROTOCOL.md`; it was fixed before any Phase 3 landing was run and
changed afterwards only through its amendment log (section 13 of the protocol). The full account is Chapters 3 to 6 of
`report/report.pdf` (and the Word file next to it); this file is the short version. Two later studies (`PHASE4_REPORT.md`, `PHASE5_REPORT.md`)
qualify the reading of this result: a constant lower speed limit with no uncertainty estimate is equivalent to this margin.

## 1. Aim and result in one paragraph

Phase 2 showed that a forecaster that sees only noisy observations of the deck costs the controller 29 to 37 points of tight-level success.
Phase 3 asked whether an online-calibrated estimate of the forecast error (adaptive conformal prediction intervals) can be used by the
controller to recover part of that loss, and whether the calibration adds anything over a Gaussian or a constant margin. The answer is
**weak pass** by the rule fixed beforehand. Used as a margin on the relative vertical speed in the last metres of the descent, the calibrated
radius raises the tight success by 15.8 points at Hs 2.0 (interval 11.0 to 20.6) and 9.4 points at Hs 3.0 (3.8 to 14.8), in 500 paired
landings, at a cost of about 2.8 s of landing time. It is not better than a Gaussian margin or a constant margin made from its own
output (differences within about 3 points, intervals contain zero). The gain comes from using a margin, not from the calibration. The
test has a limit: the margin saturates at its floor, so this form of margin cannot separate the methods well.

## 2. What was done

| Step | Script | Cells | Seeds | Result |
|---|---|---|---|---|
| 3a calibration study | `e09_calibration.py` | 480 runs of 900 s | 6100 to 6119 | all estimators calibrated (largest deviation 0.004) |
| Step 0, attribution | `e10_attribution.py` | 4 of 100 landings | 2000 to 2099 | heave error alone reproduces the loss |
| Tuning | `e11_tune.py` | 14 settings of 30 landings | 6000 to 6029 | `v_floor` 0.3 m/s, `H_on` 2 m, `gamma` 0.02 |
| Screening | `e12_screen3.py` | 27 cells of 100 | 2000 to 2099 | arms better than B1 at Hs 2.0; margin saturates |
| Confirmation | `e13_confirm3.py` | 8 cells of 500 | 3000 to 3499 | G1 and G3 hold, G2 does not: weak pass |
| Analysis | `e14_report3.py`, `e15_failure_causes.py` | no landings | | contrasts, decision, causes of failure |

Arms (all with the R-AR forecaster, catamaran): B1 no use of the uncertainty; C0 relative speed limit with zero margin; B2 Gaussian radius;
B4 constant table (the landing-phase mean radii of P on the tuning seeds); P the adaptive conformal radius with delayed feedback; P-M and P-vt
are ablations (Mondrian regimes; tilt limit). The margin is `v_k = max(v_floor, v_lim - r(k))` on the vertical speed relative to the deck, active in
DESCENT and FLARE below `H_on`.

## 3. Results

### 3.1 Calibration (3a)
Every estimator holds the 0.90 target in this stationary sea (largest deviation 0.004 for the Gaussian, 0.001 for the adaptive ones). The
conformal radius is about 8 % wider than the Gaussian one, the errors are close to Gaussian, and the worst deviation in a regime tercile is
0.029 (below the 0.05 of the rule), so the Mondrian version is only an ablation.

### 3.2 Step 0
A synthetic error on the heave alone gives 56 % tight success at Hs 3.0, the same as heave, roll and pitch together (57 %); roll and pitch errors
cost nothing (99 % and 100 %). R-AR has 26 normal speed failures and also 20 position failures from the constant-velocity extrapolation of the
deck position (0.41 and 0.57 m RMS in x and y at 2 s). A margin on the vertical speed can act on the heave share only; the best case is about 80 %.

### 3.3 Confirmation (500 paired landings, seeds 3000 to 3499)

| Arm | Hs 2.0 tight (%) | time (s) | Hs 3.0 tight (%) | time (s) |
|---|---|---|---|---|
| F0 | 99.2 | 38.0 | 99.0 | 36.4 |
| B1 | 70.4 | 37.9 | 61.8 | 36.3 |
| C0 | 75.6 | 38.7 | 63.2 | 37.1 |
| B2 | 85.6 | 40.7 | 71.6 | 39.2 |
| B4 | 87.8 | 40.8 | 72.4 | 39.2 |
| P | 86.2 | 40.6 | 71.2 | 39.1 |

Contrasts at the tight level (failure-rate difference, negative is better; paired bootstrap interval; exact McNemar p):

| Contrast | Hs 2.0 | Hs 3.0 |
|---|---|---|
| P against B1 (G1) | -15.8 (-20.6 to -11.0), p 3.5e-10 | -9.4 (-14.8 to -3.8), p 1.1e-3 |
| P against C0 | -10.6 (-15.2 to -6.0) | -8.0 (-13.6 to -2.4) |
| P against B2 | -0.6 (-2.8 to 1.6) | +0.4 (-1.8 to 2.6) |
| P against B4 | +1.6 (-0.4 to 3.6) | +1.2 (-1.4 to 3.8) |
| C0 against B1 | -5.2 (-10.4 to 0.0), p 0.059 | -1.4 (-7.0 to 4.0) |

All 4000 landings of the eight cells landed. The standard and loose levels do not change (98 to 100 % for every arm).

### 3.4 Where the gain comes from (`e15_failure_causes.py`)
Landings above the normal speed limit: 101 to 24 (Hs 2.0) and 136 to 35 (Hs 3.0), B1 to P. What is left is mainly position error: P has 44 and
118 of 500 above the position limit, F0 has 0 and 4. At Hs 3.0 the position failures rise from 79 (B1) to 118 (P); the cost is 2.7 to 2.9 s of
landing time and a possible longer exposure (not tested).

### 3.5 Coverage of the intervals used
P: 0.899 to 0.900 in flight, 0.893 to 0.908 near touchdown. B2: 0.897 to 0.901 and 0.893 to 0.909. B4: 0.916 to 0.983 and 0.890 to 0.929.

### 3.6 Threshold sweep
Gain of P over B1 at Hs 2.0: -18.6, -15.8, -4.4 points at k 0.8, 1.0, 1.25 and within 0.2 of zero from 1.5. At Hs 3.0: -14.6, -9.4, 0.0, and +2.4
(0.4 to 4.6) at k 1.5. The effect lives near the tight limits.

## 4. Decision

| Rule | Hs 2.0 | Hs 3.0 |
|---|---|---|
| G1 P beats B1 by 5 points or more, interval excludes zero | holds | holds |
| G2 P beats C0, B2 and B4 | no (beats C0 only) | no (beats C0 only) |
| G3 time within 115 % of B1 and 110 % of the comparator | holds (1.07; 1.00 to 1.05) | holds (1.08; 1.00 to 1.05) |
| 3a calibrated | holds | holds |

Outcome: **weak pass**. The conformal direction is not justified by this use alone.

## 5. Why the three margins perform alike
1. The margin saturates: the bound moves only between 0.5 and 0.3 m/s, while the radius exceeds 0.2 m/s from the second lead on.
2. The sea is stationary and the errors are near Gaussian, so there is little for an adaptive method to adapt to.
3. B4 is a strong baseline: its table comes from the output of P.

## 6. Limitations
Simulation only; stationary Gaussian sea; linear vessel model; no contact model; one forecaster and one tracker; the intervals cover the deck
forecast and not the tracker or the wind; the delayed adaptive update has empirical coverage only; tuning on 30 landings per setting; the monohull
showed no effect; the success limits are those of Phase 2.

## 7. Candidate next steps (not run)
A margin that is not capped by a floor; a changing sea; a treatment of the horizontal position error; the alignment schedule and wave-off uses of
the intervals; coverage theory for the delayed update; data from a real vessel. Each needs its own protocol.

## 8. Reproducing
Run the scripts of section 2 in the order of the table (`python experiments/<script>.py`, from this folder). The result files are in `results/phase3/`; each records the hashes of the protocol, the Phase 3 code
and the frozen code.
