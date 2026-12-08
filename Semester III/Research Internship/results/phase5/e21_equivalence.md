# Phase 5: calibrated margin against a constant limit (2500 paired landings per cell)

Differences are failure rates at the tight level in points; negative means the first arm is better.

## Cells

| Cell | tight % | standard % | time s | position fail | normal speed fail |
|---|---|---|---|---|---|
| B1_Hs2.0 | 71.0 | 99.6 | 38.0 | 231 | 510 |
| P_Hs2.0 | 83.1 | 99.5 | 40.7 | 238 | 182 |
| C03_Hs2.0 | 84.0 | 99.5 | 41.1 | 261 | 137 |
| B1_Hs3.0 | 62.1 | 98.2 | 36.4 | 372 | 676 |
| P_Hs3.0 | 72.0 | 97.2 | 39.2 | 542 | 167 |
| C03_Hs3.0 | 72.3 | 97.1 | 39.4 | 556 | 147 |

## Primary: P minus C03, margin 3 points

| Sea | difference (95 % interval) | McNemar p | reading |
|---|---|---|---|
| Hs2.0 | +0.9 (-0.3 to +2.1) | 0.184 | equivalent |
| Hs3.0 | +0.3 (-1.0 to +1.6) | 0.717 | equivalent |

Overall: **equivalent: within 3 points in both seas**

## Secondary

Constant limit not inferior to the calibrated margin in both seas: **yes**

| Sea | P minus B1 | C03 minus B1 | share of the gain of P reproduced by C03 | time P / C03 | standard level, P minus C03 |
|---|---|---|---|---|---|
| Hs2.0 | -12.1 (-14.4 to -9.9) | -13.0 (-15.2 to -10.8) | 1.07 (0.97 to 1.19) | 0.992 | +0.0 (-0.2 to +0.2) |
| Hs3.0 | -9.9 (-12.4 to -7.4) | -10.2 (-12.7 to -7.7) | 1.03 (0.90 to 1.17) | 0.993 | -0.1 (-0.4 to +0.2) |

## Threshold sweep

| Hs | k | P minus C03 | P minus B1 | C03 minus B1 |
|---|---|---|---|---|
| 2.0 | 0.8 | +3.9 (+1.9 to +5.9) | -14.9 (-17.6 to -12.2) | -18.8 (-21.4 to -16.1) |
| 2.0 | 1 | +0.9 (-0.3 to +2.1) | -12.1 (-14.3 to -9.9) | -13.0 (-15.3 to -10.7) |
| 2.0 | 1.25 | -0.6 (-1.2 to +0.0) | -2.8 (-4.1 to -1.7) | -2.3 (-3.5 to -1.1) |
| 2.0 | 1.5 | -0.1 (-0.4 to +0.2) | +0.0 (-0.5 to +0.6) | +0.1 (-0.4 to +0.7) |
| 2.0 | 1.67 | +0.0 (-0.2 to +0.2) | +0.2 (-0.2 to +0.6) | +0.2 (-0.2 to +0.5) |
| 2.0 | 2 | +0.0 (+0.0 to +0.0) | -0.0 (-0.1 to +0.0) | -0.0 (-0.1 to +0.0) |
| 2.0 | 2.5 | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| 2.0 | 3 | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) | +0.0 (+0.0 to +0.0) |
| 3.0 | 0.8 | +2.5 (+0.9 to +4.2) | -14.7 (-17.3 to -12.0) | -17.2 (-19.8 to -14.5) |
| 3.0 | 1 | +0.3 (-1.0 to +1.6) | -9.9 (-12.3 to -7.4) | -10.2 (-12.6 to -7.6) |
| 3.0 | 1.25 | +0.0 (-0.8 to +0.8) | +0.2 (-1.3 to +1.8) | +0.2 (-1.4 to +1.9) |
| 3.0 | 1.5 | -0.4 (-0.9 to +0.2) | +2.2 (+1.2 to +3.1) | +2.5 (+1.5 to +3.5) |
| 3.0 | 1.67 | -0.1 (-0.4 to +0.2) | +1.2 (+0.5 to +2.0) | +1.4 (+0.6 to +2.1) |
| 3.0 | 2 | +0.2 (+0.0 to +0.3) | +0.6 (+0.2 to +1.0) | +0.4 (+0.1 to +0.8) |
| 3.0 | 2.5 | +0.0 (+0.0 to +0.0) | +0.0 (-0.2 to +0.2) | +0.0 (-0.2 to +0.2) |
| 3.0 | 3 | +0.0 (+0.0 to +0.0) | -0.0 (-0.1 to +0.0) | -0.0 (-0.1 to +0.0) |
