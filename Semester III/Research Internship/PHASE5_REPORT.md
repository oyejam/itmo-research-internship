# Phase 5 report: the calibrated margin against a constant speed limit

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Status: Phase 5 complete (run 2026-12-08). The protocol is `PHASE5_PROTOCOL.md`, fixed before any Phase 5 landing was run.

## 1. Result

The calibrated margin of Phase 3 (P) and a constant limit of 0.3 m/s on the relative vertical speed with no uncertainty estimate (C03) are
**equivalent within 3 points** of tight-level failure rate, in both seas, in 2500 paired landings per cell on new seeds.

| Sea | P minus C03 (95 % interval) | McNemar p | Reading |
|---|---|---|---|
| Hs 2.0 m | +0.9 (-0.3 to +2.1) | 0.18 | equivalent |
| Hs 3.0 m | +0.3 (-1.0 to +1.6) | 0.72 | equivalent |

A positive value means that P fails more often. The intervals exclude an advantage of P of more than 0.3 and 1.0 points.

## 2. Secondary outcomes

| | Hs 2.0 | Hs 3.0 |
|---|---|---|
| Tight success: B1 / P / C03 (%) | 71.0 / 83.1 / 84.0 | 62.1 / 72.0 / 72.3 |
| P against B1 | -12.1 (-14.4 to -9.9) | -9.9 (-12.4 to -7.4) |
| C03 against B1 | -13.0 (-15.2 to -10.8) | -10.2 (-12.7 to -7.7) |
| Share of the gain of P that C03 reproduces | 1.07 (0.97 to 1.19) | 1.03 (0.90 to 1.17) |
| Landing time, P over C03 | 0.992 | 0.993 |
| Normal speed failures: B1 / P / C03 | 510 / 182 / 137 | 676 / 167 / 147 |
| Position failures: B1 / P / C03 | 231 / 238 / 261 | 372 / 542 / 556 |

- The constant limit is not inferior to the calibrated margin. It reproduces all of the gain.
- Both lower limits trade normal speed failures for position failures at Hs 3.0.
- At the standard level the two do not differ (0.0 and -0.1 points).

## 3. Where equivalence does not extend (threshold sweep, descriptive)

With limits 0.8 times as large as the tight ones, the **constant limit is better**: P fails 3.9 points more often at Hs 2.0 (1.9 to 5.9) and
2.5 points more often at Hs 3.0 (0.9 to 4.2). From 1.0 times the tight limits upwards the two stay within 1 point of each other. At 1.5 times
the limits and Hs 3.0, both are slightly worse than no limit at all (2.2 and 2.5 points). These contrasts are not corrected for multiplicity.

## 4. What follows

1. The gain reported in Phase 3 is the gain of a lower speed limit near touchdown. The forecast uncertainty added nothing that could be
   measured in this form of margin, and the controller does not need the online estimator to obtain it.
2. The inconclusive reading of Phase 4 on this question was a matter of sample size.

## 5. Limits of the statement

It holds for a margin with a half width between 0.3 and 0.5 m/s, the R-AR forecaster, the catamaran, one peak period per sea, the tight
success level and a stationary Gaussian sea in simulation. Adaptive intervals are meant for conditions that change, and none do here, so
the result does not say that forecast uncertainty is useless in landing control. The test was planned after the Phase 4 results were known;
it used new seeds and the margin fixed before.

## 6. Reproducing

From this folder: `python experiments/e20_equivalence.py 18` (about 7 hours with 18 worker processes, resumable in blocks), then
`python experiments/e21_report_equivalence.py`. Results are in `results/phase5/`.
