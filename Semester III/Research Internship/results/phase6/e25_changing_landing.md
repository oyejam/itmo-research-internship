# Phase 6, part B: landings in a changing sea (descriptive)

300 landings per cell and arm, seeds 21000 to 21299, the same seeds for all arms. Hashes: protocol 52f2c97ef5a0, frozen code 7d2e78de8826. No equivalence is claimed.

## The prediction of the protocol

- Share of margin steps at the floor at least 0.9 from a lead of 0.5 s on: R10 yes, F10 yes.
- P minus C03 within 3 points at the tight level: R10 yes, F10 no.
- Reading: not as predicted (see the cells).
- Difference of 5 points or more with an interval that excludes zero, so that the explanation by saturation is not enough: no.

## Cell R10: Hs 1.0 to 3.0 m

| Arm | tight failure | standard failure | tumbles | mean landing time (s) | margin starts (s) | at the floor, leads 0.1 / 0.5 / 1.0 s |
|---|---|---|---|---|---|---|
| P | 0.267 (0.217 to 0.321) | 0.013 (0.004 to 0.034) | 0 | 39.6 | 33.6 | 0.77 / 0.99 / 1.00 |
| C03 | 0.273 (0.224 to 0.328) | 0.013 (0.004 to 0.034) | 0 | 39.6 | 33.6 | 1.00 / 1.00 / 1.00 |
| B1 | 0.433 (0.376 to 0.491) | 0.013 (0.004 to 0.034) | 0 | 36.7 | none | none |
| F0 | 0.007 (0.001 to 0.024) | 0.000 (0.000 to 0.012) | 0 | 36.6 | none | none |

Paired contrasts, failure rate of the second arm minus the first, in points, with the 95 % interval (positive: the second is worse); share of seeds on which the two differ in pass or fail.

| Contrast | tight | standard |
|---|---|---|
| P minus C03 | -0.7 (-2.7 to +1.0), differ 3 % | +0.0 (+0.0 to +0.0), differ 0 % |
| C03 minus B1 | -16.0 (-23.7 to -8.3), differ 48 % | +0.0 (-2.0 to +2.0), differ 3 % |
| P minus B1 | -16.7 (-24.3 to -9.0), differ 48 % | +0.0 (-2.0 to +2.0), differ 3 % |

What lies behind P minus C03: landings failing each tight criterion, P {'pos': 41, 'vn': 45, 'vh': 2, 'tilt': 0}, C03 {'pos': 41, 'vn': 45, 'vh': 2, 'tilt': 0}. Paired touchdown metrics, P minus C03 (absolute values): vn +0.0082 (+0.0035 to +0.0131); vh +0.0027 (-0.0004 to +0.0060); pos_dev -0.0025 (-0.0048 to -0.0004); tilt +0.0001 (-0.0002 to +0.0004). Mean radius of P on the heave rate during the margin at leads 0.1 / 0.5 / 1.0 s: 0.258 / 0.874 / 1.559; share of landings in which it is below 0.2 m/s at the first lead, so that the first step of P is on average looser than C03: 0.18.

## Cell F10: Hs 3.0 to 1.0 m

| Arm | tight failure | standard failure | tumbles | mean landing time (s) | margin starts (s) | at the floor, leads 0.1 / 0.5 / 1.0 s |
|---|---|---|---|---|---|---|
| P | 0.120 (0.085 to 0.162) | 0.003 (0.000 to 0.018) | 0 | 42.9 | 37.2 | 0.23 / 0.99 / 0.99 |
| C03 | 0.083 (0.055 to 0.121) | 0.007 (0.001 to 0.024) | 0 | 43.2 | 37.2 | 1.00 / 1.00 / 1.00 |
| B1 | 0.297 (0.246 to 0.352) | 0.000 (0.000 to 0.012) | 0 | 40.1 | none | none |
| F0 | 0.007 (0.001 to 0.024) | 0.000 (0.000 to 0.012) | 0 | 40.1 | none | none |

Paired contrasts, failure rate of the second arm minus the first, in points, with the 95 % interval (positive: the second is worse); share of seeds on which the two differ in pass or fail.

| Contrast | tight | standard |
|---|---|---|
| P minus C03 | +3.7 (+0.3 to +7.0), differ 9 % | -0.3 (-1.0 to +0.0), differ 0 % |
| C03 minus B1 | -21.3 (-27.0 to -15.3), differ 31 % | +0.7 (+0.0 to +1.7), differ 1 % |
| P minus B1 | -17.7 (-23.7 to -11.7), differ 32 % | +0.3 (+0.0 to +1.0), differ 0 % |

What lies behind P minus C03: landings failing each tight criterion, P {'pos': 7, 'vn': 30, 'vh': 3, 'tilt': 0}, C03 {'pos': 9, 'vn': 19, 'vh': 1, 'tilt': 0}. Paired touchdown metrics, P minus C03 (absolute values): vn +0.0223 (+0.0109 to +0.0341); vh -0.0010 (-0.0111 to +0.0092); pos_dev -0.0029 (-0.0091 to +0.0030); tilt +0.0004 (-0.0003 to +0.0011). Mean radius of P on the heave rate during the margin at leads 0.1 / 0.5 / 1.0 s: 0.184 / 0.331 / 0.427; share of landings in which it is below 0.2 m/s at the first lead, so that the first step of P is on average looser than C03: 0.77.

