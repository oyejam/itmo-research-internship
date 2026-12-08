# Phase 4 report: what the margin of Phase 3 really did

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Status: Phase 4 complete (runs 2026-12-07). The protocol is `PHASE4_PROTOCOL.md`; its questions, arms, sample sizes and decision rules
were fixed before any Phase 4 landing was run. The question left open here (Q1) was settled afterwards by `PHASE5_REPORT.md`: equivalent.

## 1. Result in one paragraph

A constant limit of 0.3 m/s on the relative vertical speed, with no estimate of the forecast error at all, gives about the same landing
success as the calibrated margin of Phase 3. It gains 11.8 points of tight-level success over the controller without a limit at Hs 2.0 and
11.2 at Hs 3.0; the calibrated margin gains 10.6 and 13.2. No difference between the two was found. When the margin is scaled so that it
does not sit at its floor, it loses most of the gain, and the conformal, Gaussian and constant radii again give no measurable difference,
nor does an adaptive level against a fixed one. About 38 % of the loss caused by the realistic forecaster comes from the horizontal part of
the forecast at Hs 2.0 and 3.0. In the words of the study: the gain of Phase 3 is a gain from a lower speed limit, and no value of the
forecast uncertainty has been shown.

## 2. What was done

| Step | Script | Cells | Seeds | Result |
|---|---|---|---|---|
| Sea check at Hs 4.0 | `e19_sea_hs4.py` | no landings | | sea and deck motion as expected |
| Tuning of the scaling `lam` | `e16_tune4.py` | 30 landings per setting | 6300 to 6329 | `lam` = 0.2 (weakly determined) |
| Confirmation | `e17_confirm4.py` | 18 cells of 500, 9 of 200 | 4000 to 4499 | all 10 800 landings landed |
| Analysis | `e18_report4.py` | no landings | | `results/phase4/e18_confirm.md` |

Arms (R-AR forecaster unless stated, catamaran): F0 perfect forecast; B1 no limit; P the calibrated margin of Phase 3; C03 constant limit
of 0.3 m/s; B1xy as B1 with the exact future horizontal position and yaw of the deck; Ps, B2s, B4s the margin scaled by `lam` with the
conformal, Gaussian and constant radius; Pf as Ps with a fixed level.

## 3. Results

Success at the tight level (%). Hs 4.0 m is descriptive (200 landings per cell).

| Arm | Hs 2.0 | Hs 3.0 | Hs 4.0 |
|---|---|---|---|
| F0 | 98.8 | 99.2 | 100.0 |
| B1 | 71.4 | 62.4 | 59.0 |
| P | 82.0 | 75.6 | 66.0 |
| C03 | 83.2 | 73.6 | 66.0 |
| B1xy | 82.0 | 76.2 | 83.0 |
| Ps | 72.2 | 68.8 | 55.5 |
| B2s | 73.4 | 67.6 | 56.0 |
| B4s | 72.4 | 67.8 | 53.5 |
| Pf | 73.4 | 67.4 | 56.5 |

Contrasts are failure-rate differences in points with paired 95 % intervals; negative means the first arm is better.

### 3.1 Q1: calibrated margin against a constant limit

| Contrast | Hs 2.0 | Hs 3.0 |
|---|---|---|
| P against B1 | -10.6 (-15.6 to -5.6) | -13.2 (-18.6 to -7.8) |
| C03 against B1 | -11.8 (-16.6 to -6.8) | -11.2 (-16.4 to -5.8) |
| P against C03 | +1.2 (-1.4 to +3.8) | -2.0 (-4.6 to +0.4) |

Reading by the rule: **1d, inconclusive**. The intervals reach a little beyond the 3 points that "equivalent" requires, so equivalence is
not shown. Neither arm is better than the other. The data still allow an advantage of P of up to 4.6 points at Hs 3.0 and of C03 of up to
3.8 points at Hs 2.0. Landing times differ by about 1 %.

The rule was badly sized, which was found after the run: P and C03 disagree on pass or fail in 8 to 9 % of the seeds, so with 500
landings even two identical controllers had only about an 8 % chance of reading "equivalent" in both seas.

P is at the floor in 98 to 100 % of the margin steps from a lead of 0.5 s on, so over most of the horizon it applies the same bound as C03.

The gain of Phase 3 was found again on new seeds (15.8 and 9.4 points then, 10.6 and 13.2 now).

### 3.2 Q2: the horizontal share of the loss

| | Hs 2.0 | Hs 3.0 | Hs 4.0 |
|---|---|---|---|
| Share of the loss due to x, y and yaw | 0.39 (0.27 to 0.49) | 0.38 (0.29 to 0.46) | 0.59 (0.46 to 0.70) |
| Position failures, B1 to B1xy | 42 to 1 | 77 to 1 | 50 to 2 |

The rest of the loss, about 61 to 63 % at Hs 2.0 and 3.0, remains with the forecast of heave, roll and pitch. The statement of Phase 3 that
the loss comes mainly from the heave error therefore holds in the two seas of the decisions only as "the larger part", and in the descriptive
sea the horizontal part is the larger one.

B1xy has no limit at all and reaches about the success of P (82.0 against 82.0, 76.2 against 75.6). It uses the true future of the deck, so
it shows what a perfect horizontal forecast would give, not what a better forecaster would give.

The lower speed limit costs position accuracy: position failures rise from 42 (B1) to 55 (P) and 54 (C03) at Hs 2.0, and from 77 to 96 and
113 at Hs 3.0. The rise seen in Phase 3 comes with the tighter limit itself, since C03 has no uncertainty estimate and shows it too.

### 3.3 Q3: the scaled margin

The condition for the question holds: Ps is at the floor in 1 % (Hs 2.0) and 6 % (Hs 3.0) of the margin steps at a lead of 1 s.

| Contrast | Hs 2.0 | Hs 3.0 |
|---|---|---|
| Ps against B2s | +1.2 (-0.8 to +3.2) | -1.2 (-3.8 to +1.4) |
| Ps against B4s | +0.2 (-2.2 to +2.6) | -1.0 (-3.4 to +1.4) |
| Ps against B1 | -0.8 (-6.4 to +4.8) | -6.4 (-12.2 to -0.4) |
| Ps against C03 | +11.0 (+6.0 to +16.0) | +4.8 (-0.6 to +10.4) |

Reading by the rule: **other**. No arm is better than another, but some intervals reach beyond 3 points, so equivalence is not shown.

The scaled margin is not useful: it is worse than the constant limit by 11 points at Hs 2.0 and no better at Hs 3.0.

This test of the calibration is weak. With `lam` = 0.2 the bounds of Ps, B2s, B4s and Pf differ from one another by only about 0.03 m/s
at most, which is probably too little to change many landings.

### 3.4 Q5: adaptive against fixed level

| Contrast | Hs 2.0 | Hs 3.0 |
|---|---|---|
| Ps against Pf | +1.2 (-1.0 to +3.4) | -1.4 (-3.8 to +1.0) |

Reading by the rule: **other** (no difference found, intervals slightly beyond 3 points). The fixed level already holds the coverage
(0.898 to 0.902 for the heave rate in these two seas), as is expected in a stationary sea.

### 3.5 Q4: Hs 4.0 m (descriptive)

The tight level is still attainable (F0 100 %). B1 falls to 59 %. P and C03 both reach 66 %; the 7 points over B1 are not separated from
zero (interval -2 to +16). The scaled arms are no better than B1. No decision rests on this sea.

### 3.6 Threshold sweep

As in Phase 3, the gain exists only near the tight limits. Against B1, P gains 19.6, 10.6 and 2.4 points at 0.8, 1.0 and 1.25 times the
limits at Hs 2.0 and 13.0, 13.2 and 0.2 at Hs 3.0; at 1.5 times the limits it gains nothing, and at Hs 3.0 it is 3.0 points worse. C03
behaves in the same way.

## 4. Overall reading

The protocol closes the margin direction as a negative finding if Q1 reads 1a and Q3 reads equivalent, and continues it with a changing
sea if Q1 reads 1b or Q3 reads strong. Neither happened. Formally the study is inconclusive on both points, by margins of less than 2
points at the ends of the intervals.

What can be said is narrower than the Phase 3 conclusion and firm enough to act on:

1. A lower limit on the relative vertical speed helps near the tight limits, and it needs no uncertainty estimate.
2. No form of the margin tried so far shows a benefit of the calibrated radius over a constant or a Gaussian one.
3. The horizontal forecast is a large part of the loss and no method of this study acts on it.

## 5. Corrections to earlier statements (made in the report)

- "The value of the forecast uncertainty is shown" is not supported and was withdrawn.
- The remaining position failures were attributed to the tracker and the wind; they come mainly from the horizontal forecast (section 3.2).
- "The loss comes mainly from the heave error" holds at Hs 2.0 and 3.0 as the larger part; the shares of section 3.2 were added.
- The conclusion of Phase 3, that the gain comes from using a margin and not from the calibration, stands and can be made more exact:
  the margin acted as a lower speed limit.

## 6. Limitations

Those of `PHASE4_PROTOCOL.md`, section 10. In particular: a stationary Gaussian sea, where an adaptive method has little to adapt to;
`lam` chosen on 30 landings per value, with no clear best value, and no value between 0.3 and 1 tried; one forecaster, tracker, hull and
peak period per sea; success limits that are not taken from a real landing gear; B1xy uses information that no real system has.

## 7. Candidate next steps (not run)

A better forecast of the horizontal deck motion, or an interval on it used by the alignment logic; a changing sea, where adaptation could
matter; a justification of the success limits. Each needs its own protocol.

## 8. Reproducing

From this folder: `python experiments/e19_sea_hs4.py`, `e16_tune4.py 18`, `e17_confirm4.py 18 500 200`, `e18_report4.py`. The
confirmation takes about 5 hours with 18 worker processes. Each result file records the hashes of the protocol and the code.
