# Phase 1 report: an independent plant for the landing study

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Status: Phase 1 complete (experiments run 2026-12-05).

## 1. Aim

The research question (see `RESEARCH_PLAN.md`) is whether a calibrated estimate
of the uncertainty of the deck forecast, used inside the MPC landing controller
of Prochazka et al. (2024), improves landings on a moving vessel. Before the
forecast can be studied, the study needs a test bed that does not share its
assumptions with the controller. In the Semester II reproduction the plant was the
controller's own linear model and the deck motion was three Gerstner waves, so a
perfect landing record said little about a real vessel.

Phase 1 had four goals:

1. a sea and a vessel that are statistically correct and independent of the paper's waves;
2. a nonlinear vehicle (rotor lag, drag, gusts) with a separate tracking controller;
3. the paper's controller (called B0 below) reproduced on the linear plant, matching the earlier work;
4. a measurement of how B0 behaves as the plant becomes more realistic, with a perfect deck forecast.

Goal 4 sets the control case for Phase 2: whatever fails later has to be
attributed to the forecast and not to the test bed.

## 2. What was built

All code is in `landing/`, with tests in `tests/`.

| Part | File | Content |
|---|---|---|
| Sea | `sea.py` | JONSWAP spectrum normalised to the target Hs, directional spreading, 120 random-frequency Airy components |
| Vessel | `vessel.py` | catamaran and monohull presets, point-buoyancy hydrostatics, heave/roll/pitch response at the encounter frequency, deck position, attitude, velocity and rates |
| Paper deck | `paper_deck.py` | the three Gerstner waves of the paper, for the reproduction |
| UAV | `uav.py` | 12-state linear model, 17-state nonlinear model (quaternion, rotor lag, drag), Gauss-Markov wind |
| Tracker | `tracker.py` | position PID, attitude loop on SO(3), orthogonal mixer with yaw-first desaturation |
| Controller | `controller.py` | MPC with FAA weights, soft constraints, daqp, seven-mode state machine |
| Closed loop | `closed_loop.py`, `montecarlo.py` | one landing, and reproducible Monte Carlo cells with exact intervals |

The controller was written from the equations of the paper and the Semester II
MATLAB files. It was then compared with the Tech Project oracle.

## 3. Validation

### 3.1 Sea and vessel (`experiments/e01_sea_vessel.py`)

| Check | Target | Result |
|---|---|---|
| Hs from a 6 h record (Hs 2.0 m, 200 components) | 2.000 | 1.998 |
| Peak period from the averaged spectrum (Tp 7 s) | 7.0 | 6.98 |
| Mean wave height against the Rayleigh value | 1.218 m | 1.226 m (3832 waves) |
| Directional spread, `cos^(2s)` with s = 15, large-s limit 20.9 degrees | 20.9 | 20.7 |
| Mean direction (target 40 degrees) | 40.0 | 39.6 |

Vessel statistics (standard deviations over 8 runs of 15 min):

| Sea | Heave (m) | Roll cat. / mono. (deg) | Pitch (deg) | Vertical speed (m/s) |
|---|---|---|---|---|
| Hs 0.5, Tp 3.5 | 0.10 | 2.1 / 5.3 | 1.7 | 0.20 |
| Hs 1.0, Tp 5.0 | 0.23 | 2.6 / 6.2 | 2.2 | 0.34 |
| Hs 2.0, Tp 7.0 | 0.49 | 3.1 / 6.6 | 2.8 | 0.53 |
| Hs 3.0, Tp 8.7 | 0.74 | 3.2 / 6.6 | 3.0 | 0.66 |
| paper, 3 Gerstner waves | 0.38 | 1.3 | 3.7 | 0.48 |

The same checks were repeated for the 120-component sea that the ladder uses (3 seeds, 6 h each): Hs 2.000 to 2.001 m, mean wave
height 1.220 to 1.235 m against the Rayleigh value 1.211 to 1.223 m (about 1 % above), skewness within 0.01 of zero and kurtosis
2.94 to 2.98, so the surface is Gaussian as required. The frequency band 0.5 to 4.0 rad/s holds 96.8 % (Hs 0.5 m, Tp 3.5 s)
to 99.8 % (Hs 2 m, Tp 7 s) of the energy of the full spectrum; the realisation is normalised to the exact Hs inside the band.

The heave standard deviation is close to Hs/4, as for the surface elevation. The
paper's deck motion is comparable in size to the Hs 2 m and Hs 3 m seas (its
pitch of 3.7 degrees is slightly larger than any of the new seas). The monohull
rolls roughly twice as much as the catamaran. The hull parameters are assumed, not
measured on a particular ship, and the vessel model was not compared with measured ship motions. Its checks are physical:
the response tends to the wave elevation and slope at low frequency, the response variance equals the integral of the squared
response operator times the spectrum, and the velocities are the time derivatives of the positions (tests in `tests/test_vessel.py`).

### 3.2 UAV (`experiments/e02_uav.py`)

- With lag and drag off, the numerical Jacobian of the nonlinear model at hover
  equals the paper's `Ac` and `Bc`: largest difference 4.9e-6 (entries up to 9.8)
  and 1.7e-5 (entries up to 34). The nonlinear vehicle contains the paper's model exactly.
- Linearisation error after 1 s of random rotor commands:

| Peak tilt (deg) | Position error / distance flown |
|---|---|
| 7 | 3.7 % |
| 15 | 7.4 % |
| 37 | 18.5 % |
| 77 | 36 % |

  The paper's controller plans tilts up to 45 degrees in the approach, where its
  internal model is wrong by about a fifth of the distance covered.
- Tracker: 0.5 m step with 7.6 % overshoot (horizontal) and 8.7 % (vertical);
  hover in a 4.5 m/s mean wind with turbulence holds the position to 1.2 cm rms and
  3.1 degrees peak tilt.

### 3.3 Reproduction of B0

On the linear plant with the paper's Gerstner sea, trial 1, start (-42, -18, 2),
the new controller lands in 387 control steps with a horizontal error of 0.0607 m
and a vertical speed of -0.307 m/s relative to the deck. These are the numbers of
the Tech Project oracle and of the MATLAB reproduction. The saved oracle data
(33 sampled control steps) is matched to 5e-5 for the soft QP and 1e-9 for the
box form. All of this is checked in `tests/`.

## 4. The ladder experiment (`experiments/e03_ladder.py`)

### 4.1 Design

B0 with a perfect deck forecast is run on a sequence of plants, each adding one
effect to the previous one:

| Rung | Plant |
|---|---|
| R0 | linear plant, three Gerstner waves (the reproduction) |
| R1 | linear plant, JONSWAP sea, catamaran |
| R2 | nonlinear vehicle with the tracker, ideal rotors, no drag |
| R3 | R2 with rotor lag 0.05 s |
| R4 | R3 with drag |
| R5 | R4 with wind, mean 2 m/s and 0.8 m/s turbulence |
| R6 | R5 with measurement noise on the position (3 cm) and the attitude angles (0.25 degrees), white and independent at every step; velocities and rates are not noisy |
| H | R2 without the heading-frame transformation of the MPC problem |

Four sea states, Hs 0.5, 1.0, 2.0, 3.0 m (Tp 3.5, 5.0, 7.0, 8.7 s), 40 landings per
cell with seeds 1000 to 1039, identical across cells. The wave direction, start
position, phases and wind are random per seed. A landing counts as successful
under the "paper" criterion (error below 1 m and speed below 1.2 m/s) and under a
"strict" criterion chosen for this study (error below 0.5 m, normal speed below
0.8 m/s, horizontal speed below 1 m/s, tilt mismatch below 8 degrees). The run
took 59 minutes.

### 4.2 Result

Full table: `results/phase1/e03_table.md`. Figure: `figures/phase1_ladder.png`.

- R0 to R5, 21 cells: 40 of 40 landings in every cell under both criteria. The
  hardest sea (Hs 3.0 m) and the nonlinear vehicle with lag, drag and wind did not
  produce a failure.
- R6 (noise): 40, 39, 40, 39 of 40 for Hs 0.5, 1.0, 2.0, 3.0 m. Pooled, 158 of 160
  (95 % interval 95.6 to 99.9 %).
- H (no heading frame): 40, 40, 40, 39 of 40. Pooled 159 of 160 (96.6 to 100 %).
- Pooled over R2 to R5, 640 of 640 (lower 95 % limit 99.4 %).
- The strict criterion gave the same counts as the paper criterion in every cell. Its limits are far from the observed values
  (median normal speed 0.3 to 0.4 m/s against a limit of 0.8 m/s, median tilt mismatch below 2 degrees against 8 degrees), so in
  these data it does not separate landings that the paper criterion accepts. It needs a justification, or a tighter value, before
  it is used as a result.
- Touchdown quality: median horizontal error 0.04 to 0.07 m up to R5, and 0.16 to
  0.20 m in R6; median tilt mismatch below 0.5 degrees up to R5 and 1.6 to 1.9
  degrees in R6. Median vertical speed relative to the deck, 0.32 to 0.39 m/s
  in every rung.
- The three failures (seeds 1025, 1003 in R6, seed 1018 in H) are all tumbles during the
  approach, 5 to 8.5 s into the flight, with the vehicle more than 10 m from the
  deck, pitching 35 to 45 degrees just before the roll ran away. They are not
  landing failures.

### 4.3 Reading

1. B0 with a perfect forecast is robust. Rotor lag, drag and wind did not lower
   the success rate at this sample size. Because the interval for 40 of 40 is 91 to
   100 %, "no difference" means "no difference larger than about 9 points in
   a cell, or 0.6 points in the pooled 640 landings".
2. Measurement noise is the first effect that is visible. It does not change the
   success rate by a margin that 40 landings can resolve (2 of 160 crashes), but it
   raises the touchdown error by a factor of about 3 and the tilt mismatch by about 5. It also
   produced two of the three crashes.
3. The heading-frame transformation did not show a benefit in these scenarios.
   Its theoretical argument stands (the model has no yaw coupling), but why the
   loss does not appear was not examined. The transformation is kept in the code
   and is not claimed as a finding.
4. The remaining failures are in the approach and are tied to large planned tilt,
   not to the sea state: R6 failed at Hs 1.0 and Hs 3.0 but not at Hs 2.0.
   The cause is not established. A plausible one is that the MPC plans up to 45
   degrees in roll and pitch separately while the tracker limits the total tilt
   to 35 degrees, so plan and vehicle disagree under noisy attitude measurements.
   This was not tested, and it needs a dedicated look before Phase 2 uses the
   approach phase for any conclusion.

## 5. Go/no-go for Phase 2

Go. The test bed lands the paper's controller with a perfect forecast in about 99 % of
the landings (all nonlinear rungs pooled: 957 of 960, lower 95 % limit 99.1 %), so a lower success rate under a forecast with error can be
attributed to the forecast. The ceiling is also a warning: with a rate this
high, comparing controllers needs hundreds of landings per cell (the plan uses
500). Success rate alone will have little room to show improvement, so the
touchdown error, the normal speed and the tilt mismatch must be reported as well.

Decisions for Phase 2 that follow from this report:

- Use the strict criterion as well as the paper criterion, and always report the exact interval.
- Report the failures by flight phase (approach or landing), because the approach
  tumbles are not related to the forecast.
- Add the monohull and harder seas to the study, because the catamaran with Hs up
  to 3 m was not hard enough to produce a failure. The monohull rolls about 6.6 degrees rms.
- Treat the measurement noise level as a parameter of the study.

## 6. Limitations

- The forecast is perfect. This is a best case, and says nothing about forecasting.
- The vessel hulls, the rotor lag, the drag coefficients, the wind and the noise
  levels are assumptions for a vehicle of this class, not measurements.
- The vessel is not affected by the UAV, and there is no air wake over the deck,
  no ground effect and no deck landing gear contact model. A landing is declared
  when the vehicle reaches the deck with the stated speed.
- The tracker is designed for this study. A different tracker would change the
  results in R2 to R6. Its tuning (attitude bandwidth 16 rad/s for a rotor lag of
  0.05 s) was found by a small grid on three landings per setting.
- The measurement noise is white and acts on position and attitude only. Real position and attitude estimates are
  correlated in time and biased, and velocity estimates carry noise too, so R6 is optimistic.
- The tracker gains were set on landings with seeds 1 to 3 (tests use the same small seeds); the 1000 to 1039 landings of the
  ladder were not used for tuning, and the failures were not removed or replaced.
- 40 landings per cell: failures of order 1 % are not resolved in single cells.
- The MPC is solved on a 0.1 s grid with a model that is wrong in tilt (section 3.2),
  and the success criteria are measured at the end of the landing only.

## 7. Reproducing

Everything runs from the folder `Research Internship/` with the environment of
`requirements.txt`.

```powershell
python -m pytest
python experiments/e01_sea_vessel.py
python experiments/e02_uav.py
python experiments/e03_ladder.py 40 18
python experiments/e03_report.py
```

## 8. References

- Procházka, J. et al. (2024). Ocean Engineering 313, 119164. The reproduced paper (MPC with Forcing Attitude Alignment for
  landing on a moving vessel).
- Hasselmann, K. et al. (1973). Measurements of wind-wave growth and swell decay during the Joint North Sea Wave Project
  (JONSWAP). Deutsche Hydrographische Zeitschrift, Reihe A, 8(12). Spectrum shape.
- Mitsuyasu, H. et al. (1975). Observations of the directional spectrum of ocean waves using a cloverleaf buoy. Journal of
  Physical Oceanography 5(4), 750 to 760. The `cos^(2s)` directional spreading.
- Fossen, T. I. (2011). Handbook of Marine Craft Hydrodynamics and Motion Control. Wiley. Vessel motion in waves and response
  amplitude operators.
- Lee, T., Leok, M., McClamroch, N. H. (2010). Geometric tracking control of a quadrotor UAV on SE(3). 49th IEEE Conference
  on Decision and Control. Attitude error on SO(3).
- Arnström, D., Bemporad, A., Axehill, D. (2022). A dual active-set solver for embedded quadratic programming using recursive
  LDL^T updates. IEEE Transactions on Automatic Control 67(8). The solver (daqp).
- Clopper, C. J., Pearson, E. S. (1934). The use of confidence or fiducial limits illustrated in the case of the binomial.
  Biometrika 26(4), 404 to 413. The exact interval used for success rates.

Check the bibliographic details against the originals before any of this goes into a manuscript.
