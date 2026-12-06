# Phase 3 protocol: calibrated forecast uncertainty inside the landing controller

Research Internship, Semester III. Author: Jamiu Olaide Oyetunde.
Written 2026-12-06, before any Phase 3 code or run. Status: implemented; all runs done, outcome weak pass (see the amendment log, section 13).

This document fixes the questions, the method, the baselines, the sample sizes and the decision rules before the data exist.
After the first Phase 3 run it may change only through the amendment log in section 13.

## 1. Purpose and decision

Phase 2 (`PHASE2_REPORT.md`) found that a forecaster that sees only noisy observations of the deck (R-AR) loses 29 to 37
percentage points of tight-level landing success against the perfect forecast F0 on the catamaran (confirmation, 500 paired
landings), mostly through a faster touchdown (normal speed failures) and a larger position error. Phase 3 asks:

> Can the controller use an estimate of how wrong its forecast is, calibrated online by adaptive conformal prediction, to recover
> part of that loss, and does the calibration itself add anything over simpler ways of being cautious?

Two parts, in this order. **3a** studies the calibration alone, with no landings: does the interval cover as intended. **3b** puts
the intervals into the controller as a margin on the touchdown limits and runs landings against the baselines of section 6.

The decision rule is in section 9. A result in which a simple constant margin does as well as the calibrated one is a valid
outcome and is reported as such.

## 2. Frozen baseline

- B1 is the Phase 2 pair of the paper's controller and the autoregressive forecaster R-AR, with the settings of Phase 2
  (order 30, window 120 s, refit every 1 s, observation noise 2 cm in heave and 0.1 degrees in roll and pitch). The files
  `controller.py`, `tracker.py`, `uav.py`, `vessel.py`, `sea.py`, `paper_deck.py` and `metrics.py` are frozen, as in Phase 2, and the
  hash of them is written into every results file. `forecast.py` is not changed except for the optional coordinate mask of step 0
  (section 4), which must leave every existing forecaster identical (test).
- New code goes in new files: `landing/calibration.py` (the interval estimators) and `landing/uncertainty_mpc.py` (a subclass of
  `Mpc` that takes deck-relative bounds). `closed_loop.py` and `montecarlo.py` are extended to select them.
- Replay check before any Phase 3 run: 12 stored Phase 2 landings (R-AR and F0, Hs 2.0 and 3.0, seeds 3000 and 3001 and 3002) rerun
  with the extended code must be identical to the stored ones. This proves B1 did not change.
- Plant: rung R5 as in Phase 2 (nonlinear vehicle with tracker, rotor lag, drag, wind mean 2 m/s and turbulence 0.8 m/s).
  Main plant catamaran. The monohull is a secondary plant (section 7).
- The state machine and the height above the deck use the true deck, as in Phase 2.

## 3. The calibration (3a)

### 3.1 What is calibrated

The forecast of the deck is the R-AR forecast made at time `t` for the lead steps `h = 1, ..., 20` (0.1 s each). Four channels are
calibrated: heave `z`, heave rate `vz`, roll and pitch. The margin of section 5 uses `vz` (and roll and pitch in
arm P-vt); `z` is calibrated so that the coverage of the pose forecast is reported too. The error of channel `c` at lead
`h` is `e = |y(t + h) - yhat(t + h | t)|`, where `y` is the true deck value and the forecast rates are the ones R-AR
outputs (the numerical derivative of its predicted pose).

### 3.2 Adaptive conformal intervals with delayed feedback

For every channel and lead step a radius `r(t, h, c)` is kept as the empirical quantile of the last `W` realised errors of that
channel and lead, at the level `1 - alpha(t, h, c)`. The level moves by the update of Gibbs and Candes (2021):

```
alpha(t + 1) = alpha(t) + gamma * (alpha_target - miss(t))
```

where `miss = 1` if the realised error exceeded the radius that was issued, else 0. The error of a forecast issued at `t` for lead `h`
is known only at `t + h`. The update therefore uses, at time `t`, the miss of the forecast issued at `t - h` (a delay of `h`
steps). This delayed form is simple and has no coverage proof here; its coverage is tested empirically (section 3.3).

Parameters fixed now: `alpha_target = 0.10` (a 90 % interval) for the main runs, `W` = 1200 scores (120 s of control steps),
`gamma = 0.01` as the starting value. `gamma` may be chosen from {0.005, 0.01, 0.02} on the tuning seeds only (section 8). The
estimator starts from the two minutes of the pre-flight watch: the forecaster is run in shadow on the observed deck before
`t = 0`, which fills the score window and sets the initial `alpha(0) = alpha_target`.

### 3.3 Mondrian (regime-conditional) version

A second version keeps a separate score window and level per regime. The regime of a forecast at lead `h` is the tercile of the
predicted absolute deck vertical speed at that lead; the tercile limits come from the shadow period. Reason: touchdown is
attempted at chosen moments, so the errors that matter are a selected subset and the marginal interval may not cover them
(`RESEARCH_PLAN.md`, section 3, point 4).

### 3.4 What 3a measures and the rule that follows from it

Evaluation realisations are 20 sea realisations of 900 s per sea state and hull (Hs 0.5, 1.0, 2.0, 3.0 m; catamaran and monohull),
seeds 6100 to 6119, disjoint from every seed used so far. The forecaster is R-AR. The intervals are run online and scored against
the truth.

- Marginal coverage per channel, lead (0.5, 1.0, 1.5, 2.0 s) and sea: target 0.90. The coverage is reported with its value for
  every cell. 3a is declared **calibrated** if all of them lie within 0.90 plus or minus 0.03 (the pooled samples are strongly
  correlated in time, so the tolerance is wider than a binomial interval would give).
- Conditional coverage by regime (terciles of predicted deck vertical speed) and by sea state.
- Width of the intervals in physical units against lead, and against the Gaussian interval from the running RMS (baseline B2,
  section 6) and a fixed interval.

**Rule.** If the marginal version is calibrated but some regime deviates from 0.90 by more than 0.05, the Mondrian version is also
run in the confirmation (arm P-M, section 6). Otherwise P-M is only a screening ablation. If the marginal version is not
calibrated, the cause is looked for before 3b is run (window, `gamma`, delay handling), the change is logged in section 13, and 3a
is repeated on new seeds (6200 to 6219).

## 4. Step 0: which part of the forecast error causes the loss (descriptive)

Phase 2 shows that the loss is in normal speed and position, not tilt, but not which forecast coordinate causes it. Four screening
cells on the catamaran at Hs 3.0, 100 landings, seeds 2000 to 2099: synthetic error (Phase 2 family S, rho = 0.7, the equivalent
of R-AR) on heave only, roll only, pitch only, and all three. This needs a coordinate mask on `SyntheticErrorForecaster` (tested to
leave the unmasked behaviour unchanged). The result is descriptive and informs the reading of 3b; it changes no parameter and no
decision rule.

## 5. The use of the intervals (3b): margin on the touchdown limits

The paper's controller has no touchdown limits: its state limits are absolute (roll and pitch 45 degrees, vertical speed 4 m/s,
and so on). The plan's "tighten the touchdown limits by the interval radius" therefore needs limits that refer to the deck. They are
added as soft constraints of the same kind as the existing ones (same slack weights), and only in the landing modes:

- Active in DESCENT and FLARE when the vertical distance to the deck is below `H_on` = 3 m.
- Relative vertical speed: at prediction step `k`, `vz_deck(k) - v_k <= vz(k) <= vz_deck(k) + v_k`, with
  `v_k = max(v_floor, v_lim - r_vz(k))`, where `vz_deck(k)` is the forecast deck vertical speed, `v_lim` is the normal speed limit
  of the success level used for the gate (0.5 m/s, tight), `r_vz(k)` is the radius of the channel `vz` at lead `k`, and `v_floor`
  keeps the problem feasible and the descent going.
- The relative tilt limit (4 degrees minus the roll and pitch radii, floor `a_floor`) is implemented as a second option, arm
  P-vt. It is not used for the gate: tilt was almost never the reason for a failure in Phase 2.

`v_floor` and `H_on` are chosen on the tuning seeds from {0.1, 0.2, 0.3} m/s and {2, 3, 4} m, once, and are the same for every arm
that uses them (section 8).

The expected consequence, from the Phase 2 data: the 90 % radius of the deck vertical speed forecast is about 0.3 m/s at 0.5 s
and 0.5 m/s at 2 s (Hs 3.0), so `v_k` reaches its floor beyond about one second, and the margin acts mainly through the nearest
steps and the floor. The cost to expect is a slower descent, that is a longer landing time. The nominal landing time is about 37 s
for F0 and R-AR (median, Phase 2).

## 6. Arms

| Arm | Forecast | Constraint | Margin `r` |
|---|---|---|---|
| F0 | perfect | none | none (the upper bound) |
| B1 | R-AR | none | none (the Phase 2 result, the lower bound) |
| C0 | R-AR | relative speed limit | 0 (isolates the effect of adding the constraint) |
| B2 | R-AR | relative speed limit | Gaussian: `1.645 * RMS` of the realised errors over the last `W` steps, per channel and lead |
| B4 | R-AR | relative speed limit | constant: the time average of the radius of P in the landing modes, per channel, lead and sea (from the tuning runs) |
| P | R-AR | relative speed limit | adaptive conformal, marginal (section 3.2) |
| P-M | R-AR | relative speed limit | adaptive conformal, Mondrian (section 3.3) |
| P-vt | R-AR | relative speed and tilt limits | as P |

B2 uses the same score window and the same delayed information as P, so the two differ only in how the radius is computed.
B4 has the same average margin as P and none of its adaptation, so P against B4 isolates the value of adapting to the current
state. The plan's B3 (deterministic selection of a quiet window) belongs to the wave-off use and is out of scope here.

## 7. Cells and sample sizes

All cells use the plant of section 2 and horizon 20. Seeds: tuning 6000 to 6029 (30 landings per setting, section 8), calibration
study 6100 to 6119 (section 3.4), screening 2000 to 2099, confirmation 3000 to 3499 (the F0 and B1 cells of Phase 2 on these seeds
are reused as references, after the replay check of section 2), monohull 2000 to 2099.

| Stage | Cells |
|---|---|
| Screening, catamaran, Hs 2.0 and 3.0, 100 landings | C0, B2, B4, P, P-M, P-vt (12 cells) |
| Frontier, catamaran, Hs 3.0, 100 landings | P at target coverage 0.5, 0.7, 0.9, 0.95, 0.99; B2 with the matching Gaussian multipliers; B4 scaled to the same average margin as each P (15 cells) |
| Confirmation, catamaran, Hs 2.0 and 3.0, 500 landings | B2, B4, P, C0, and P-M if the rule of section 3.4 asks for it (8 or 10 cells) |
| Monohull, Hs 3.0, 100 landings, descriptive | C0, B2, P (3 new cells; F0 and B1 are the Phase 2 secondary cells on the same seeds) |

The confirmation cells are fixed by this table before screening, not chosen from the screening result. Screening decides only
whether a confirmation is worth running: if no arm is within 3 points of B1 or better at the gate level in screening at either sea,
the confirmation is run for P only, to report the negative result properly.

## 8. Tuning

Tuning is limited and happens once, on seeds 6000 to 6029, before the screening is run. It never uses the screening or the
confirmation seeds.

- `v_floor` from {0.1, 0.2, 0.3} m/s and `H_on` from {2, 3, 4} m, chosen for arm P, at Hs 3.0 on the catamaran: the pair with the
  highest tight-level success among those with a mean landing time at most 15 % above B1 (B1 is also run on the tuning seeds for
  this). The same pair is used for C0, B2, B4,
  P-M and P-vt. B2 and P therefore get the same tuning opportunity.
- `gamma` from {0.005, 0.01, 0.02} for P only (it has no counterpart in B2).
- The table of B4 is computed on the same tuning landings.
- The grid and the rule are fixed here. If no pair satisfies the time limit, the rule is relaxed to 25 % and this is logged.

## 9. Outcomes, analysis and the decision

**Per landing**: outcome class, the touchdown quantities of Phase 2, landing time (steps times 0.1 s), and for P and B2 the radius
issued at each step of the last second before touchdown and the realised error one step later (coverage at the touchdown, a
diagnostic of the selection effect).

**Success levels** and **statistics** are those of Phase 2 (section 6 of its protocol): exact intervals for rates, paired contrasts on
common seeds with bootstrap intervals and the exact McNemar test, approach tumbles dropped from both sides of a pair, Wilcoxon and
bootstrap for continuous differences, 95th percentile and CVaR95. The gate level is tight for the catamaran. For the monohull
(descriptive) the standard and loose levels are shown, because F0 itself fails the tight and standard levels there in Phase 2.
Every result is also shown with the threshold sweep of Phase 2 (all four limits scaled together), so no claim rests on one cutoff.

**Contrasts of the decision** (confirmation, catamaran, tight level, failure rate; G1 to G3 are read in the same sea, and the
decision needs them in at least one of Hs 2.0 and 3.0):

- G1: P is better than B1 by at least 5 points, 95 % paired interval excluding zero.
- G2: P is better than each of C0, B2 and B4, with the interval excluding zero.
- G3: the mean landing time of P is at most 15 % above that of B1, and within 10 % of the comparator in the G2 contrast being
  read. If P and a comparator differ in landing time by more than 10 %, that G2 contrast is called time-confounded and is decided
  from the frontier cells of section 7 (success against mean landing time, compared at equal time by interpolation).
- 3a was declared calibrated (section 3.4).

**Outcomes.**

- **Strong pass.** G1, G2, G3 and 3a. Calibrated uncertainty has value beyond a constant or Gaussian margin. Go to Phase 4 (the
  second and third use of the intervals, coverage theory).
- **Weak pass.** G1 and G3 hold for P, but P does not beat B2 or B4 (or C0). The gain comes from being conservative, or from the
  relative constraint itself, and not from the calibration. Report which of C0, B2 and B4 matches P. The conformal direction is not
  justified by this use alone; candidate re-scopes are the second and third uses (alignment schedule, wave-off), where a constant
  margin is not an equivalent, or a different loss.
- **Fail.** No arm improves on B1 by 5 points. Report it with the analysis of why (step 0 and the touchdown quantities), and the
  candidate re-scopes: the horizontal position error, the forecaster itself, or the second and third uses.
- A gain that appears only in continuous quantities (speed, position) and not in any success rate is reported as such and does not
  pass by itself.

## 10. Implementation and tests (to be written before running)

- `landing/calibration.py`: score windows, quantile radius, the update of `alpha` with delay, the Mondrian version, the Gaussian
  radius (B2), the constant radius (B4). `landing/uncertainty_mpc.py`: relative bounds in the soft constraints.
- Tests: on an independent identically distributed error stream, the coverage is within 0.02 of the target; on a strongly
  autocorrelated stream (correlation time 3.5 s), within 0.03; after a change in the error scale the coverage returns to the target
  (the adaptation works); the update at time `t` uses no error that is not yet observable (the causality test with a deck object that
  fails on any other access); the delayed update uses exactly the miss `h` steps old; with `r = 0` the relative bounds equal the
  limit; with a very large radius the bounds sit at the floor; the problem stays feasible (soft constraints) over a long run;
  the coordinate mask of step 0 leaves the unmasked synthetic forecaster identical; the replay check of section 2 passes.
- Experiments: `e09_calibration.py` (3a), `e10_attribution.py` (step 0), `e11_tune.py`, `e12_screen3.py`, `e13_confirm3.py`,
  `e14_report3.py`. Each results file records the protocol hash, the code hash and the seeds.

## 11. Compute

From Phase 2: a 100-landing cell takes about 3 minutes and a 500-landing cell about 15 minutes on 18 workers. The extra
constraints and the interval updates add a little per step. Estimated: 3a about 10 minutes, tuning under 30 minutes, step 0 and
screening about 2 hours, frontier about 1 hour, confirmation 2 to 2.5 hours, monohull and extras 20 minutes. No run is started
while another is running.

## 12. Threats to validity (to be repeated in the report)

- The calibration is tested on the same simulated sea (a stationary Gaussian sum of sinusoids) that generated the tuning data.
  A real sea would be nonstationary, and the coverage of the interval there is not shown.
- The delayed adaptive conformal update has no coverage proof in this form. Only empirical coverage is claimed.
- The interval covers the forecast of the deck. The controller error (tracker, wind) enters the touchdown too and is not covered,
  so a calibrated forecast interval does not give a bound on the touchdown error.
- The relative constraint is a new element that the paper's controller does not have. C0 isolates it, but a different way of
  using the margin (a modified reference, the alignment schedule) could give a different result.
- Touchdown attempts are at selected moments. The coverage at touchdown is reported as a diagnostic, and the Mondrian version
  is the planned remedy.
- The success limits are those of Phase 2 and carry its caveats (section 3.7 of the report): the size of any gain depends on them.
- Only one forecaster (R-AR) and one tracker. A better forecaster has a smaller margin to recover.
- Tuning on 30 landings per setting is noisy. The grid is small, fixed in advance and the same for all arms.
- The horizontal position error, a large part of the Phase 2 loss, is not addressed by a margin on vertical speed. The gain is
  limited by the share of the failures that come from the normal speed (see the entry of step 0 in section 13).

## 13. Amendment log

2026-12-06, after implementation and before any Phase 3 run (clarifications of details that sections 3 and 5 left open; no rule,
parameter value or decision criterion changed). Code state: 93 tests pass, and the 12 stored Phase 2 landings of section 2 replay
identically.

1. Pre-flight watch. The shadow period of section 3.2 is 122 s, so that every score window holds the 1200 scores of `W` at
   take-off (a lead of h steps loses h scores at the end). The shadow copy of the forecaster has its own 120 s history, so the
   vessel is assumed to be watched for 242 s before `t = 0`. The flight forecaster is built exactly as in B1 (120 s history, the same
   observation noise stream), so its forecasts are identical to those of B1 and the arms differ only through the constraint. The
   shadow copy has its own observation noise stream (seed offset 1,000,000).
2. Truth. The error is scored against the true deck state that the controller already uses for its state machine (as in Phase 2).
3. The estimator. The radius is the empirical quantile of the window at the level `1 - alpha(t, h, c)` with linear interpolation, the level
   clipped to [0, 1]. A miss is a strict exceedance. The update of `alpha` starts once a window holds 50 scores. The Gaussian radius
   (B2) is `z` times the root mean square of the same window, with `z = 1.645` for the 90 % target (two-sided).
4. Mondrian regimes. The edges are the terciles of the predicted absolute deck vertical speed pooled over the leads of the shadow
   period. The same three regimes are used to report conditional coverage for every method.
5. Tilt option (arm P-vt). The deck roll and pitch used in the controller are expressed in the heading frame, where they mix. One
   radius, the larger of the roll and pitch radii, is used for both bounds. The bounds are centred on the heading-frame deck attitude.
6. Cost. The coverage study 3a costs about 20 minutes on 18 workers (three estimators, 480 runs of 900 s), not 10.

## 14. Out of scope

The second and third uses (uncertainty-scheduled alignment, wave-off), the proof of a coverage guarantee for the landing, any change
to B0 or the tracker (including the approach-phase tumbles), neural forecasters, embedded cost on the STM32, hardware and real
vessel data.

## 15. Relation to `RESEARCH_PLAN.md`

This is the first part of the phase "Conformal calibration and the three uses". Deliberate differences from the plan:

- Only the first use (margin on the touchdown limits) is studied, and it is built as deck-relative soft constraints, because the
  paper's controller has no touchdown limits to tighten.
- Baselines: B1 (point forecast) and B2 (Gaussian tightening) as in the plan, plus C0 (the constraint with no margin) and B4 (constant
  margin) that isolate what the calibration adds. B3 is out of scope.
- The gate of the plan ("P beats B1 and B2 in sea states 5 and 6 at equal or better landing time") is made concrete in section 9
  with time tolerances and a rule for what to conclude if a constant margin does as well.
- Hs up to 3.0 m and one peak period per sea, as in Phase 2. The 500-landing grid is limited to the confirmation cells.
- The proof of the guarantee is not part of this phase.

## 16. References

- Gibbs, I., Candes, E. (2021). Adaptive conformal inference under distribution shift. Advances in Neural Information Processing
  Systems 34. The update of `alpha`.
- Vovk, V., Gammerman, A., Shafer, G. (2005). Algorithmic Learning in a Random World. Springer. Conformal prediction and the
  Mondrian (conditional) version.
- Procházka, J. et al. (2024). Ocean Engineering 313, 119164. The controller.
- The references of `PHASE2_REPORT.md` for the statistics.

2026-12-06, 3a run (`e09_calibration.py`, seeds 6100 to 6119, 480 runs of 900 s, 12 minutes). Result of the rule of section 3.4: all
three estimators are **calibrated** (every coverage within 0.03 of 0.90; the largest deviation is 0.004 for the Gaussian one and 0.001
for the adaptive ones). Two readings that the report must carry. First, the marginal coverage of the adaptive estimator is 0.900 by
construction (the update drives the long-run miss rate to the target), so this check does not by itself show that the interval is
informative. The Gaussian interval, which has no such guarantee, also covers within 0.014, so the errors are close to Gaussian in these
seas. Second, the deviation by regime of the marginal adaptive version is at most 0.029 (largest at Hs 3.0), below the 0.05 of the rule,
so the Mondrian arm P-M is a screening ablation only and is not added to the confirmation. At equal coverage the adaptive radius is
wider than the Gaussian one (for example 0.60 against 0.56 m/s for the heave rate at 2 s, Hs 3.0, catamaran, and 0.62 against 0.58 on the
monohull), so B2 is the stronger competitor in landing time.

2026-12-06, before the tuning run (details that section 5 left as symbols, no rule changed): the speed limit of the margin is
`v_lim` = 0.5 m/s and, for arm P-vt only, the tilt limit is `a_lim` = 4 degrees with the floor `a_floor` = 1 degree (the numbers of the
tight level). The height used to decide whether the margin is active is the measured height of the vehicle above the deck, the one the
controller already uses for its alignment weights. The table of arm B4 is the landing-phase mean radius of P at the tuned setting on the
tuning seeds, per sea, channel and lead; for the frontier cells it is scaled so that the mean heave-rate radius over the leads equals that of
the P cell of the same target coverage.

2026-12-06, step 0 run (`e10_attribution.py`, 4 cells of 100 landings, seeds 2000 to 2099; no decision rule or parameter changed).
Tight-level success at Hs 3.0 with the synthetic error rho 0.7: heave only 56 %, roll only 99 %, pitch only 100 %, all three 57 %,
against 100 % for F0 and 64 % for R-AR. The failures of the synthetic error are almost all of normal speed (43 of 100 for heave only).
R-AR has 26 normal speed failures and also 20 position failures, which the synthetic error does not produce. A check of the forecast
itself (`e10_horizontal_forecast_error.json`) shows why: R-AR extrapolates the deck x, y and yaw at constant velocity, with an RMS
error of 0.41 m in x and 0.57 m in y at 2 s (Hs 3.0), and the synthetic family leaves these exact. Consequences for this protocol,
none of them a change of rule: (a) a margin on the relative vertical speed can only act on the heave part of the loss; if it removed
every normal speed failure, the tight-level success of R-AR at Hs 3.0 would still be limited by the position failures (about 20 of 100),
so the best case is roughly 80 %, and the gain to expect is at most the normal speed share (about 16 of 36 points); (b) roll and
pitch errors cost nothing at the tight level, so arm P-vt is expected to show no effect and stays as a descriptive arm; (c) the 5 point
margin of G1 is still reachable but is a smaller fraction of the available gain than the 29 to 37 points of the Phase 2 gate suggested;
(d) a margin on the horizontal deck position is a possible later use of the intervals and is outside this phase (section 14).


2026-12-06, tuning run (`e11_tune.py`, seeds 6000 to 6029, 30 landings per setting, catamaran, Hs 3.0; rule of section 8 applied as written, the
15 % limit was not relaxed). B1 on these seeds: tight 50 %, mean landing time 35.7 s. Arm P over the grid of `v_floor` and `H_on` (tight
success, landing time): H_on 2 m gives 70 % in 38.6 to 38.7 s for all three floors; H_on 3 m gives 60 to 67 % in about 41 s; H_on 4 m gives
67 to 73 % in 43.0 to 43.6 s, which is 20 to 22 % above B1 and so outside the limit. Chosen: `v_floor` = 0.3 m/s and `H_on` = 2 m (70 %,
38.6 s, the shortest of the three settings tied at 70 %). Gamma at that pair: 0.005 gives 70 %, 0.01 gives 70 %, 0.02 gives 73 % (38.5 s);
chosen `gamma` = 0.02. The three highest values are one landing apart out of 30, so the choice among them is not informative; the rule was
followed because it was fixed before the run. The floors 0.1 and 0.2 m/s differ in only 4 of the 30 landings (checked that the parameter is
passed on), which says that the floor is rarely the active bound once H_on is 2 m. The B4 tables are the landing-phase mean radii of P at the
chosen setting (heave rate, Hs 3.0: 0.19 m/s at 0.1 s, 0.58 at 1 s, 0.66 at 2 s; Hs 2.0: 0.18, 0.43, 0.66). Tuning gain of P over B1 on the
tuning seeds is not a result: the seeds were used to choose the setting, and C0 (the constraint without margin) is not yet run.

2026-12-06, screening run (`e12_screen3.py`, 27 cells of 100 landings, seeds 2000 to 2099, analysed with `e14_report3.py screen`; no rule or
parameter changed). Tight-level success, catamaran: Hs 2.0: B1 66 %, C0 80 %, B2 85 %, B4 84 %, P 87 %, P-M 87 %, P-vt 82 %; Hs 3.0: B1 64 %,
C0 60 %, B2 72 %, B4 70 %, P 69 %, P-M 69 %, P-vt 68 %. Against B1 the contrast of P is -21 points at Hs 2.0 (interval -32 to -10) and
-5 at Hs 3.0 (-16 to +6). The constraint without margin (C0) is -14 at Hs 2.0 (-25 to -3) and +4 at Hs 3.0 (-9 to +17), so at Hs 2.0 most of the
gain is already there with a zero margin. P against C0 is -7 (-17 to +3) and -9 (-21 to +3); P against B2 and B4 is within 3 points in both seas
(intervals contain zero). Mean landing time rises from 36.8 s (B1, Hs 3.0) to 37.7 s (C0) and 39.6 to 39.8 s (P, B2, B4), 8 % above B1, inside
the limit of G3. Standard and loose levels are unchanged within noise (the first is 96 to 100 % everywhere). P-vt and P-M show no effect, as
expected. Monohull (descriptive): C0, B2 and P are at 19, 20 and 18 % tight against 18 % for B1, no effect. Rule of section 7: arms are
better than B1 at Hs 2.0, so the confirmation is run for C0, B2, B4 and P as fixed (not P only).

A property of the design that the report must carry. With `v_lim` = 0.5 m/s and `v_floor` = 0.3 m/s the margin can move the bound only between
0.5 and 0.3 m/s, that is by 0.2 m/s, while the 90 % radius of the heave rate is 0.19 m/s at 0.1 s, 0.30 at 0.4 s, 0.58 at 1 s and 0.66 at 2 s
(table of B4, Hs 3.0). The bound therefore sits at the floor from about the second or third lead on for every method that issues a 90 % interval,
and P, B2 and B4 differ only in the first one or two leads. The frontier shows it: at target miss levels 0.05 and 0.01 the cells of P, B2 and B4 have identical touchdown
quantities and the same 72 % (the margin is saturated, and the floor is the only thing acting). Where the cells differ (target coverage 0.5
and 0.7) the differences are within the noise of 100 landings (P at 0.7: 76 %, B2 69 %, B4 70 %; one cell each). So the screening cannot separate a
calibrated margin from a constant or Gaussian one in this form of the constraint, and the confirmation can only do so if the differences are
small but systematic. The 90 % radius of the deck vertical speed forecast is larger than the tight speed limit itself beyond one second, which is
the content of the limit on what a margin on this limit can do. A different use of the intervals (a margin that is not capped by a floor, a
different quantity, or a different forecaster whose errors are smaller) is a candidate for the report's re-scope section and is not part of this phase.

2026-12-06, confirmation run (`e13_confirm3.py`, 8 cells of 500 landings, seeds 3000 to 3499, analysed with `e14_report3.py confirm`; no rule or
parameter changed). All 4000 landings ended in a landing (no tumble, crash or timeout). Tight-level success, catamaran: Hs 2.0: F0 99.2 %, B1 70.4 %,
C0 75.6 %, B2 85.6 %, B4 87.8 %, P 86.2 %; Hs 3.0: F0 99.0 %, B1 61.8 %, C0 63.2 %, B2 71.6 %, B4 72.4 %, P 71.2 %. Rules of section 9: G1 holds
(P against B1: -15.8 points, interval -20.6 to -11.0, at Hs 2.0; -9.4, -14.8 to -3.8, at Hs 3.0). G3 holds (P time 40.6 s against 37.9 s for B1,
ratio 1.07; 39.1 s against 36.3 s, ratio 1.08; against C0, B2 and B4 the ratio is 1.00 to 1.05, so no contrast is time-confounded and the frontier
is not needed). 3a holds. G2 does not hold: P is better than C0 (-10.6 and -8.0 points, intervals exclude zero) but not better than B2 (-0.6 and
+0.4, intervals -2.8 to 1.6 and -1.8 to 2.6) or B4 (+1.6 and +1.2, intervals -0.4 to 3.6 and -1.4 to 3.8). Outcome by the protocol: **weak pass**.
Where the gain comes from (`e15_failure_causes.py`): landings that exceed the normal speed limit fall from 101 to 24 (Hs 2.0) and from 136 to 35
(Hs 3.0); position failures remain (P: 44 and 118 of 500, F0: 0 and 4), and at Hs 3.0 they rise from 79 (B1) to 118 (P); the explanation (a longer
exposure over the deck, the landing is 2.8 s longer) was not tested. The relative constraint alone (C0) is -5.2 points at Hs 2.0 (interval -10.4 to
0.0, McNemar p 0.059) and -1.4 at Hs 3.0: the screening value of 80 % for C0 at Hs 2.0 was a high draw (75.6 % in 500 landings). Coverage of the
issued intervals: P 0.899 to 0.900 in flight and 0.893 to 0.908 near touchdown; B2 0.897 to 0.901 and 0.893 to 0.909; B4 0.916 to 0.983 and 0.890 to
0.929 (the constant table is conservative in flight). Threshold sweep: the gain of P over B1 is -18.6 points at k 0.8, -15.8 at 1.0, -4.4 at 1.25
and within 0.2 of zero from 1.5 at Hs 2.0; at Hs 3.0 it is -14.6, -9.4, 0.0, and +2.4 (interval 0.4 to 4.6) at k 1.5. The caveat on saturation
of the margin (screening entry above) applies to the confirmation: the equal outcomes of P, B2 and B4 do not show that calibration has no value in any
form of the margin, only in this one on a stationary sea.
