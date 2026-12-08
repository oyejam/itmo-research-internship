# Research Internship plan: calibrated deck-forecast uncertainty for MPC landing on a moving vessel

Status: direction approved (2026-12-05); Phase 1 complete (2026-12-05, see `PHASE1_REPORT.md`); Phase 2 complete (2026-12-06, see `PHASE2_REPORT.md`, decision: pass); Phase 3 complete (2026-12-06, see `PHASE3_REPORT.md`, outcome: weak pass); the report of the research internship is in `report/`.
Evidence for the novelty claim is in `Literature/Gap analysis/RESEARCH_INTERNSHIP_LITERATURE.md` (local, not tracked).

## 1. How this answers "use a different model from the reproduced paper"

The reproduced paper (Procházka et al. 2024) uses one hover-linearised 12-state UAV model, a sum of Gerstner waves for
the vessel, and deck states that are predicted by a model without any statement of their error. This plan replaces
**all three** and keeps the paper only as the benchmark controller:

| Part | Reproduced paper | This work (different model) |
|---|---|---|
| Sea | 3 Gerstner waves, known parameters | irregular sea from a JONSWAP spectrum (Hs, Tp, gamma) with directional spreading |
| Vessel | Fossen-type USV driven by those waves | linear seakeeping (response amplitude operators) of a small catamaran USV in heave, roll and pitch |
| UAV plant | 12-state hover linearisation as the real plant | nonlinear 6-DOF rigid body with rotor lag, quadratic drag, gusts, and the reference tracker between MPC and the vehicle |
| Deck forecast | model-based, error not studied | data-driven online forecaster (harmonic Kalman filter, optionally a GRU on the GPU) with **calibrated intervals** |
| Controller | MPC with Forcing Attitude Alignment (FAA) | the same MPC as baseline, plus an uncertainty-aware version (section 3) |

If the supervisor's intended "approved model" is a specific published sea or vessel model, it replaces the sea and
vessel rows without changing the rest (the 6-DOF USV model of Novák et al. 2025 is the obvious alternative).

## 2. Research question and claim

**Question.** How much does the quality of the deck-motion forecast limit an MPC landing controller with forcing
attitude alignment, and can online-calibrated forecast uncertainty make the controller safer without making it
overly conservative?

**Claim to test (not yet a result).** Feeding horizon-wise conformal forecast intervals into (i) the touchdown
constraints, (ii) the start of the attitude alignment and (iii) the wave-off decision raises the share of landings that
meet the touchdown criteria in high sea states compared with the same controller using point forecasts, with a
stated long-run coverage guarantee and a bounded loss of landing speed.

## 3. Method

1. **Forecaster.** Deck pose estimate (heave, roll, pitch and rates) with measurement noise; forecast over the MPC
   horizon (N steps of 0.1 s, so about 2 s; error grows with horizon).
2. **Calibration.** For every horizon step h an adaptive conformal interval with delayed feedback
   (alpha_{t+1} = alpha_t + gamma (alpha - err_t), after Gibbs and Candès; delayed form as in Dixit et al.). Scores are
   normalised per coordinate. Output: radius r_{t,h} per coordinate.
3. **Use in the MPC.**
   - *Constraint tightening:* touchdown relative vertical speed and tilt mismatch limits reduced by the radius at the
     predicted touchdown step.
   - *Uncertainty-scheduled FAA:* the alignment distance and weight growth depend on the attitude radius (wide interval,
     earlier and stronger alignment), replacing the fixed exponential schedule.
   - *Wave-off:* if the tightened problem is infeasible or the risk estimate exceeds a threshold, hold and retry
     (as in the hardware trials of the CBF-based work, but driven by a calibrated risk).
4. **Guarantee (to be proved, with assumptions stated).** Under long-run coverage of the forecast error (adaptive
   conformal inference), a bounded tracking error of the UAV with its reference tracker (identified, or a tube bound),
   and a Lipschitz touchdown condition, the long-run fraction of touchdown-criteria violations is bounded by the sum of
   the per-coordinate miscoverage levels. Open point and likely contribution: touchdown is attempted only when the
   forecast looks quiet, so errors at touchdown are a *selected* subset. Use regime-conditional (Mondrian) calibration
   by predicted deck-speed level and test the empirical conditional coverage.
5. **Embedded cost (optional, ties to the Tech Project).** One quantile lookup per horizon step; measure it on the
   STM32 with the existing cycle-counter pipeline.

## 4. Evaluation protocol (what makes it a journal-level study)

- **Plants:** reproduced linear plant (sanity check, must reproduce the paper's results) and the new nonlinear plant.
- **Sea states:** WMO 3 to 6 (Hs about 0.5 to 4 m), 3 peak periods each, random phases and headings.
- **Size:** at least 500 landings per sea-state cell; confidence intervals on every rate (Clopper-Pearson).
- **Controllers:** B0 paper's MPC-FAA with its own model-based predictor; B1 same with the data-driven forecaster and
  point forecasts; B2 Gaussian chance-constraint tightening from the running forecast RMSE; B3 deterministic
  peak or window selection (as in recent GRU and USV-window work); P proposed.
- **Metrics:** success rate by criterion (position, relative vertical speed, tilt mismatch), 95th percentile and CVaR of
  touchdown severity, wave-off rate, time to land, empirical coverage (marginal and conditional), interval width.
- **Ablations:** each of the three uses of the intervals on or off; calibration without delay handling; fixed vs adaptive alpha.
- **Sensitivity study (publishable alone):** landing success against forecast RMSE and horizon, across sea states, for B0 and B1.
- **Data:** synthetic irregular-sea data first. Check whether real vessel-motion records are obtainable (public
  datasets, or the CTU group's published recordings) for a final validation of the forecaster and its coverage.

## 5. Plan in phases (16 weeks assumed, adjust to the semester)

| Weeks | Phase | Deliverable | Go/no-go test |
|---|---|---|---|
| 1 to 4 | Independent models: JONSWAP sea, RAO vessel, nonlinear UAV with tracker; reproduce B0 on the linear plant | validated simulator, B0 results match the earlier reproduction | B0 on the new plant still lands in calm seas. Result: passed, 957 of 960 landings on the nonlinear rungs, 160 of 160 on the linear plant with the new sea |
| 5 to 7 | Sensitivity study B0 and B1 | success vs forecast error and horizon | a clear degradation with forecast error (otherwise the problem is not worth solving) |
| 8 to 11 | Conformal calibration and the three uses, Monte Carlo against B2 and B3 | main results | P beats B1 and B2 in sea states 5 and 6 at equal or better landing time |
| 12 to 14 | Coverage analysis, conditional calibration, theorem and proof | theory section | conditional coverage achieved or limits quantified |
| 15 to 16 | Writing, figures, release of code and data | journal manuscript draft | internal review |

## 6. Risks and answers

| Risk | Answer |
|---|---|
| A competitor publishes the same idea | monthly arXiv watch; publish the sensitivity study early (preprint) |
| The calibrated version brings no gain | the sensitivity study and the benchmark are still a result; report the negative finding with the analysis of why |
| Intervals too conservative (wave-offs, long landings) | report the success versus landing-time trade-off curve; tune alpha |
| Reviewers want hardware | state simulation-only scope clearly; offer recorded vessel-motion replay; hardware is a later step |
| Simulator realism questioned | validate the vessel model against published RAO or recorded data; use two plants |
| Theory too strong for the time | state the guarantee as long-run coverage plus empirical conditional coverage |

## 7. Candidate journals (verify scope, length and current rules before choosing)

Ocean Engineering (the venue of the reproduced paper, marine fit), IEEE Transactions on Control Systems Technology,
Control Engineering Practice, Journal of Field Robotics, IEEE Robotics and Automation Letters for a short version.

## 8. Other directions considered and set aside

- *Landing-window selection alone:* crowded in 2026 (GRU peak selection, USV window planning, tube MPC with guaranteed timing).
- *Impact-aware touchdown:* covered by the heaving-deck impact-aware MPC (2026).
- *Reinforcement-learning landing:* covered (WaveLander 2026), and gives no model-based guarantee.
- *Hover-linearisation validity study alone:* useful as Phase 1 and Phase 2 here, but an incremental paper on its own.
- *Embedded certification of the solver:* belongs to the Tech Project and to the paper outlined in `PAPER_OUTLINE.md`.

## 9. Planned against delivered (2026-12-08)

Sections 1 to 8 above are the plan as it was written and are kept unchanged. This section records what was done and what was not.

| Plan item | Delivered |
|---|---|
| Independent sea, vessel and nonlinear UAV with tracker; B0 reproduced | Done (`PHASE1_REPORT.md`). 957 of 960 landings with a perfect forecast on the nonlinear rungs. |
| Sensitivity of landing success to forecast error and horizon | Done (`PHASE2_REPORT.md`), 500 paired landings per confirmation cell. Pass at the tight level only. |
| Data-driven forecaster (harmonic Kalman filter, optionally GRU) | Not built. An autoregressive forecaster (R-AR) and a hold forecaster (R-hold) were used. |
| Adaptive conformal intervals with delayed feedback; Mondrian version | Done (`PHASE3_REPORT.md`). Marginal coverage within 0.004 of 0.90; the Mondrian arm stayed an ablation. |
| Use 1, tightening of the touchdown limits | Done as a deck-relative speed limit with a margin. Weak pass. |
| Use 2 (uncertainty-scheduled alignment) and use 3 (wave-off) | Not done. |
| B2 Gaussian tightening | Done. B3 (window selection) not done. C0 and B4 were added to isolate the constraint and a constant margin. |
| Ablations: calibration without delay handling, fixed against adaptive alpha | Fixed against adaptive alpha done in Phase 4 (no difference found). Delay handling not done. |
| Guarantee and proof | Not done. Only empirical coverage is claimed. |
| Embedded cost on the STM32 | Not done. |
| Real vessel data | Not obtained. |
| Sea states WMO 3 to 6, three peak periods each | Hs 0.5 to 3.0 m with one peak period each, and in Phase 4 a descriptive sea at Hs 4.0 m, the lower edge of state 6 (200 landings per cell). Higher seas were not tested. |
| 500 landings per sea-state cell | Only the confirmation cells (Hs 2.0 and 3.0 m); screening cells have 100. |

Points that the plan did not foresee and that limit the findings:

- The paper's controller has no touchdown limits, so the margin needed a new deck-relative constraint (C0 isolates it).
- The effect of forecast error appears at limits chosen for sensitivity (the tight level) and not at the limits of the paper.
- The margin saturates at its floor, so P, B2 and B4 act alike. What the confirmation shows is the value of a lower relative speed limit near touchdown, not the value of calibrating it. A constant lower limit with no uncertainty was not run.
- Part of the loss comes from the horizontal extrapolation of the deck position, which a margin on the vertical speed cannot reach. The share of it was inferred from synthetic errors and not measured on R-AR.

These points were tested afterwards (`PHASE4_REPORT.md`, `PHASE5_REPORT.md`): a constant limit of 0.3 m/s with no uncertainty is
equivalent to the calibrated margin within 3 points, and about 38 % of the loss is due to the horizontal forecast (Hs 2.0 and 3.0 m).
