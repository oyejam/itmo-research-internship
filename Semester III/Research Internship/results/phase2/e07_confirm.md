# Phase 2 results: confirm cells

Success rates exclude approach tumbles; intervals are exact (Clopper-Pearson) 95 %. Contrast = failure rate of the cell minus that of its F0 reference, same seeds, tumbles dropped in both; interval from 10 000 bootstrap resamples. Gate level: tight.

## Outcomes and success

| cell | landed | tumble | crash | timeout | loose % | standard % | tight % (95 % CI) |
|---|---|---|---|---|---|---|---|
| F0_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 100.0 | 99.2 (98.0 to 99.8) |
| F0_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 100.0 | 99.0 (97.7 to 99.7) |
| S_rho0.2_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 100.0 | 92.0 (89.3 to 94.2) |
| ar_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 99.6 | 70.4 (66.2 to 74.4) |
| ar_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 98.6 | 61.8 (57.4 to 66.1) |
| hold_Hs2.0 | 500 | 0 | 0 | 0 | 100.0 | 96.0 | 52.4 (47.9 to 56.9) |
| hold_Hs3.0 | 500 | 0 | 0 | 0 | 100.0 | 93.6 | 44.2 (39.8 to 48.7) |

## Paired contrast against F0 (percentage points of failure, positive = worse than F0)

| cell | level | difference | 95 % interval | McNemar p | pairs |
|---|---|---|---|---|---|
| S_rho0.2_Hs3.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 500 |
| S_rho0.2_Hs3.0 | standard | 0.0 | 0.0 to 0.0 | 1 | 500 |
| S_rho0.2_Hs3.0 | tight | 7.0 | 4.6 to 9.6 | 3.11e-08 | 500 |
| ar_Hs2.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 500 |
| ar_Hs2.0 | standard | 0.4 | 0.0 to 1.0 | 0.5 | 500 |
| ar_Hs2.0 | tight | 28.8 | 24.8 to 32.8 | 6.18e-41 | 500 |
| ar_Hs3.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 500 |
| ar_Hs3.0 | standard | 1.4 | 0.4 to 2.6 | 0.0156 | 500 |
| ar_Hs3.0 | tight | 37.2 | 32.8 to 41.6 | 4.68e-50 | 500 |
| hold_Hs2.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 500 |
| hold_Hs2.0 | standard | 4.0 | 2.4 to 5.8 | 1.91e-06 | 500 |
| hold_Hs2.0 | tight | 46.8 | 42.2 to 51.2 | 1.29e-67 | 500 |
| hold_Hs3.0 | loose | 0.0 | 0.0 to 0.0 | 1 | 500 |
| hold_Hs3.0 | standard | 6.4 | 4.4 to 8.6 | 4.66e-10 | 500 |
| hold_Hs3.0 | tight | 54.8 | 50.4 to 59.2 | 6.59e-83 | 500 |

## Touchdown metrics of the landings that landed (median, 95th percentile, CVaR95)

| cell | position (m) | normal speed (m/s) | horizontal speed (m/s) | tilt (deg) |
|---|---|---|---|---|
| F0_Hs2.0 | 0.063 / 0.155 / 0.199 | 0.366 / 0.409 / 0.416 | 0.142 / 0.360 / 0.437 | 0.450 / 1.060 / 1.230 |
| F0_Hs3.0 | 0.053 / 0.126 / 0.201 | 0.368 / 0.413 / 0.417 | 0.115 / 0.340 / 0.389 | 0.442 / 1.016 / 1.177 |
| S_rho0.2_Hs3.0 | 0.056 / 0.143 / 0.215 | 0.353 / 0.510 / 0.557 | 0.124 / 0.317 / 0.398 | 0.455 / 1.052 / 1.306 |
| ar_Hs2.0 | 0.140 / 0.355 / 0.410 | 0.404 / 0.612 / 0.667 | 0.153 / 0.391 / 0.487 | 0.602 / 1.413 / 1.776 |
| ar_Hs3.0 | 0.162 / 0.410 / 0.483 | 0.418 / 0.624 / 0.669 | 0.143 / 0.380 / 0.452 | 0.639 / 1.567 / 1.949 |
| hold_Hs2.0 | 0.182 / 0.428 / 0.525 | 0.417 / 0.722 / 0.783 | 0.222 / 0.688 / 0.805 | 1.237 / 3.768 / 4.750 |
| hold_Hs3.0 | 0.221 / 0.500 / 0.590 | 0.389 / 0.680 / 0.783 | 0.208 / 0.564 / 0.735 | 1.029 / 3.164 / 4.206 |

## Gate contrast (level tight, margin 5 points, realistic forecasters, Hs 2.0 and 3.0)

| cell | difference | 95 % interval | holds |
|---|---|---|---|
| ar_Hs2.0 | 28.8 | 24.8 to 32.8 | yes |
| ar_Hs3.0 | 37.2 | 32.8 to 41.6 | yes |
| hold_Hs2.0 | 46.8 | 42.2 to 51.2 | yes |
| hold_Hs3.0 | 54.8 | 50.4 to 59.2 | yes |

Gate holds in at least one cell: yes.
