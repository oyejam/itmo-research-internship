# Phase 3 results: confirm cells

Success rates exclude approach tumbles; intervals are exact (Clopper-Pearson) 95 %. Contrasts are failure-rate differences on the same seeds with approach tumbles dropped on both sides (positive = the cell is worse than its reference); intervals from 10 000 bootstrap resamples. B1 is R-AR without the relative constraint (Phase 2 cell), F0 the perfect forecast. Landing time is the mean over landings that landed.

## Outcomes, success and landing time

| cell | landed | tumble | crash | timeout | loose % | standard % | tight % (95 % CI) | mean landing time (s) |
|---|---|---|---|---|---|---|---|---|
| ref F0_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 100.0 | 99.2 (98.0 to 99.8) | 38.0 |
| ref F0_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 100.0 | 99.0 (97.7 to 99.7) | 36.4 |
| ref ar_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 99.6 | 70.4 (66.2 to 74.4) | 37.9 |
| ref ar_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 98.6 | 61.8 (57.4 to 66.1) | 36.3 |
| B2_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 99.2 | 85.6 (82.2 to 88.6) | 40.7 |
| B2_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 98.6 | 71.6 (67.4 to 75.5) | 39.2 |
| B4_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 99.4 | 87.8 (84.6 to 90.5) | 40.8 |
| B4_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 98.4 | 72.4 (68.3 to 76.3) | 39.2 |
| C0_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 99.8 | 75.6 (71.6 to 79.3) | 38.7 |
| C0_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 98.2 | 63.2 (58.8 to 67.4) | 37.1 |
| P_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 99.4 | 86.2 (82.9 to 89.1) | 40.6 |
| P_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 98.2 | 71.2 (67.0 to 75.1) | 39.1 |

## Paired contrast against B1 and F0 (points of failure; negative = better than the reference)

| cell | level | vs B1 | 95 % interval | McNemar p | vs F0 | 95 % interval | time vs B1 (s, 95 % interval) |
|---|---|---|---|---|---|---|---|
| B2_Hs2.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| B2_Hs2.0 | standard | 0.4 | -0.6 to 1.4 | 0.688 | 0.8 | 0.2 to 1.6 |  |
| B2_Hs2.0 | tight | -15.2 | -20.0 to -10.2 | 3.93e-09 | 13.6 | 10.4 to 16.8 | +2.8 (+2.7 to +2.8) |
| B2_Hs3.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| B2_Hs3.0 | standard | 0.0 | -1.2 to 1.2 | 1 | 1.4 | 0.4 to 2.6 |  |
| B2_Hs3.0 | tight | -9.8 | -15.2 to -4.4 | 0.000591 | 27.4 | 23.2 to 31.6 | +2.9 (+2.8 to +2.9) |
| B4_Hs2.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| B4_Hs2.0 | standard | 0.2 | -0.6 to 1.0 | 1 | 0.6 | 0.0 to 1.4 |  |
| B4_Hs2.0 | tight | -17.4 | -22.2 to -12.6 | 6.88e-12 | 11.4 | 8.6 to 14.4 | +2.9 (+2.8 to +2.9) |
| B4_Hs3.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| B4_Hs3.0 | standard | 0.2 | -1.0 to 1.4 | 1 | 1.6 | 0.6 to 2.8 |  |
| B4_Hs3.0 | tight | -10.6 | -16.2 to -5.2 | 0.000262 | 26.6 | 22.6 to 30.6 | +2.9 (+2.9 to +3.0) |
| C0_Hs2.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| C0_Hs2.0 | standard | -0.2 | -1.0 to 0.4 | 1 | 0.2 | 0.0 to 0.6 |  |
| C0_Hs2.0 | tight | -5.2 | -10.4 to 0.0 | 0.0592 | 23.6 | 19.8 to 27.4 | +0.8 (+0.8 to +0.8) |
| C0_Hs3.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| C0_Hs3.0 | standard | 0.4 | -1.0 to 1.8 | 0.774 | 1.8 | 0.8 to 3.0 |  |
| C0_Hs3.0 | tight | -1.4 | -7.0 to 4.0 | 0.671 | 35.8 | 31.4 to 40.2 | +0.8 (+0.8 to +0.9) |
| P_Hs2.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| P_Hs2.0 | standard | 0.2 | -0.6 to 1.0 | 1 | 0.6 | 0.0 to 1.4 |  |
| P_Hs2.0 | tight | -15.8 | -20.6 to -11.0 | 3.48e-10 | 13.0 | 10.0 to 16.2 | +2.7 (+2.7 to +2.7) |
| P_Hs3.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 0.0 | 0.0 to 0.0 |  |
| P_Hs3.0 | standard | 0.4 | -1.0 to 1.8 | 0.774 | 1.8 | 0.8 to 3.0 |  |
| P_Hs3.0 | tight | -9.4 | -14.8 to -3.8 | 0.00106 | 27.8 | 23.8 to 32.0 | +2.8 (+2.7 to +2.9) |

## P against the other arms (tight level; negative = P has fewer failures)

| sea | against | difference (points) | 95 % interval | McNemar p | P time / other time |
|---|---|---|---|---|---|
| P_Hs2.0 | C0 | -10.6 | -15.2 to -6.0 | 1.28e-05 | 1.05 |
| P_Hs2.0 | B2 | -0.6 | -2.8 to 1.6 | 0.72 | 1.00 |
| P_Hs2.0 | B4 | 1.6 | -0.4 to 3.6 | 0.185 | 1.00 |
| P_Hs3.0 | C0 | -8.0 | -13.6 to -2.4 | 0.00753 | 1.05 |
| P_Hs3.0 | B2 | 0.4 | -1.8 to 2.6 | 0.864 | 1.00 |
| P_Hs3.0 | B4 | 1.2 | -1.4 to 3.8 | 0.451 | 1.00 |

## Touchdown metrics of the landings that landed (median / 95th percentile / CVaR95)

| cell | position (m) | normal speed (m/s) | horizontal speed (m/s) | tilt (deg) |
|---|---|---|---|---|
| B2_Hs2.0 | 0.143 / 0.351 / 0.423 | 0.340 / 0.508 / 0.558 | 0.161 / 0.400 / 0.467 | 0.531 / 1.273 / 1.510 |
| B2_Hs3.0 | 0.191 / 0.435 / 0.490 | 0.327 / 0.524 / 0.576 | 0.165 / 0.398 / 0.482 | 0.568 / 1.389 / 1.808 |
| B4_Hs2.0 | 0.145 / 0.347 / 0.413 | 0.334 / 0.491 / 0.557 | 0.170 / 0.409 / 0.472 | 0.508 / 1.163 / 1.442 |
| B4_Hs3.0 | 0.195 / 0.428 / 0.493 | 0.326 / 0.518 / 0.578 | 0.168 / 0.399 / 0.478 | 0.579 / 1.370 / 1.755 |
| C0_Hs2.0 | 0.130 / 0.305 / 0.384 | 0.394 / 0.605 / 0.665 | 0.168 / 0.411 / 0.479 | 0.577 / 1.351 / 1.555 |
| C0_Hs3.0 | 0.166 / 0.401 / 0.480 | 0.406 / 0.620 / 0.681 | 0.149 / 0.392 / 0.461 | 0.593 / 1.557 / 1.950 |
| P_Hs2.0 | 0.139 / 0.347 / 0.413 | 0.347 / 0.493 / 0.559 | 0.169 / 0.414 / 0.481 | 0.532 / 1.209 / 1.435 |
| P_Hs3.0 | 0.192 / 0.442 / 0.497 | 0.329 / 0.517 / 0.569 | 0.160 / 0.401 / 0.482 | 0.584 / 1.413 / 1.888 |

## Coverage of the issued intervals (mean over landings; channels heave, heave rate, roll, pitch)

| cell | coverage during the flight | coverage at the last steps before touchdown |
|---|---|---|
| B2_Hs2.0 | 0.899, 0.898, 0.898, 0.901 | 0.909, 0.905, 0.898, 0.902 |
| B2_Hs3.0 | 0.898, 0.897, 0.897, 0.899 | 0.895, 0.896, 0.905, 0.893 |
| B4_Hs2.0 | 0.939, 0.948, 0.941, 0.983 | 0.912, 0.907, 0.929, 0.921 |
| B4_Hs3.0 | 0.928, 0.936, 0.916, 0.950 | 0.890, 0.900, 0.913, 0.914 |
| C0_Hs2.0 | 0.000, 0.000, 0.000, 0.000 | 0.000, 0.000, 0.000, 0.000 |
| C0_Hs3.0 | 0.000, 0.000, 0.000, 0.000 | 0.000, 0.000, 0.000, 0.000 |
| P_Hs2.0 | 0.900, 0.900, 0.900, 0.900 | 0.908, 0.908, 0.896, 0.899 |
| P_Hs3.0 | 0.900, 0.900, 0.899, 0.900 | 0.902, 0.898, 0.900, 0.893 |

## Decision (protocol section 9)

**Hs2.0.** G1: P against B1 gains 15.8 points (95 % interval 11.0 to 20.6): holds. P landing time 40.6 s, B1 37.9 s (ratio 1.07): G3 against B1 holds.
- against C0: difference -10.6 points (-15.2 to -6.0), P time / C0 time 1.05; P better: yes.
- against B2: difference -0.6 points (-2.8 to 1.6), P time / B2 time 1.00; P better: no.
- against B4: difference 1.6 points (-0.4 to 3.6), P time / B4 time 1.00; P better: no.
G2 does not hold, G3 holds.

**Hs3.0.** G1: P against B1 gains 9.4 points (95 % interval 3.8 to 14.8): holds. P landing time 39.1 s, B1 36.3 s (ratio 1.08): G3 against B1 holds.
- against C0: difference -8.0 points (-13.6 to -2.4), P time / C0 time 1.05; P better: yes.
- against B2: difference 0.4 points (-1.8 to 2.6), P time / B2 time 1.00; P better: no.
- against B4: difference 1.2 points (-1.4 to 3.8), P time / B4 time 1.00; P better: no.
G2 does not hold, G3 holds.

Provisional reading: **weak pass (or a strong pass that depends on the frontier for a time-confounded comparator)** (a time-confounded comparator is decided from the frontier, read from the screening figure).

## Threshold sweep (all four tight limits times k; success %, difference to B1 in points)

| sea | k | F0 | B1 | C0 | B2 | B4 | P | P minus B1 (95 % interval) |
|---|---|---|---|---|---|---|---|---|
| 2.0 | 0.80 | 84.8 | 36.6 | 41.2 | 56.6 | 59.6 | 55.2 | -18.6 (-24.8 to -12.0) |
| 2.0 | 1.00 | 99.2 | 70.4 | 75.6 | 85.6 | 87.8 | 86.2 | -15.8 (-20.4 to -11.0) |
| 2.0 | 1.25 | 100.0 | 91.6 | 93.2 | 95.8 | 95.8 | 96.0 | -4.4 (-7.2 to -1.4) |
| 2.0 | 1.50 | 100.0 | 99.0 | 99.2 | 99.0 | 99.4 | 99.2 | -0.2 (-1.4 to 1.0) |
| 2.0 | 1.67 | 100.0 | 99.4 | 100.0 | 99.2 | 99.4 | 99.4 | 0.0 (-1.0 to 1.0) |
| 2.0 | 2.00 | 100.0 | 100.0 | 100.0 | 99.8 | 99.8 | 99.8 | 0.2 (0.0 to 0.6) |
| 2.0 | 2.50 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 (0.0 to 0.0) |
| 2.0 | 3.00 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 (0.0 to 0.0) |
| 3.0 | 0.80 | 83.2 | 27.4 | 33.6 | 44.6 | 43.6 | 42.0 | -14.6 (-20.4 to -8.6) |
| 3.0 | 1.00 | 99.0 | 61.8 | 63.2 | 71.6 | 72.4 | 71.2 | -9.4 (-14.6 to -3.6) |
| 3.0 | 1.25 | 99.4 | 87.8 | 89.6 | 87.6 | 88.4 | 87.8 | 0.0 (-4.0 to 4.0) |
| 3.0 | 1.50 | 99.6 | 97.2 | 96.2 | 95.8 | 95.8 | 94.8 | 2.4 (0.4 to 4.6) |
| 3.0 | 1.67 | 100.0 | 98.8 | 98.6 | 98.6 | 98.6 | 98.2 | 0.6 (-0.6 to 2.0) |
| 3.0 | 2.00 | 100.0 | 99.6 | 99.4 | 99.8 | 99.8 | 99.8 | -0.2 (-0.8 to 0.4) |
| 3.0 | 2.50 | 100.0 | 99.8 | 100.0 | 100.0 | 100.0 | 100.0 | -0.2 (-0.6 to 0.0) |
| 3.0 | 3.00 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 100.0 | 0.0 (0.0 to 0.0) |
