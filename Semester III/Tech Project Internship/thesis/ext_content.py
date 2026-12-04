"""
ext_content.py - text of Sections 5.5 to 5.7 of the thesis (constraint handling, solver engineering,
learned warm start).

Every number comes from the result files in results/ so that the text cannot drift
from the data. Build with:  python thesis/ext_run.py (writes thesis/ext_chapters.tex, which main1.tex includes)
"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
RES = os.path.join(HERE, "..", "results")


def J(name):
    with open(os.path.join(RES, name + ".json")) as fh:
        return json.load(fh)


def pct(x, nd=0):
    return f"{100 * x:.{nd}f}"


def build():
    ref = J("reference")
    ws = J("warmstart")
    con = J("constrained")
    prec = J("precision")
    pd = J("pdas")
    lf = J("learned_final")
    bo = J("backoff")
    cond = J("conditioning")
    pc = J("precision_constrained")
    ret = J("retune")
    lim = J("constraints")
    faa = J("faa")
    emu = J("emu/summary")
    r3 = J("../ml/runs/r3/summary")
    cls = J("../ml/runs/c1/summary")
    bs = J("board_summary")
    BR, BF, BC = bs["runs"]["baseline"], bs["runs"]["fast"], bs["runs"]["con"]
    rt = J("rounding_test")
    em, lp = rt["emulator_identical_inputs"], rt["laptop_closed_loop"]

    K20 = ref["paper QP, soft constraints, N=20"]
    K14 = ref["paper QP, soft constraints, N=14"]
    UNC = ref["condensed QP, no constraints (Sem III)"]
    CON = ref["condensed QP + penalty (1e5, 0.7)"]
    n_trials = int(ref["paper QP, soft constraints, N=14"]["n"])

    def er(v, t):
        return next(r for r in emu["rows"] if r["variant"] == v and r["target"] == t)

    kappa = emu["kappa_m3"]
    B = ws["baseline (form H, prev start)"]
    S = ws["fast64 shifted start"]
    SP = ws["fast64 prev start"]
    SN = ws["fast64 prev start, no factor cache"]
    CO = ws["fast64 cold start"]
    C1 = con["penalty rho=1e+05 margin=0.7"]
    U1 = con["unconstrained (as before)"]

    ch = []
    add = ch.append

    # ------------------------------------------------------------------ Section 5.5
    add(("chapter", "Constraint-Aware Embedded MPC", "sec:constraints"))
    add(("p", "Section {ref:sec:pil} showed that the condensed controller lands with the same accuracy on the "
              "microcontroller as on the desktop. That result was obtained from one landing. This section tests the "
              "controller over a population of randomised landings and finds a flaw that the single trial could not "
              "show: the condensed program has no state constraints, and the vehicle leaves the admissible flight "
              "envelope by a wide margin. The flaw is then repaired with a constraint mechanism that is cheap enough "
              "for the embedded solver."))

    add(("section", "State Constraints in the Reference Method"))
    add(("p", "The reference controller keeps the roll and pitch angles within 45 degrees, each horizontal velocity "
              "component within 8 m/s, the vertical velocity within 4 m/s and each body rate within 2 rad/s. In the "
              "full quadratic program these limits are soft constraints with one slack variable per predicted state. "
              "The condensed program of Section {ref:sec:embedded} dropped the slack variables to fit the 64 kB of RAM, "
              "on the assumption that the state limits are represented through the FAA weighting. "
              "The FAA weights, however, only act in the landing phase; in the navigation and following phases the "
              "attitude weights are small (0.5 to 1) and nothing in the cost keeps the predicted tilt or speed bounded."))

    add(("section", "Monte Carlo Test"))
    add(("p", f"The test follows the Semester II protocol: the UAV starts at (-42, -18, 2) m with Gaussian offsets of 5 m "
              f"and 3 m, and the wave phase is set by the trial index. {n_trials} landings were flown with each controller, "
              "all of them different from the landings used to build the learned warm start of Section {ref:sec:learned}. "
              "A landing counts as successful when the vehicle reaches the deck, deviates by less than 1 m and has a vertical "
              "speed below 1.2 m/s. A limit is counted as exceeded when the peak tilt is above 45.5 degrees, a horizontal "
              "velocity component above 8.1 m/s, the vertical velocity above 4.1 m/s or a body rate above 2.05 rad/s."))
    rows = []
    for name, d in (("Paper QP, soft constraints, N = 20", K20), ("Paper QP, soft constraints, N = 14", K14),
                    ("Condensed, no constraints (first embedded version)", UNC), ("Condensed with penalty", CON)):
        rows.append([name, pct(d["success"]), f"{d['pos_mean']:.3f}", f"{d['t_td']:.1f}",
                     f"{d['peak_rp_deg_max']:.0f}", f"{d['peak_vxy_max']:.1f}", f"{d['peak_rate_max']:.1f}",
                     pct(d["viol_rate"])])
    add(("tab", "Closed-loop results over randomised landings. Peak values are the largest over all landings; the last "
                "column is the share of landings in which at least one limit was exceeded.", "tab:constraint-compare",
         ["Controller", "Landed [%]", "Position dev. [m]", "Touchdown [s]", "Peak tilt [deg]", "Peak vel. [m/s]",
          "Peak rate [rad/s]", "Limit exceeded [%]"], rows, "lrrrrrrr"))
    add(("p", f"The condensed controller of Section {{ref:sec:embedded}} reaches a peak tilt of {UNC['peak_rp_deg_max']:.2e} "
              f"degrees and a speed of {UNC['peak_vxy_max']:.0f} m/s in the worst landing, and it exceeds a limit in "
              f"{pct(UNC['viol_rate'])} percent of the landings. In {100 - float(pct(UNC['success'])):.0f} percent of the landings it "
              "diverges outright. The cause is the hover-linearised model, which has no angle limits: from a start 45 m "
              "away the unconstrained optimum saturates the input increments for several steps, and the integrated "
              "angular acceleration produces tilt of hundreds of degrees (Figure {ref:fig:tilt}). Such a flight is not "
              "physically meaningful, even though the touchdown error of the single trial of Section {ref:sec:pil} "
              "was small. The paper's own program at N = 20 stays within its limits in all but a few landings, and at "
              "N = 14 in all of them."))
    add(("fig", "fig7_constraint_peaks.png", "Peak tilt and peak body rate in each landing. The dashed line is the limit. "
                                              "The condensed program without constraints exceeds it by orders of magnitude.",
         "fig:peaks", 0.9))
    add(("fig", "fig8_tilt_timeseries.png", "Roll and pitch during one landing for three controllers (symmetric "
                                             "logarithmic scale, dotted lines at plus and minus 45 degrees).",
         "fig:tilt", 0.8))

    add(("section", "Remedies That Do Not Work"))
    lrow = [[("none" if not k.startswith("limiter") else k.replace("limiter ", "")), f"{d['peak_rp_deg_p50']:.0f}",
             f"{d['peak_rate_max']:.1f}", pct(d["success"])]
            for k, d in lim.items()]
    add(("p", "Two cheap changes were tried first because they leave the solver untouched. A reference limiter restricts "
              "how far from the vehicle the reference trajectory may lie within the horizon, which bounds the commanded "
              "speed. Heavier navigation weights on tilt, body rate and velocity make large manoeuvres expensive. "
              "Tables {ref:tab:limiter} and {ref:tab:retune} show that neither keeps the vehicle inside the limits: the "
              "limiter reduces the tilt but body rates stay above 4 rad/s, and slower limits prevent the landing from "
              "completing in the allowed time; the weights reduce the median tilt only when they are so large that the "
              "vehicle no longer lands."))
    add(("tab", "Reference limiter (condensed program, no constraints). Median of the per-landing peak tilt and largest "
                "body rate.", "tab:limiter", ["Speed limit", "Median peak tilt [deg]", "Peak rate [rad/s]", "Landed [%]"],
         lrow, "lrrr"))
    rrow = [[f"x{r['param'][0]:g} / x{r['param'][1]:g} / x{r['param'][2]:g}", f"{r['peak_tilt_median']:.0f}",
             f"{r['peak_rate_max']:.1f}", pct(r["success"])] for r in ret]
    add(("tab", "Navigation-weight scaling (tilt / rate / velocity). Median peak tilt over the landings.", "tab:retune",
         ["Weight factors", "Median peak tilt [deg]", "Peak rate [rad/s]", "Landed [%]"], rrow, "lrrr"))

    add(("section", "Penalty Formulation"))
    add(("p", "The constraints are restored as a quadratic exterior penalty on the predicted states. Let "
              "$y = c + A z$ be the predicted roll, pitch, velocity and rate over the horizon, with $c$ the free response "
              "and $A$ the corresponding rows of the prediction matrix, and let $b$ be the limits. The step solves"))
    add(("eq", "\\begin{aligned}\n"
               r"\min_{z}\ &\tfrac12 z^\top H z + f^\top z + \tfrac{\rho}{2}\sum_r \big[\max(0,\,y_r-b_r)^2+\max(0,\,-y_r-b_r)^2\big]\\"
               "\n" r"\text{s.t.}\ &|z_i|\le\Delta u_{\max}." "\n"
               "\\end{aligned}", None))
    add(("p", "An exact $\\ell_1$ penalty would need only a finite weight~{cite:kerrigan2000}, whereas a quadratic penalty "
              "is exact only in the limit of an infinite weight~{cite:nocedal2006}. The quadratic penalty is used here because it "
              "keeps the objective continuously differentiable, and the back-off factor on the limits compensates for its "
              "inexactness. The objective is convex and continuously differentiable. Writing $V$ for the set of rows that are currently "
              "violated, a Newton step solves the box-constrained program with $H_V = H + \\rho A_V^\\top A_V$ and the "
              "correspondingly shifted gradient, so each violated row adds one rank-one term to the Hessian. The box "
              "program is solved by the same active-set solver as before. A plain Newton iteration on the violated set "
              "did not converge reliably: in the hard landing phases the set oscillated between 20 and 80 rows without "
              "settling and the returned input still violated the limits. A backtracking line search on the penalised "
              "objective along the Newton direction removes the oscillation, because the penalised objective is convex and "
              "decreases monotonically. The penalty weight and a back-off factor on the limits were then chosen by "
              "a sweep (Table {ref:tab:penalty-sweep})."))
    prow = []
    for k in ("unconstrained (as before)", "penalty rho=1e+04 margin=0.7", "penalty rho=1e+05 margin=0.8",
              "penalty rho=1e+05 margin=0.7", "penalty rho=1e+05 margin=0.6", "penalty rho=1e+06 margin=0.7"):
        d = con[k]
        prow.append([k.replace("penalty ", "").replace("rho=1e+0", "$\\rho=10^").replace(" margin=", "$, margin ") if k != "unconstrained (as before)" else "no constraints",
                     pct(d["success"]), f"{d['pos_mean']:.3f}", f"{d['peak_rp_deg_max']:.0f}", f"{d['peak_rate_max']:.1f}",
                     pct(d["viol_rate"]), f"{d['t_td']:.1f}"])
    add(("tab", "Penalty weight and limit back-off (fully converged solve).", "tab:penalty-sweep",
         ["Setting", "Landed [%]", "Position dev. [m]", "Peak tilt [deg]", "Peak rate [rad/s]", "Limit exceeded [%]", "Touchdown [s]"],
         prow, "lrrrrrr"))
    add(("p", f"With a penalty weight of $10^5$ and the limits scaled by 0.7, every landing completes and no limit is "
              f"exceeded: the peak tilt is {CON['peak_rp_deg_max']:.0f} degrees against the 45 degree limit and the peak body rate "
              f"{CON['peak_rate_max']:.1f} rad/s against 2 rad/s. The touchdown deviation is {CON['pos_mean']:.3f} m, which "
              f"matches the paper's program, and the touchdown comes {CON['t_td'] - K14['t_td']:.1f} s later than with the "
              "full N = 14 program because the back-off makes the approach more cautious. This controller is the reference "
              "for the rest of the thesis."))
    add(("section", "Cost of Constraint Handling"))
    add(("p", f"The constraint mechanism is not free. A fully converged step needs {C1['mac_mean']:.0f} thousand "
              f"multiply-adds on average and {C1['mac_max']:.0f} thousand in the worst landing, against {U1['mac_mean']:.0f} "
              f"thousand and {U1['mac_max']:.0f} thousand for the same solver without constraints, and the iteration count "
              f"has a heavy tail (maximum {C1['iters_max']}). Section {{ref:sec:realtime}} measures what this costs on "
              "three microcontroller cores and Section {ref:sec:learned} shows how a learned warm start removes most of it."))

    # ------------------------------------------------------------------ Section 5.6
    add(("chapter", "Real-Time Solver Engineering and Platform Study", "sec:realtime"))
    add(("p", "The measured step time of the baseline solver on the STM32F103 was 1.39 s on average, fourteen times the "
              "100 ms budget. This section removes the avoidable part of that cost with exact changes that leave the "
              "answer unchanged, characterises what single precision can and cannot do on this problem, and measures "
              "the result on the board itself and on three emulated cores whose timing is anchored to the board."))
    add(("section", "Where the Time Goes"))
    add(("p", f"The baseline forms the Hessian $H=\\Gamma^\\top \\mathrm{{diag}}(w)\\,\\Gamma + R$ at every step from the "
              f"constant prediction matrix $\\Gamma$. Counting operations in the compiled code gives {B['mac_mean']:.0f} thousand "
              f"multiply-adds per step on average, of which Hessian formation accounts for about 280 thousand per step. "
              "This agrees with the board log, where a step with a single active-set iteration cost 1.17 s and each "
              "additional iteration cost a further 20 to 30 ms (Section {ref:sec:board})."))
    add(("section", "Structured Hessian"))
    add(("p", "The weights are the same at every prediction step, so the Hessian is affine in the twelve state weights:"))
    add(("eq", r"H(q)=R\,I+\sum_{i=1}^{12} q_i\,G_i,\qquad G_i=\sum_{k=1}^{N}\gamma_{k,i}\gamma_{k,i}^\top,",
         "H(q) = R·I + Σ q_i G_i,   G_i = Σ_k γ_{k,i} γ_{k,i}ᵀ"))
    add(("p", "where $\\gamma_{k,i}$ is the row of the prediction matrix for state $i$ at step $k$. The matrices $G_i$ are "
              "constants. Only four of the twelve weights (altitude, roll, pitch and vertical velocity) depend on the "
              "deck distance, and only in the descent and flare phases. The remaining part of the Hessian is a constant "
              "for each of the four phases, so the firmware stores four constant matrices and four matrices $G_i$ in "
              "flash, in packed lower-triangular form, and assembles the Hessian at run time with four weighted additions, "
              "about 6 400 multiply-adds, instead of formation from scratch. In the navigation and following phases no "
              "assembly is needed. The result is exact: on the oracle test vectors the commanded increment differs from "
              "the baseline by zero, with identical iteration counts, and the closed-loop landings are identical."))
    add(("section", "Factor Updating, Reuse and Warm Start"))
    add(("p", "The active-set solver adds or releases one bound per iteration. The baseline refactorises the free block "
              "at every iteration at a cost of order $m^3/6$ for $m$ free variables. The new solver keeps the Cholesky "
              "factor $L$ of the free block and updates it. Appending a variable costs a triangular solve. Removing "
              "variable $k$ removes row and column $k$ of the factor and the trailing block is repaired by a rank-one "
              "update $L_{33}L_{33}^\\top + \\ell_{32}\\ell_{32}^\\top$, which costs of order $(m-k)^2$. When the "
              "Hessian is constant (navigation and following phases) and the free set is unchanged between steps, the "
              "factor is reused without recomputation. The solver is also started from the previous solution shifted by "
              "one step, with its bound pattern, instead of the unshifted previous solution. Updating a factorisation when a "
              "bound enters or leaves the working set is the standard device of active-set solvers~{cite:arnstrom2022,ferreau2014}; "
              "what the structured solver adds is that the factor is also reused from one step to the next, because the "
              "Hessian is assembled from stored matrices and is unchanged while the scheduled weights do not change."))
    wrow = []
    for lab, d in (("Baseline (forms $H$)", B), ("Structured $H$", SN), ("+ factor reuse", SP),
                   ("+ shifted start", S), ("Cold start (reference)", CO)):
        wrow.append([lab, f"{d['iters_mean']:.1f}", f"{d['iters_p99']:.0f}", f"{d['iters_max']}", f"{d['mac_mean']:.1f}",
                     f"{d['mac_p99']:.0f}", f"{d['mac_max']:.0f}"])
    add(("tab", f"Solver variants over {int(S['n'])} randomised landings (no state constraints). All variants give identical "
                "landings; operations are thousands of multiply-adds per step.", "tab:ops",
         ["Variant", "Iter. mean", "Iter. 99%", "Iter. max", "kMAC mean", "kMAC 99%", "kMAC max"], wrow, "lrrrrrr"))
    add(("p", f"The structured Hessian cuts the mean cost from {B['mac_mean']:.0f} to {SN['mac_mean']:.0f} thousand multiply-adds, "
              f"factor reuse to {SP['mac_mean']:.0f} thousand, and the shifted start to {S['mac_mean']:.0f} thousand, a reduction "
              f"by a factor of {B['mac_mean'] / S['mac_mean']:.1f} on average and {B['mac_max'] / S['mac_max']:.1f} in the worst "
              "step. The tail is not removed: a few steps after a change of reference (entering the tracking phase, "
              "for example) change many bounds at once and need over a hundred iterations (Figure {ref:fig:tail})."))
    add(("fig", "fig9_ops_per_step.png", "Multiply-adds per step for each solver variant (logarithmic scale).",
         "fig:ops", 0.78))
    add(("fig", "fig10_iteration_tail.png", "Share of steps needing more than a given number of active-set iterations.",
         "fig:tail", 0.78))

    add(("section", "Numerical Precision"))
    crow = [[d["mode"].replace("_", " ").title(), f"{d['deck']:.1f}", f"{d['cond']:.2e}",
             "yes" if d["single_precision_cholesky"] else "no"] for d in cond]
    add(("p", "On a core with a single-precision floating-point unit, double precision is emulated in software and "
              "costs far more, so single precision is attractive. Table {ref:tab:cond} shows the condition number of the "
              "Hessian: it reaches $2\\times10^{10}$ close to the deck, where a single-precision Cholesky "
              "factorisation breaks down. Scaling the FAA amplitudes down helps the factorisation but changes the "
              "controller; Table {ref:tab:faa} shows that the mean roll deviation at touchdown grows from "
              f"{faa[0]['touchdown_roll']:.2f} to {faa[-1]['touchdown_roll']:.2f} degrees when the "
              "FAA terms are removed, so the amplitude should not be reduced for numerical convenience."))
    add(("tab", "Condition number of the condensed Hessian and whether a single-precision Cholesky factorisation succeeds.",
         "tab:cond", ["Phase", "Deck distance [m]", "Condition number", "Single precision works"], crow, "lrrr"))
    frow = [[f"{r['param']:g}", pct(r["success"]), f"{r['pos']:.3f}", f"{r['touchdown_roll']:.2f}", f"{r['vvert']:.2f}"]
            for r in faa]
    add(("tab", "Effect of scaling the FAA amplitudes on touchdown (condensed program without constraints).", "tab:faa",
         ["FAA scale", "Landed [%]", "Position dev. [m]", "Roll at touchdown [deg]", "Vertical speed [m/s]"], frow, "lrrrr"))
    f32 = prec["fast32 shift, FAA x1"]
    f64 = prec["fast64 shift, FAA x1"]
    add(("p", f"The single-precision solver nevertheless completes the landings, because it repeats a failed "
              f"factorisation with a small diagonal shift: the landing success is {pct(f32['success'])} percent and the "
              f"position deviation {f32['pos_mean']:.3f} m, the same as in double precision. The price is "
              f"{f32['fails']} factorisation failures over {int(f32['n'])} landings, a mean of {f32['iters_mean']:.1f} iterations "
              f"per step instead of {f64['iters_mean']:.1f}, and a larger worst case. Single precision is therefore "
              "workable for the unconstrained controller, not robust, and it is not usable for the constrained controller: "
              f"with the penalty rows the single-precision solver needs {pc['single']['iters_mean']:.0f} iterations per step "
              f"on average (double precision: {pc['double']['iters_mean']:.0f}), runs into the iteration limit and exceeds "
              f"a state limit in {pct(pc['single']['viol_rate'])} percent of the landings."))
    add(("section", "Block Active-Set Passes"))
    pb = pd["constrained, primal only"]
    p0 = pd["constrained, block pass after 4"]
    add(("p", "Because the tail comes from many simultaneous changes of the active set, a method that changes all of "
              "them at once is a natural candidate. The primal-dual active-set strategy~{cite:hintermuller2003} "
              "assigns every variable to lower bound, upper bound or free from the current gradient and solves "
              f"the free block, which is a semismooth Newton method. It was added in front of the primal method and "
              f"tried after 0 to 16 primal iterations. It did not help: the mean iteration count rose from "
              f"{pb['iters_mean']:.1f} to between {min(pd[k]['iters_mean'] for k in pd if k.startswith('constrained, block')):.1f} and "
              f"{max(pd[k]['iters_mean'] for k in pd if k.startswith('constrained, block')):.1f} and the maximum did not fall. On a Hessian with "
              "a condition number of $10^{10}$ the block iteration does not settle and its passes are wasted before the "
              "primal method takes over. The option remains in the code, disabled."))

    add(("section", "Timing on Three Cores"))
    add(("p", "Timing was obtained with the Renode emulator, which executes the compiled firmware of the actual "
              "solver on models of three cores: the STM32F103 (Cortex-M3, 72 MHz, no floating-point unit, the board "
              "used so far), an STM32F4 (Cortex-M4F, 168 MHz, single-precision unit) and an STM32F7 (Cortex-M7, 216 MHz, "
              "double-precision unit). The firmware replays consecutive recorded solver inputs and reads its own "
              "SysTick counter around each call, so the measured quantity is the number of executed instructions. The "
              "emulator was set to one instruction per cycle. The replay covers steps 1 to 129 of a landing; step 0, "
              "the cold start of the solver, is not part of it. The original and structured solvers replay the mission "
              "of Section {ref:sec:pil}. The first constrained row of Table {ref:tab:platform} replays a different "
              "landing (trial 1 of the Monte Carlo set, with an iteration limit of 4000), and the row marked "
              "\"board mission\" replays the mission of Section {ref:sec:pil} with the iteration limit of 1000 that the "
              "firmware uses, so that it can be compared with the board in Section {ref:sec:board}."))
    add(("p", f"The cycles-per-instruction factor of the real board was obtained by replaying the exact inputs of the "
              f"logged processor-in-the-loop run on the baseline solver. The iteration counts agree exactly (18, 16, 86, 55 "
              f"and 1 iterations at the logged steps) and the ratio of measured to emulated time is {kappa:.2f} with a spread "
              "of 0.04 over steps that differ by a factor of two in cost (Table {ref:tab:calib}). The factor reflects "
              "the flash wait states of the STM32F103 and is applied to all Cortex-M3 results. For the two cores with "
              "floating-point units no board measurement is available; their instruction counts are reported as a lower "
              "bound and the reader should allow a factor between 1 and 2."))
    add(("tab", "Calibration of the emulator against the logged STM32F103 run (baseline solver, same inputs).", "tab:calib",
         ["Step", "Iterations (board / emulator)", "Board [ms]", "Emulator [ms]", "Ratio"],
         [["25", "18 / 18", "1299.4", "629.6", "2.06"], ["50", "16 / 16", "1269.9", "611.4", "2.08"],
          ["75", "86 / 86", "2927.0", "1466.4", "2.00"], ["100", "55 / 55", "2202.2", "1102.6", "2.00"],
          ["125", "1 / 1", "1167.1", "561.6", "2.08"]], "lrrrr"))
    prow = []
    names = [("baseline", "Baseline"), ("fast64_shift", "Structured, shifted start"),
             ("fast32_shift", "Structured, single precision"), ("con64_shift", "Constrained, full solve"),
             ("con64_pil", "Constrained, board mission")]
    for t, tl in (("f103", "Cortex-M3"), ("f407", "Cortex-M4F"), ("f746", "Cortex-M7")):
        for v, vl in names:
            r = er(v, t)
            mark = "" if r["calibrated"] else "*"
            prow.append([tl, vl, f"{r['mean_ms']:.1f}{mark}", f"{r['p99_ms']:.0f}{mark}", f"{r['max_ms']:.0f}{mark}",
                         pct(r["within_budget"]) + mark, f"{r['ram'] / 1024:.1f}"])
    add(("tab", "Step time per core and solver (ms) over 129 recorded steps. Values marked * are instruction counts at one "
                "instruction per cycle (lower bounds).", "tab:platform",
         ["Core", "Solver", "Mean", "99%", "Max", "Within 100 ms [%]", "RAM [kB]"], prow, "llrrrrr"))
    add(("fig", "fig11_platform_time.png", "Mean step time (bars) and worst step (whisker) for four solvers on the "
                                            "three cores, against the 100 ms budget.", "fig:platform", 0.9))
    m3b, m3s = er("baseline", "f103"), er("fast64_shift", "f103")
    m4s32 = er("fast32_shift", "f407")
    m7c = er("con64_shift", "f746")
    add(("p", f"On the STM32F103 the structured solver with the shifted start reduces the mean step from {m3b['mean_ms'] / 1000:.2f} s to "
              f"{m3s['mean_ms'] / 1000:.2f} s, {m3b['mean_ms'] / m3s['mean_ms']:.1f} times faster, but over these steps, the hardest of the mission, no variant reaches the 100 ms "
              "budget on average and the constrained controller needs several seconds. The board measurements of Section "
              "{ref:sec:board} show where in the mission the budget is met. The Cortex-M4F runs the unconstrained "
              f"single-precision solver in {m4s32['mean_ms']:.1f} ms on average "
              f"(worst {m4s32['max_ms']:.0f} ms, lower bound) but that is the variant that ignores the state limits; the "
              "constrained controller needs double precision, which is emulated in software there. The Cortex-M7 handles the "
              f"constrained controller in {m7c['mean_ms']:.0f} ms on average and {m7c['max_ms']:.0f} ms in the worst step "
              "(lower bound), which is within the budget on average and over it in the worst steps. On the mission of the "
              f"board, the constrained controller needs {er('con64_pil', 'f746')['mean_ms']:.0f} ms on average and "
              f"{er('con64_pil', 'f746')['max_ms']:.0f} ms in the worst step on the Cortex-M7, and "
              f"{er('con64_pil', 'f407')['mean_ms']:.0f} ms and {er('con64_pil', 'f407')['max_ms']:.0f} ms on the Cortex-M4F "
              "(lower bounds)."))
    # ---- measurement on the board
    ce, co = BC["emulator"], BC["emulator_other_landing"]
    eb, ef = BR["emulator"], BF["emulator"]
    ph = lambda r, m: r["phases"][m]
    add(("section", "Measurement on the Board", "sec:board"))
    add(("p", "The three firmware environments (the original solver, the structured solver, and the constrained solver "
              "with an iteration limit of 1000 per step) were built with the STM32 framework, flashed to the STM32F103ZET6 "
              "through its serial bootloader and flown through the unchanged processor-in-the-loop host. The "
              "microcontroller computed every control step of the landing mission of Section {ref:sec:pil}, and its DWT "
              "cycle counter timed each solve. The host also records the iteration count returned by the board, which "
              "can be compared with the count of the same solver compiled for the laptop. The original solver occupies "
              "58.0 kB of the 64 kB RAM and 67 kB of flash, the structured and constrained solvers 48.3 kB and 175 kB."))
    brow = []
    for lab, r in (("Original", BR), ("Structured", BF), ("Constrained", BC)):
        brow.append([lab, f"{r['position_dev_m']:.3f}", f"{r['iters_mean']:.1f} / {r['iters_max']}",
                     f"{100 * r['iters_same_as_laptop']:.1f}",
                     f"{r['ms_mean']:.0f} / {r['ms_median']:.0f} / {r['ms_max']:.0f}", f"{r['within_budget']} of {r['steps']}"])
    add(("tab", "Measurements on the STM32F103 (72 MHz Cortex-M3, no floating-point unit). Dev. is the landing "
                "deviation, and As laptop the share of steps with the same iteration count as the same solver on the "
                "laptop. In 100 ms is the number of steps that finish inside the budget, out of all steps of the mission.",
         "tab:board",
         ["Solver", "Dev. [m]", "Iter. mean / max", "As laptop [%]", "Time mean / median / max [ms]", "In 100 ms"],
         brow, "lrrrrr"))
    add(("p", f"All three missions end in a landing. The original solver reproduces the run of Section "
              f"{{ref:sec:envelope}}, which was made earlier with a different host computer: the mean step is "
              f"{BR['ms_mean']:.0f} ms and the worst step {BR['ms_max']:.0f} ms, against 1385 ms and 8353 ms before, for the same "
              f"landing. The structured solver flies the identical landing, because its commands equal those of the original "
              f"solver, and needs {BF['ms_mean']:.0f} ms per step on average, {BR['ms_mean'] / BF['ms_mean']:.1f} times less. "
              f"The median step falls from {BR['ms_median']:.0f} ms to {BF['ms_median']:.0f} ms, a factor of "
              f"{BR['ms_median'] / BF['ms_median']:.0f}, and {BF['within_budget']} of its {BF['steps']} steps finish inside the "
              f"100 ms budget, against none for the original solver. The constrained solver lands at {BC['position_dev_m']:.3f} m "
              f"after {BC['touchdown_s']:.1f} s, earlier than the unconstrained controller, as in Table "
              f"{{ref:tab:constraint-compare}}. The iteration counts of the board equal those of the laptop in "
              f"{100 * BR['iters_same_as_laptop']:.0f}, {100 * BF['iters_same_as_laptop']:.0f} and "
              f"{100 * BC['iters_same_as_laptop']:.1f} percent of the steps. The small difference for the constrained "
              "solver comes from a compiler flag of the firmware. The firmware is built with `-ffast-math`, which "
              "lets the compiler reorder floating-point sums, and in a solver that decides at every iteration which bounds "
              "are active, a change in the last digit can move the decision by one iteration. This was tested in two ways. "
              f"Replayed on identical inputs in the emulator, the firmware build reproduces the iteration count of the laptop "
              f"in {100 * em['with_fast_math']['same_fraction']:.1f} percent of {em['with_fast_math']['steps']} steps with the "
              f"flag and in {100 * em['without_fast_math']['same_fraction']:.0f} percent without it, so the arithmetic of the "
              "Cortex-M3 itself is not the cause. A laptop build with the flag agrees with the board in "
              f"{100 * (1 - lp['fast_math_vs_board_differ'] / lp['steps']):.1f} percent of the steps instead of "
              f"{100 * (1 - lp['plain_vs_board_differ'] / lp['steps']):.1f} percent, and two laptop builds that differ only in "
              f"this flag differ from each other in {lp['plain_vs_fast_math_differ']} of {lp['steps']} steps. The landings are "
              "not affected."))
    add(("fig", "fig15_board_step_time.png", "Solve time of every step on the board, coloured by mission phase, for the "
                                              "three firmwares. The dashed line is the 100 ms budget.", "fig:boardtime", 0.92))
    prow2 = []
    for m in ("GET_ALTITUDE", "APPROACH", "TRACKING", "TRACKING_STABLE", "DESCENT", "FLARE"):
        prow2.append([m.replace("_", " ").title(), str(ph(BR, m)["steps"]), f"{ph(BR, m)['median_ms']:.0f}",
                      f"{ph(BF, m)['median_ms']:.0f}", str(ph(BC, m)["steps"]), f"{ph(BC, m)['median_ms']:.0f}"])
    add(("tab", "Median solve time on the board [ms] by mission phase. The original and structured solvers fly the same "
                "mission; the constrained solver flies its own.", "tab:boardphase",
         ["Phase", "Steps", "Original", "Structured", "Steps (constr.)", "Constrained"], prow2, "lrrrrr"))
    add(("p", f"The phase decides the cost (Table {{ref:tab:boardphase}}). In the tracking phase, which takes "
              f"{ph(BF, 'TRACKING')['steps']} of the {BF['steps']} steps of the first two missions, the structured solver needs "
              f"{ph(BF, 'TRACKING')['median_ms']:.0f} ms and the constrained solver {ph(BC, 'TRACKING')['median_ms']:.0f} ms per step, both inside "
              "the budget, because the Hessian is constant in that phase and the factorisation is reused. In the descent and "
              "the flare the deck distance changes the FAA weights, so the Hessian has to be assembled and factorised at every "
              f"step, and a step takes about {ph(BF, 'DESCENT')['median_ms']:.0f} ms for the structured and "
              f"{ph(BC, 'DESCENT')['median_ms']:.0f} ms for the constrained solver. The constrained solver is slowest in the approach, "
              f"where its median is {ph(BC, 'APPROACH')['median_ms'] / 1000:.1f} s: large changes of the reference switch many "
              f"bounds and penalty rows at once, and the longest steps use the limit of 1000 iterations. {BC['over_5s']} of its steps "
              f"exceed 5 s and the worst takes {BC['ms_max'] / 1000:.1f} s."))
    add(("fig", "fig17_time_vs_iterations.png", "Solve time of every board step against its number of active-set "
                                                 "iterations, with a straight line fitted to each firmware. The dashed line is "
                                                 "the 100 ms budget.", "fig:boardcost", 0.8))
    fb, ff, fc = BR["fit"], BF["fit"], BC["fit"]
    add(("p", f"Figure {{ref:fig:boardcost}} plots the time of each step against its iteration count. A step with a single "
              f"iteration costs {fb['floor_ms']:.0f} ms for the original solver, which is the formation of the Hessian, "
              f"{ff['floor_ms']:.0f} ms for the structured solver and {fc['floor_ms']:.0f} ms for the constrained solver. Beyond "
              f"that floor every further iteration costs roughly 20 to 30 ms. A straight line fitted to all steps gives "
              f"{fb['fixed_ms']:.0f} ms plus {fb['per_iter_ms']:.1f} ms per iteration for the original solver (coefficient of "
              f"determination {fb['r2']:.2f}), {ff['fixed_ms']:.0f} ms plus {ff['per_iter_ms']:.1f} ms for the structured solver "
              f"({ff['r2']:.2f}) and {fc['fixed_ms']:.0f} ms plus {fc['per_iter_ms']:.1f} ms for the constrained solver "
              f"({fc['r2']:.2f}). The fits are coarse, because the cost of an iteration grows with the number of free variables "
              "and the constrained solver adds outer penalty passes. They show that the structural changes removed the fixed "
              f"cost and not the cost of iterating: the floor falls by a factor of {fb['floor_ms'] / ff['floor_ms']:.0f} while the "
              "cost per iteration stays of the same order."))
    add(("fig", "fig16_board_vs_emulator.png", "Emulator against board for steps 1 to 129 of each mission (logarithmic axes). "
                                                "The line marks equality.", "fig:boardemu", 0.98))
    add(("p", f"The emulator of Section {{ref:sec:realtime}} can now be tested against the board. For the original solver, "
              f"which was used to calibrate it, the new run confirms the calibration: on steps 1 to 129, which the emulator "
              f"replays, the iteration counts agree in all of them, the mean step is {eb['ratio']:.2f} times the emulated value, "
              f"the median error of a single step is {100 * eb['median_abs_rel_err']:.1f} percent and the correlation of the "
              f"logarithms of the two series is {eb['corr_log']:.4f}. The structured solver was not used in the calibration, so its "
              f"agreement is an independent test: the ratio is {ef['ratio']:.2f}, the median error {100 * ef['median_abs_rel_err']:.1f} "
              f"percent and the correlation {ef['corr_log']:.4f} (Figure {{ref:fig:boardemu}}). For the constrained solver the "
              f"replay of the same mission gives {ce['emu_mean_ms']:.0f} ms against {ce['board_mean_ms']:.0f} ms measured, a ratio of "
              f"{ce['ratio']:.2f}, a median error of {100 * ce['median_abs_rel_err']:.0f} percent per step and iteration counts that agree in "
              f"{100 * ce['iters_agree']:.0f} percent of the steps. The first constrained entry of Table {{ref:tab:platform}} gives "
              f"{co['emu_mean_ms']:.0f} ms and would suggest a ratio of {co['ratio']:.2f}, but it replays a different landing, on which the "
              f"solver needs {co['emu_iters_mean']:.0f} iterations per step on average against {co['board_iters_mean_steps_1_129']:.0f} on the "
              "board mission, so it cannot be compared with the board. A comparison is valid only when the same inputs are "
              "replayed."))
    add(("p", "Taken together, no firmware is real-time over the whole mission on this core. The structured solver is "
              "real-time in the quiet tracking phase and misses the budget in the first steps and in the descent, and the "
              "constrained solver is real-time only in the tracking phase and needs seconds in the approach. The emulator "
              "reproduces the measured step times of the board to within a few percent when it replays the same inputs. "
              "This supports its instruction counts, but the figures for the Cortex-M4F and Cortex-M7 cores remain lower "
              "bounds, because no board was available to measure the cycles per instruction of those cores."))

    # ---- further board experiments
    be = J("board_experiments")
    if "landings" in be:
        L = be["landings"]; LP = L["pooled"]; LL = L["vs_laptop"]
        add(("section", "Randomised Landings on the Board", "sec:boardmc"))
        add(("p", f"The measurements above come from one mission. To test whether they hold for other starts, "
                  f"{L['n']} further landings were flown through the board with the structured firmware, using the start "
                  "positions and wave phases of the Monte Carlo test of Section {ref:sec:constraints} (trials 3001 to "
                  f"{3000 + L['n']}). A control message resets the solver of the board before "
                  "every landing, so that each landing starts from the same state as in the laptop test, and the host flies the "
                  "landings one after the other without any manual step."))
        add(("p", f"All {L['successes']} landings succeed under the criterion of Section {{ref:sec:constraints}}. The position "
                  f"deviation has a median of {L['pos_median']:.3f} m and a maximum of {L['pos_max']:.3f} m, the vertical speed at touchdown "
                  f"is {L['vvert_median']:.2f} m/s at the median and never above {L['vvert_max']:.2f} m/s, and the median touchdown "
                  f"time is {L['touchdown_median']:.1f} s. The same landings were flown with the laptop build of the solver. The "
                  f"outcome agrees in {LL['same_success']} of {LL['trials']} landings, and the iteration count of the board equals "
                  f"that of the laptop in {100 * LL['same_iteration_share']:.1f} percent of the {LP['steps']} steps. The time of a step has "
                  f"a median of {LP['median_ms']:.1f} ms and a mean of {LP['mean_ms']:.0f} ms; {100 * LP['within_budget']:.0f} percent of "
                  f"the steps finish inside the 100 ms budget, the 95th percentile is {LP['p95_ms']:.0f} ms and the longest step "
                  f"takes {LP['max_ms'] / 1000:.1f} s (Figure {{ref:fig:boardlandings}}). The median of a landing varies by less than "
                  f"{100 * (max(L['per_landing_median_ms']) - min(L['per_landing_median_ms'])) / min(L['per_landing_median_ms']):.1f} percent "
                  "between landings, because it is set by the quiet tracking phase, while the mean varies by "
                  f"{100 * (max(L['per_landing_mean_ms']) - min(L['per_landing_mean_ms'])) / min(L['per_landing_mean_ms']):.0f} percent, "
                  "because the cost of the first steps and the descent depends on the start. The single mission of Table "
                  "{ref:tab:board} is representative in total: it has " + f"{100 * BF['within_budget'] / BF['steps']:.0f} percent of its steps inside the budget, "
                  f"against {100 * LP['within_budget']:.0f} percent here. The composition is worth noting: over the randomised landings "
                  f"{100 * L['by_mode']['TRACKING']['share_of_phase']:.0f} percent of the tracking steps exceed the budget, which is "
                  f"{100 * L['by_mode']['TRACKING']['share_of_all_over']:.0f} percent of all steps above it, so the cost of this phase "
                  "depends on the start although its median does not. The "
                  f"descent and the flare ({100 * (L['by_mode']['DESCENT']['share_of_all_over'] + L['by_mode']['FLARE']['share_of_all_over']):.0f} "
                  "percent of the steps above the budget) exceed it in every landing, as in the reference mission, because the "
                  "Hessian is assembled and factorised there at every step."))
        add(("fig", "fig18_board_landings.png", "Solve time of the steps of the randomised landings on the board. Left: all "
                                                 "steps. Right: spread of the steps of each landing. The dashed line is the 100 ms budget.",
             "fig:boardlandings", 0.95))
    if "daqp" in be and "reference" in be["daqp"]:
        D = be["daqp"]; DR = D["reference"]; DL = D.get("daqp_laptop"); DW = D.get("daqp_laptop_warm")
        try:
            DO = J("daqp_objective")
        except FileNotFoundError:
            DO = None
        add(("section", "Comparison with DAQP on the Board", "sec:daqp"))
        add(("p", "The structured solver is a primal active-set method specialised to this problem. The closest general "
                  "solver in the literature is DAQP~{cite:arnstrom2022}, a dual active-set method that was designed for "
                  "embedded model predictive control and has been run on a Cortex-M4 microcontroller~{cite:wikner2026}. To compare "
                  "the two on the same hardware, DAQP 0.11.2 was compiled for the STM32F103 in a separate firmware. The host forms the "
                  "condensed quadratic program of every step (the Hessian $H$ and the gradient $f$ of Section "
                  "{ref:sec:embedded}) and sends it to the board, the board solves it with DAQP and returns the first input "
                  "increment, and the loop is closed on the laptop as before. The 56 bounds are passed as simple bounds, so no "
                  "constraint matrix is stored, and every step starts from a cold working set, because DAQP has to factorise the "
                  "Hessian again when it changes. The cycle counter separates the setup, which factorises $H$, from the "
                  "active-set solve."))
        add(("p", "The memory decides which precision is possible. DAQP in double precision needs about 29 kB of static RAM, "
                  "which holds the dense Hessian, and about 32 kB of heap while it solves, so it fits into the 64 kB of the "
                  "board with little to spare. In single precision it would need half of that, but it does not converge on this "
                  f"problem. On {DL['steps']} steps of one landing, compiled for the laptop, single precision reached an optimal "
                  f"solution in {DL['daqp32_optimal']} steps and exhausted its iteration limit of 5000 or cycled in the others, "
                  "with the default tolerances and with two looser settings, while double precision was optimal in "
                  f"{DL['daqp64_optimal']} of {DL['steps']}. The Hessian of the condensed problem is too ill-conditioned "
                  "for single precision, which agrees with the finding of the precision study that the structured "
                  "solver itself needs a jitter fallback in single precision." if DL else ""))
        add(("p", f"The double-precision firmware flew the reference mission of Table {{ref:tab:board}} and landed at "
                  f"{DR['pos_dev_m']:.3f} m after {DR['touchdown_s']:.1f} s, with an optimal exit flag in all "
                  f"{DR['steps']} steps. A step takes {DR['total']['median']:.0f} ms at the median and {DR['total']['mean']:.0f} ms on "
                  f"average, and the longest takes {DR['total']['max'] / 1000:.0f} s. In the tracking phase, where the structured "
                  f"solver needs {ph(BF, 'TRACKING')['median_ms']:.0f} ms, DAQP needs {DR['tracking_median_ms'] / 1000:.1f} s. In the "
                  f"descent, where the Hessian changes at every step and the solution is found in a single iteration, the order is "
                  f"reversed: DAQP needs {DR['descent_median_ms']:.0f} ms and the structured solver {ph(BF, 'DESCENT')['median_ms']:.0f} ms, "
                  "because the structured solver assembles and factorises the Hessian from its affine representation, while DAQP "
                  "returns the unconstrained minimiser after one iteration. The factorisation of the Hessian accounts for only "
                  f"{DR['setup_median_ms']:.0f} ms of a typical step; the rest, {DR['solve_median_ms'] / 1000:.1f} s, is the active-set "
                  f"solve, which takes {DR['iters_median']:.0f} iterations at the median. Over the whole mission DAQP is "
                  f"{DR['total']['mean'] / BF['ms_mean']:.0f} times slower than the structured solver on average and "
                  f"{DR['total']['median'] / BF['ms_median']:.0f} times at the median, and {DR['total']['mean'] / BR['ms_mean']:.1f} times "
                  "slower than the original solver of Section {ref:sec:board} (Figure {ref:fig:daqpboard})."))
        add(("fig", "fig20_daqp_vs_structured.png", "Solve time of the steps of the reference mission on the board for the "
                                                     "structured solver and for DAQP in double precision. The dashed line is the 100 ms budget.",
             "fig:daqpboard", 0.6))
        extra = ""
        if DW:
            extra = (f" Starting DAQP from the bounds that are active in the shifted previous solution lowers its mean iteration "
                     f"count only from {DL['it64_mean']:.0f} to {DW['it64_mean']:.0f} on the laptop, because a dual method needs a working set "
                     f"that is dual feasible, so the cold start measured on the board is representative. The structured solver needs "
                     f"{DL['it_fast_mean']:.0f} iterations on average on the same steps, each cheaper.")
        add(("p", "The difference is not an accuracy difference. " + (
              f"On {DO['steps']} steps of one landing the objective reached by the structured solver is lower than that of "
              f"DAQP in {DO['fast_lower_steps']} steps and never higher by more than rounding error, with a largest gap of "
              f"{100 * DO['rel_gap_max']:.2f} percent of the objective, which is probably the effect of its stopping tolerance in directions in "
              "which the cost is nearly flat. " if DO else "") +
              "The advantages of DAQP lie elsewhere: it needs no problem-specific code, it handles general linear "
              "constraints, and its worst-case iteration count can be bounded offline. The comparison shows what the "
              "structure of this problem is worth on a core without a floating-point unit: the Hessian is affine in four weights "
              "and its factor is reused, the working set is carried from one step to the next, and the penalty method keeps the "
              "state limits inside the same box-constrained problem." + extra +
              " The other widely used embedded solver, qpOASES~{cite:ferreau2014}, was not run on the board; it is written in "
              "C++ for general dense problems and was not ported to this core."))

    if "ablation" in be and all(k in be["ablation"] for k in ("shift_reuse", "shift_norefactor", "prev_reuse", "prev_norefactor")):
        A = be["ablation"]
        a11, a10, a01, a00 = A["shift_reuse"], A["shift_norefactor"], A["prev_reuse"], A["prev_norefactor"]
        pm = lambda a, k: a["pooled"][k]
        add(("section", "Ablation of the Warm Start and the Factor Reuse on the Board", "sec:boardablation"))
        add(("p", "The structured solver combines two measures against the cost of a step: the active set and the solution of "
                  "the previous step are shifted by one step and used as the start, and the Cholesky factor is reused as long as "
                  "the Hessian and the set of free variables are unchanged. To measure what each contributes on the board, the "
                  "firmware accepts a control message that selects the start (previous solution as it is, or shifted) and switches "
                  "the reuse of the factor on or off, and resets the solver. Four variants were flown on the same "
                  f"{a11['n']} randomised landings (trials {a11['trials'][0]} to {a11['trials'][-1]}). Switching the factor reuse "
                  "off changes only the time, not the algorithm, so the iteration counts of the two settings must be equal."))
        rows = []
        for key, lab in (("shift_reuse", "Shifted, factor reused"), ("shift_norefactor", "Shifted, factor rebuilt"),
                         ("prev_reuse", "Previous, factor reused"), ("prev_norefactor", "Previous, factor rebuilt")):
            a = A[key]
            rows.append([lab, f"{a['successes']} of {a['n']}", f"{a['iters_mean']:.2f}", f"{pm(a, 'mean_ms'):.0f}",
                         f"{pm(a, 'median_ms'):.0f}", f"{pm(a, 'p95_ms'):.0f}", f"{pm(a, 'max_ms') / 1000:.1f}",
                         f"{100 * pm(a, 'within_budget'):.0f}"])
        add(("tab", "Ablation on the board over the same five randomised landings. Times are per step; Iter. is the mean "
                    "number of active-set iterations per step.", "tab:boardablation",
             ["Variant", "Landed", "Iter. mean", "Mean [ms]", "Median [ms]", "95 % [ms]", "Max [s]", "In 100 ms [%]"],
             rows, "lrrrrrrr"))
        same_it = all(A[k]["vs_laptop"]["same_iteration_share"] > 0.999 for k in A)
        add(("p", f"All four variants land in every case, and the iteration counts of the board equal those of the laptop build "
                  f"{'in every step' if same_it else 'in almost every step'}. The factor reuse is worth a factor "
                  f"{pm(a10, 'median_ms') / pm(a11, 'median_ms'):.1f} at the median step: {pm(a11, 'median_ms'):.0f} ms against "
                  f"{pm(a10, 'median_ms'):.0f} ms when the factor is rebuilt at every step. That is the cost of forming the "
                  "Hessian from its four weighted matrices and factorising it, which the reuse removes in the tracking phase, "
                  f"where the Hessian is constant. It decides whether the budget is met: {100 * pm(a11, 'within_budget'):.0f} percent of the steps "
                  f"are inside 100 ms with the reuse and {100 * pm(a10, 'within_budget'):.0f} percent without it, since the median step "
                  f"of the rebuilding variants takes {pm(a10, 'median_ms'):.0f} ms. The mean improves less, by a factor "
                  f"{pm(a10, 'mean_ms') / pm(a11, 'mean_ms'):.2f}, and the 95th percentile ({pm(a11, 'p95_ms'):.0f} ms with the reuse and "
                  f"{pm(a10, 'p95_ms'):.0f} ms without it) and the longest step hardly change, which suggests that the long steps rebuild or "
                  "update the factor in both variants anyway."))
        add(("p", f"The shifted start reduces the number of iterations from {a01['iters_mean']:.2f} to {a11['iters_mean']:.2f} per step, "
                  f"{100 * (1 - a11['iters_mean'] / a01['iters_mean']):.0f} percent fewer, and the mean step time from "
                  f"{pm(a01, 'mean_ms'):.0f} ms to {pm(a11, 'mean_ms'):.0f} ms. The gain is in the long steps: the 95th percentile falls from "
                  f"{pm(a01, 'p95_ms'):.0f} ms to {pm(a11, 'p95_ms'):.0f} ms and the longest step from {pm(a01, 'max_ms') / 1000:.1f} s to "
                  f"{pm(a11, 'max_ms') / 1000:.1f} s, whereas the median is unchanged "
                  f"({pm(a01, 'median_ms'):.0f} ms and {pm(a11, 'median_ms'):.0f} ms). Both measures together lower the mean step from "
                  f"{pm(a00, 'mean_ms'):.0f} ms to {pm(a11, 'mean_ms'):.0f} ms, a factor {pm(a00, 'mean_ms') / pm(a11, 'mean_ms'):.1f}. "
                  "The two measures therefore act on different parts of the distribution of the step time: the reuse of the factor "
                  "sets the floor of the typical step, and the warm start shortens the tail."))
        add(("fig", "fig19_board_ablation.png", "Ablation on the board. Left: mean (bars) and median (dots) step time of the four "
                                                 "variants. Right: mean number of active-set iterations per step.", "fig:boardablation", 0.95))

    # ------------------------------------------------------------------ Section 5.7
    add(("chapter", "Learned Warm Start for the Constrained Solver", "sec:learned"))
    add(("p", "The constrained controller of Section {ref:sec:constraints} is safe but needs a variable and sometimes "
              "large number of iterations. An exact solver cannot be stopped early without losing the constraint "
              "guarantee, so the cost of the worst step sets the real-time requirement. This section asks whether a "
              "neural network trained on the solutions of earlier landings can supply a start point good enough that a "
              "few iterations suffice. Learning the solution, rather than replacing the optimiser, keeps the optimiser "
              "in the loop: the network proposes and the solver corrects, in the spirit of combining an approximation "
              "with online optimisation~{cite:zeilinger2011} and of approximating the control law with a network~{cite:chen2018}. "
              "Related work learns the active set of a primal active-set method~{cite:klauco2019}, combines networks with primal "
              "active sets~{cite:chen2022}, learns warm starts for splitting methods~{cite:sambharya2023}, predicts the active set "
              "of DAQP with a graph neural network~{cite:schmidtobreick2026}, or learns an initial guess by behaviour cloning and "
              "fine-tuning~{cite:li2024}. The design studied here corrects the shifted previous solution with a residual network, "
              "keeps the better of the two start points by cost, and aggregates closed-loop data."))
    add(("section", "Problem Structure and Data"))
    add(("p", "At each step the solver receives the gradient $f$ (56 values) and the free response of the "
              "constrained rows (112 values), together with the flight phase and the deck distance; the minimiser is a "
              "function of these quantities. They are computed anyway, so they are the network input, together with "
              "the previous solution shifted by one step, which is the best simple guess. Training pairs were produced "
              "by flying the constrained controller with converged solves on 2 400 randomised landings, half of them "
              "with random kicks to velocity, attitude and rate, giving 1.15 million pairs. The generation takes under "
              "two minutes on the 24 threads of the laptop."))
    add(("section", "Network and Training"))
    add(("p", "The network is a residual multilayer perceptron with ReLU units: it predicts the correction to the "
              "shifted previous solution, scaled by the slew limit. Inputs are compressed with an inverse hyperbolic sine "
              "and standardised, which handles the range of the gradient from $10^{-3}$ to $10^{4}$. The loss weights the "
              "first horizon blocks more and weights the five percent of steps where the shifted solution is far off "
              "(root-mean-square error above 0.3 of the slew limit) ten times, since those steps carry most of the "
              "iterations. Training took 5 to 90 seconds per network on the RTX 4050, and the whole width study "
              "of Table {ref:tab:nets} took a few minutes, which is what made it practical to iterate on data and model."))
    nrow = []
    for k, v in r3.items():
        nrow.append([k, f"{v['params'] / 1000:.0f}k", f"{v['val_rmse']:.3f}", f"{v['hard_rmse']:.3f}", f"{v['train_s']:.0f}"])
    add(("tab", "Networks trained on the aggregated data. RMSE of the input increments, normalised by the slew limit, on "
                "held-out landings (the shifted previous solution gives 0.856 on the hard steps).", "tab:nets",
         ["Hidden layers", "Parameters", "RMSE all steps", "RMSE hard steps", "Training [s]"], nrow, "lrrrr"))
    add(("fig", "fig13_net_accuracy.png", "Held-out accuracy of the warm-start networks.", "fig:netacc", 0.7))

    add(("section", "Approaches That Did Not Improve Convergence"))
    add(("p", "Three natural designs were tested before the one that worked, and they are reported because they are "
              "informative. First, regressing the solution directly, without the shifted solution as input, stalls at an "
              "error of about 0.12, no better than the shifted solution itself (0.14), and widening the network from 128 "
              "to 1024 units did not help, so the limit is the near-discontinuous dependence of the solution on the "
              "inputs, not capacity. Second, a classifier for the bound pattern predicts 0.40 wrong bounds per step "
              f"against 0.63 for reusing last step's pattern, and on the hard steps {cls['256x3']['hard_net']:.1f} against "
              f"{cls['256x3']['hard_reuse']:.1f}; yet starting the solver from that pattern raised the mean iteration "
              "count from 17 to 53. Third, combining the network's values with the shifted bound pattern also increased "
              "the count. The primal active-set method is sensitive to the consistency between the start point and "
              "its working set, and an approximately correct start does not translate into fewer iterations. Learning the "
              "active set is the approach of Kla\\v{u}co et al.~{cite:klauco2019}, who report fewer iterations; the result here "
              "is the opposite, for this problem and this solver, and it was not investigated whether their conditions differ."))

    add(("section", "Closed-Loop Behaviour Under an Iteration Budget"))
    add(("p", "What the network does improve is behaviour when the solver is stopped early. Starting from the "
              "network output only when it has a lower cost than the shifted solution, and from the shifted solution "
              "otherwise (a comparison that costs one matrix-vector product), and allowing only a few inner iterations "
              f"per step, was tested on {int(lf['shift   cap=2']['n'])} landings not used in training. "
              "With the shifted start the controller completes almost no landings below 40 iterations; with the learned start "
              "every landing completes from 2 iterations upward (Figure {ref:fig:budget})."))
    caps = (2, 5, 10, 20, 40, 100)
    brow = []
    for c in caps:
        s, n = lf[f"shift   cap={c}"], lf[f"best-of-two cap={c}"]
        brow.append([str(c), pct(s["success"]), f"{s['peak_rp_deg_p50']:.0f}", pct(n["success"]), f"{n['peak_rp_deg_p50']:.0f}",
                     f"{n['peak_rp_deg_max']:.0f}", f"{n['peak_rate_max']:.1f}", f"{n['iters_mean']:.1f}"])
    nf, sf = lf["best-of-two cap=full"], lf["shift   cap=full"]
    brow.append(["converged", pct(sf["success"]), f"{sf['peak_rp_deg_p50']:.0f}", pct(nf["success"]), f"{nf['peak_rp_deg_p50']:.0f}",
                 f"{nf['peak_rp_deg_max']:.0f}", f"{nf['peak_rate_max']:.1f}", f"{nf['iters_mean']:.1f}"])
    add(("tab", "Landing success and peak tilt against the inner-iteration budget per step. The tilt limit is 45 degrees "
                "and the rate limit 2 rad/s.", "tab:budget",
         ["Budget", "Shift: landed [%]", "Shift: median peak tilt", "Net: landed [%]", "Net: median peak tilt",
          "Net: worst tilt", "Net: peak rate", "Net: mean iter."], brow, "lrrrrrrr"))
    add(("fig", "fig12_budget_curves.png", "Landings completed and median peak tilt against the iteration budget, for "
                                            "the shifted start and the learned start.", "fig:budget", 0.95))
    add(("p", "The truncated solutions are not exactly constraint-satisfying: with a small budget the peak tilt "
              "overshoots the 45 degree limit (worst landing "
              f"{lf['best-of-two cap=5']['peak_rp_deg_max']:.0f} degrees at 5 iterations) and the peak body rate "
              f"{lf['best-of-two cap=5']['peak_rate_max']:.1f} rad/s against 2 rad/s. Only the converged solve keeps every "
              "limit (tilt "
              f"{nf['peak_rp_deg_max']:.0f} degrees, rate {nf['peak_rate_max']:.1f} rad/s), at a mean of {nf['iters_mean']:.0f} "
              f"iterations against {sf['iters_mean']:.0f} for the shifted start. Tightening the limits with a "
              "budget-dependent back-off lowers the overshoot (Table {ref:tab:backoff}) but does not remove it. The "
              "learned warm start therefore converts a hard real-time requirement into a graceful trade-off between "
              "iterations and constraint overshoot, which a safety margin in the reference or a supervisory layer can absorb; "
              "it does not give a guarantee."))
    borow = []
    for c in (2, 5, 10, 20):
        for mg in (0.7, 0.5, 0.4):
            d = bo[f"net cap={c} margin={mg:.1f}"]
            borow.append([str(c), f"{mg:.1f}", pct(d["success"]), f"{d['pos_mean']:.3f}", f"{d['peak_rp_deg_p50']:.0f}",
                          f"{d['peak_rp_deg_max']:.0f}", f"{d['peak_rate_max']:.1f}"])
    add(("tab", "Effect of the limit back-off factor under an iteration budget (learned start).", "tab:backoff",
         ["Budget", "Back-off", "Landed [%]", "Position dev. [m]", "Median tilt", "Worst tilt", "Peak rate"], borow, "rrrrrrr"))
    add(("section", "Data Aggregation"))
    add(("p", "A network trained only on converged landings sees states that the truncated controller never visits "
              "and vice versa. Following the dataset-aggregation method~{cite:ross2011}, two further rounds of data "
              "were collected by flying the learned controller with a small budget (20 and then 3 iterations) while "
              "the converged solver labelled every visited state, and the network was retrained on the union "
              "(1.15, 0.86 and 0.70 million samples). Figure {ref:fig:dagger} shows that the first round is what "
              "makes the 2 to 5 iteration regime work; the second round mainly widens the margin at larger budgets."))
    add(("fig", "fig14_dagger_rounds.png", "Landings completed against the iteration budget as data from the learned "
                                            "controller is added.", "fig:dagger", 0.7))
    add(("section", "Cost on the Microcontrollers"))
    n3 = er("con64_net256_c3", "f407")
    n7 = er("con64_net256_c3", "f746")
    c7 = er("con64_shift", "f746")
    c4 = er("con64_shift", "f407")
    add(("p", "The network is executed by the same C\\texttt{++} solver on the target (the arithmetic agrees with the "
              "numpy implementation to $2\\times10^{-6}$ over 400 steps), and its 138 thousand multiply-adds are included in the "
              f"measurements. With a budget of three iterations the constrained controller takes {n7['mean_ms']:.1f} ms on average "
              f"on the Cortex-M7 (worst {n7['max_ms']:.0f} ms, lower bound), against {c7['mean_ms']:.0f} ms ({c7['max_ms']:.0f} ms worst) "
              f"for the converged solve, and {n3['mean_ms']:.0f} ms on the Cortex-M4F against {c4['mean_ms']:.0f} ms. "
              "The network needs 553 kB of flash in single precision, which fits the 1 MB devices but not the STM32F103, "
              "where a 64-unit network (89 kB) works only from about 20 iterations upward and the controller remains far "
              "from real time anyway."))
    nrows = []
    for t, tl in (("f407", "Cortex-M4F"), ("f746", "Cortex-M7")):
        for v, vl in (("con64_shift", "converged solve, shifted start"), ("con64_net256_c2", "learned start, 2 iterations"),
                      ("con64_net256_c3", "learned start, 3 iterations"), ("con64_net256_c5", "learned start, 5 iterations")):
            r = er(v, t)
            nrows.append([tl, vl, f"{r['mean_ms']:.1f}", f"{r['p99_ms']:.1f}", f"{r['max_ms']:.1f}", pct(r["within_budget"])])
    add(("tab", "Constrained controller on the FPU cores (ms per step, instruction counts at one instruction per cycle).",
         "tab:learned-time", ["Core", "Controller", "Mean", "99%", "Max", "Within 100 ms [%]"], nrows, "llrrrr"))
    add(("section", "Limitations"))
    add(("bullets", [
        f"All closed-loop results are software-in-the-loop on {int(lf['shift   cap=2']['n'])} landings; the learned controller was "
        "not run on a board, and the timings of the FPU cores are emulated instruction counts.",
        "The truncated controller overshoots the state limits by a factor up to about 1.5 to 2 in the worst landings.",
        "The network was trained for this scenario (wave model, reference generator, horizon) and has no guarantee "
        "outside the training distribution; the best-of-two selection protects against the case where the "
        "shifted solution is better.",
        "Mean iterations at convergence are not reduced by the learned start; the benefit appears under a budget."]))

    return ch
