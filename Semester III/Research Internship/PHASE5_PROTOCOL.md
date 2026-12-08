# Phase 5 protocol: is the calibrated margin equivalent to a constant speed limit?

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Written 2026-12-08, before any Phase 5 code or run.

This document fixes the question, the arms, the sample size and the decision rule before the data exist. After the first Phase 5 run it
may change only through the amendment log in section 9.

## 1. Why this test

Question Q1 of Phase 4 asked whether the calibrated margin of Phase 3 (P) does better than a constant limit of 0.3 m/s with no uncertainty
(C03). The reading was inconclusive: P minus C03 was +1.2 points (95 % interval -1.4 to +3.8) at Hs 2.0 and -2.0 points (-4.6 to +0.4) at
Hs 3.0, in failure rate at the tight level. The rule of Phase 4 asked for both intervals to lie within 3 points. With 500 landings per cell
that was very unlikely to happen even for two identical controllers: P and C03 disagree on pass or fail in 8 to 9 % of the seeds, so the
interval has a half width of about 2.5 points and the chance of passing in both seas was about 8 %. The weakness is in the design of
Phase 4, and it was found after its results were known. The present test is sized to answer the question.

This test is planned after seeing the Phase 4 data. For that reason it uses new seeds only, no earlier landing enters its decision, and the
margin and the type of interval are those of Phase 4, unchanged.

## 2. Arms and conditions

The three arms are exactly those of Phase 4: B1 (R-AR forecaster, no limit), P (calibrated margin, `max(0.3, 0.5 - r)` with the adaptive
conformal radius `r`) and C03 (constant half width of 0.3 m/s). Catamaran, rung R5, Hs 2.0 m (peak period 7.0 s) and Hs 3.0 m (8.7 s). No
parameter is tuned and no code of the simulator or the controller changes. Before the first landing the run script checks that every cell
definition is identical to the one stored in the Phase 4 result file of the same arm and sea.

## 3. Sample

2500 landings per cell, seeds 10000 to 12499, the same seeds for the three arms in a sea, so every contrast is paired. Six cells, 15 000
landings. Each cell is run in five blocks of 500 seeds so that an interrupted run can be resumed; the order is P and C03 (the arms of the
decision), then B1. There is no interim look: the analysis script refuses to run until all 30 blocks are present.

## 4. Equivalence margin

3 points of failure rate at the tight level, the margin of Phases 3 and 4. It is a judgement and not a physical requirement: it is about a
quarter of the 11 to 12 points that the lower limit itself gained over B1 in Phase 4, and an advantage smaller than this would be weak
grounds for carrying an online estimator in the controller.

## 5. Statistics and decision

The contrast is P minus C03 in the failure rate at the tight level, per sea, with the paired bootstrap 95 % interval (10 000 resamples) and
the exact McNemar test of Phases 2 to 4; seeds with an approach tumble in either arm are dropped from the pair, as before. Requiring the
95 % interval to lie within the margin is two one-sided tests at 2.5 % each, which is stricter than the usual 5 %.

Per sea:

- **Equivalent:** the interval lies within -3 to +3 points. If it also excludes zero, there is a difference smaller than the margin, and its
  direction is reported.
- **P better:** P fails at least 3 points less often than C03 and the interval excludes zero.
- **C03 better:** the same in the other direction.
- **Inconclusive:** anything else.

Overall:

- **Equivalent** only if both seas read equivalent. Then the study states that the calibrated margin and a constant limit of 0.3 m/s are
  equivalent within 3 points under these conditions.
- **The uncertainty has value** if P is better in at least one sea and C03 is better in neither. Then the reading of Phase 4 is revised.
- **A constant limit is better** if C03 is better in at least one sea and P in neither.
- **Inconclusive** otherwise. The intervals are reported and no equivalence is claimed. No further landings are added to reach a verdict.

Chance of the overall reading "equivalent", with the disagreement rates of Phase 4 (8.8 and 8.0 %):

| True difference, the same in both seas | 0 points | 1 point | 1.5 points | 2 points |
|---|---|---|---|---|
| Chance that both seas read equivalent | about 100 % | 87 % | 54 % | 17 % |

So the test can establish equivalence if the true difference is about 1 point or less. A true difference near 2 points would most likely
end as inconclusive.

## 6. Secondary outcomes (fixed now, reported whatever the primary reading is)

1. **Can the simpler controller replace the other?** C03 is not inferior to P if the interval of P minus C03 lies wholly above -3 points
   in both seas.
2. Gain of P and of C03 over B1, and the share of the gain of P that C03 reproduces, `(fail(B1) - fail(C03)) / (fail(B1) - fail(P))`,
   with a paired bootstrap interval.
3. Mean landing times. A difference of more than 10 % between P and C03 makes the contrast time-confounded, and this is then stated.
4. Failures by limit, success at the standard level, and the threshold sweep of Phase 2, all descriptive.

## 7. What the test cannot show

It answers for this form of margin (a half width between 0.3 and 0.5 m/s), this forecaster, one hull, one peak period per sea and a
stationary sea, at the tight success level. An adaptive interval is meant for conditions that change, and none do here. A reading of
equivalence is therefore not a statement that forecast uncertainty is useless in landing control.

## 8. Implementation

`experiments/e20_equivalence.py` (run) and `experiments/e21_report_equivalence.py` (analysis), reusing the cell definitions of
`e17_confirm4.py` and the statistics of `landing/stats.py`. Results in `results/phase5/`. Each result file records the protocol hash, the
code hash and the seeds.

## 9. Amendment log

2026-12-08, after implementation and before any landing of the study. The two scripts were tried on 6 landings per cell with seeds 90000
and up, outside the study, in a scratch folder; the decision rules were checked on made-up intervals and the analysis refused a missing
block. No rule, arm or parameter changed. The blocks of section 3 are taken in the order: block 0 of both seas for P and C03, then the
later blocks, then B1.

2026-12-08, run (`e20_equivalence.py`, 30 blocks, 15 000 landings) and analysis (`e21_report_equivalence.py`). The 30 result files record one
set of hashes, equal to that of this file before the present entry. One seed (11277, Hs 3.0) tumbled during the approach in all three arms,
before any limit acts, and is dropped from the pairs as section 5 says. The analysis script stopped on that record when counting the
failures by limit, which need a touchdown; it now counts them over the landings only. No rule, arm, parameter or result file changed.
Reading by section 5: **equivalent** in both seas (P minus C03 +0.9 points, -0.3 to +2.1, at Hs 2.0 and +0.3, -1.0 to +1.6, at Hs 3.0). The
constant limit is not inferior to the calibrated margin. A second count from the raw touchdown values gave the same figures. The results are
in `PHASE5_REPORT.md`.
