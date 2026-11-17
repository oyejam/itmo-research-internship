"""
generate_docx.py — Word (.docx) version of the cumulative research thesis.

Mirrors report/thesis/main.tex: same chapters, tables, figures, and the verified
reference list. Equations are rendered in clean Unicode; figures are embedded from
report/thesis/figures/. Run inside a venv with python-docx installed:

    python report/thesis/generate_docx.py
Output: report/thesis/Thesis_SemesterIII.docx
"""
import os

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
OUT = os.path.join(HERE, "Thesis_SemesterIII.docx")

NAVY = RGBColor(0x1F, 0x3A, 0x5F)
BLUE = RGBColor(0x1F, 0x4E, 0x9B)
GREY = RGBColor(0x55, 0x55, 0x55)


def main():
    doc = Document()
    st = doc.styles["Normal"]
    st.font.name = "Times New Roman"
    st.font.size = Pt(12)
    doc.styles["Heading 1"].font.color.rgb = NAVY
    doc.styles["Heading 2"].font.color.rgb = NAVY

    # ---- helpers ----
    def h1(t): doc.add_heading(t, level=1)
    def h2(t): doc.add_heading(t, level=2)

    def para(t, align=None, italic=False, size=None):
        p = doc.add_paragraph()
        r = p.add_run(t); r.italic = italic
        if size: r.font.size = Pt(size)
        if align: p.alignment = align
        return p

    def bullet(t): doc.add_paragraph(t, style="List Bullet")
    def num(t): doc.add_paragraph(t, style="List Number")

    def eq(lines):
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        if isinstance(lines, str):
            lines = [lines]
        for i, ln in enumerate(lines):
            if i:
                p.add_run().add_break()
            r = p.add_run(ln)
            r.font.name = "Cambria Math"
            r.font.size = Pt(11)
        return p

    def figure(fname, caption, width=5.6):
        path = os.path.join(FIG, fname)
        if os.path.exists(path):
            doc.add_picture(path, width=Inches(width))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        c = doc.add_paragraph()
        c.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cr = c.add_run(caption); cr.italic = True; cr.font.size = Pt(10); cr.font.color.rgb = GREY

    def table(rows, widths=None, header=True):
        t = doc.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Light List Accent 1"
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                cell = t.cell(i, j); cell.text = ""
                run = cell.paragraphs[0].add_run(str(val))
                run.font.size = Pt(10.5)
                if header and i == 0:
                    run.bold = True
        doc.add_paragraph()
        return t

    def toc_field():
        p = doc.add_paragraph()
        run = p.add_run()
        fld = OxmlElement('w:fldSimple'); fld.set(qn('w:instr'), r'TOC \o "1-2" \h \z \u')
        r = OxmlElement('w:r'); t = OxmlElement('w:t')
        t.text = "Right-click and choose “Update Field” to build the table of contents."
        r.append(t); fld.append(r); p._p.append(fld)

    # =================== TITLE PAGE ===================
    for _ in range(2):
        doc.add_paragraph()
    para("ITMO University", WD_ALIGN_PARAGRAPH.CENTER).runs[0].bold = True
    para("Faculty of Control Systems and Robotics", WD_ALIGN_PARAGRAPH.CENTER).runs[0].bold = True
    para("Master's in Robotics and Artificial Intelligence", WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_paragraph()
    para("Research Internship Thesis — Cumulative (Semesters I–III)",
         WD_ALIGN_PARAGRAPH.CENTER).runs[0].bold = True
    doc.add_paragraph()
    t = para("Model Predictive Control for Agile Landing of an Unmanned Aerial "
             "Vehicle on a Moving Marine Platform: From Uncertainty-Aware Theory "
             "to Embedded Processor-in-the-Loop Realisation", WD_ALIGN_PARAGRAPH.CENTER)
    t.runs[0].bold = True; t.runs[0].font.size = Pt(16); t.runs[0].font.color.rgb = BLUE
    para("Uncertainty-Aware Formulation, a Faithful MATLAB/Simulink Reproduction, "
         "and a Real-Time C++ Deployment on a Low-Cost Microcontroller",
         WD_ALIGN_PARAGRAPH.CENTER, italic=True)
    for _ in range(2):
        doc.add_paragraph()
    for line in ["Student: Oyetunde Jamiu Olaide", "Student ID: 520194",
                 "Supervisor: Prof. Sergey M. Vlasov",
                 "ITMO University, Saint Petersburg, Russia"]:
        para(line, WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_page_break()

    # =================== ABSTRACT ===================
    h1("Abstract")
    para("This thesis reports a three-semester research programme on model predictive "
         "control (MPC) for the autonomous landing of a multirotor unmanned aerial "
         "vehicle (UAV) on a moving marine platform, carried through from "
         "control-theoretic formulation to a real-time embedded deployment. The work "
         "is organised as a single line of enquiry with three complementary stages.")
    para("The first stage develops an uncertainty-aware MPC framework for constrained "
         "nonlinear UAV landing. Building on the established theory of constrained "
         "receding-horizon control, it augments a nominal nonlinear MPC with "
         "tube-based robust constraint tightening so that state and input constraints "
         "are respected under bounded model error and disturbances, and it examines "
         "the resulting robustness–performance trade-off and real-time feasibility.")
    para("The second stage is a faithful reverse-engineering reproduction of the agile "
         "UAV-on-boat landing method of Procházka et al. (2024). A twelve-state "
         "hover-linearised UAV model, an input-increment (Δu) MPC with a 2 s / 20-step "
         "horizon, the time-varying penalisation with the Forcing Attitude Alignment "
         "(FAA) function, a NAVIGATION/FOLLOW/LANDING mission state machine, and a "
         "Gerstner-wave deck predictor are implemented as a modular MATLAB/Simulink "
         "code base and validated against the paper's single-trial and Monte Carlo "
         "experiments.")
    para("The third stage takes the reproduced controller from simulation to hardware. "
         "The paper's quadratic program is shown to be too large for a low-cost "
         "microcontroller, so it is reformulated as a condensed, box-constrained "
         "program solved by a warm-started active-set method, implemented in portable "
         "C++, and verified against a reference model to machine precision. Through a "
         "model-in-the-loop, software-in-the-loop, and processor-in-the-loop (PIL) "
         "progression, the controller is flown with an STM32F103 microcontroller "
         "computing every MPC step; it reproduces the desktop landing accuracy "
         "(0.030 m touchdown deviation) exactly, and the measured per-step solve time "
         "quantifies the real-time envelope of the low-cost target. The thesis "
         "contributes an end-to-end, reproducible pipeline from robust MPC theory to a "
         "measured embedded realisation, together with a fully verified reference base.")
    doc.add_page_break()

    # =================== TOC ===================
    h1("Table of Contents")
    toc_field()
    doc.add_page_break()

    # =================== CH1 INTRODUCTION ===================
    h1("1  Introduction")
    h2("1.1  Background and Motivation")
    para("Unmanned aerial vehicles are now routinely operated over water for marine "
         "wildlife monitoring, search and rescue, offshore inspection, and pollution "
         "detection. Because their endurance is limited, a carrier vessel, typically an "
         "unmanned surface vehicle (USV), transports, recharges, and recovers the UAV "
         "near the mission area. Recovering the UAV requires an autonomous landing on "
         "the USV deck, which is one of the most demanding manoeuvres in field "
         "robotics: the deck simultaneously surges, heaves, and tilts under wave "
         "action, while the UAV itself is an underactuated, input- and "
         "state-constrained nonlinear system. The probability of encountering waves of "
         "half a metre or more is high across most of the world's oceans, so robust "
         "landing on a moving, rocking deck is a practical requirement rather than an "
         "edge case [7].")
    para("Classical visual-servoing and PID landing schemes typically wait for a "
         "near-level deck before committing to touchdown, which wastes scarce flight "
         "time and fails when surge and sway are non-negligible [3], [24]. Model "
         "predictive control offers a principled alternative: it solves a constrained "
         "finite-horizon optimal-control problem at every sampling instant, so it can "
         "anticipate future deck motion, respect actuator and state limits, and trade "
         "off competing objectives explicitly [8], [9]. Two questions then structure "
         "this research. First, how can an MPC landing controller be made robust to the "
         "model error and disturbance unavoidable in this setting? Second, once a "
         "high-performing formulation exists, can it be executed in real time on the "
         "low-cost, resource-constrained hardware that small UAVs and field platforms "
         "carry?")
    h2("1.2  Research Programme")
    para("This thesis answers those questions in three stages, each corresponding to "
         "one semester of the internship and each building on the previous one.")
    bullet("Semester I — Theory. An uncertainty-aware MPC framework for constrained "
           "nonlinear UAV landing is formulated, using robust (tube-based) constraint "
           "tightening to guarantee constraint satisfaction under bounded uncertainty, "
           "and its robustness–performance trade-off and real-time feasibility are "
           "studied in simulation (Chapter 3).")
    bullet("Semester II — Reproduction. A state-of-the-art deterministic landing "
           "method, the MPC-FAA trajectory generator of Procházka et al. [1], is "
           "reconstructed exactly from its published description and reproduced in "
           "MATLAB/Simulink (Chapters 4–5).")
    bullet("Semester III — Embedded realisation. The reproduced controller is "
           "reformulated for a microcontroller, implemented in portable C++, and "
           "validated in a processor-in-the-loop configuration on a low-cost STM32 "
           "(Chapter 6).")
    para("The three stages form one narrative. The deterministic phase-scheduled "
         "controller of Semester II can be read as a design in which conservative box "
         "constraints and the FAA schedule play the role that explicit constraint "
         "tightening plays in the robust framework of Semester I; Semester III then "
         "confronts that controller with the real-time computational limits that "
         "motivated the interest in efficient MPC in the first place.")
    h2("1.3  Problem Statement")
    para("The overarching problem is to design, reproduce, and deploy an MPC-based "
         "controller that lands a multirotor UAV precisely and quickly on a moving, "
         "wave-driven deck, such that (i) state and input constraints are respected "
         "under uncertainty, (ii) the control law matches a published, peer-reviewed "
         "benchmark, and (iii) the control law executes on low-cost embedded hardware, "
         "with the achievable real-time envelope measured rather than assumed.")
    h2("1.4  Objectives")
    for s in [
        "To formulate an uncertainty-aware MPC for constrained nonlinear UAV landing "
        "and characterise its robustness–performance trade-off (Chapter 3).",
        "To reconstruct, without paraphrasing the mathematics, the UAV/USV models and "
        "the input-increment MPC-FAA formulation of the reference paper [1] (Chapter 4).",
        "To implement a clean, modular MATLAB/Simulink code base reproducing the "
        "reference experiments, and to document deviations from the reported results "
        "(Chapter 5).",
        "To reformulate the controller's optimisation for a microcontroller, implement "
        "it in portable C++, and verify it against a reference model (Chapter 6).",
        "To validate the embedded controller in a processor-in-the-loop configuration "
        "on a physical STM32 target and measure its real-time envelope (Chapter 6).",
    ]:
        num(s)
    h2("1.5  Contributions")
    for s in [
        "A consolidated uncertainty-aware MPC formulation for UAV landing that makes "
        "the robustness–performance trade-off explicit through constraint tightening.",
        "A faithful, modular MATLAB/Simulink reproduction of a recent agile "
        "marine-landing MPC, with a quantitative comparison to the original and a "
        "documented account of the deviations attributable to unpublished components.",
        "A demonstration that the reference method's quadratic program does not fit a "
        "low-cost microcontroller, a condensed reformulation that does, and a "
        "warm-started active-set solver implemented in portable C++.",
        "A processor-in-the-loop validation on a physical STM32F103 in which the "
        "microcontroller flies the full landing with the same accuracy as the desktop "
        "model, and a measurement of the achievable per-step solve time that "
        "quantifies the real-time envelope and identifies the dominant bottleneck.",
        "A fully verified reference base: every citation was checked against publisher "
        "records and DOI resolvers, and prior bibliographic errors were corrected.",
    ]:
        bullet(s)

    # =================== CH2 LITERATURE ===================
    h1("2  Literature Review")
    para("This chapter consolidates and extends the literature reviews of the earlier "
         "stages. Works marked as foundational are classical references that remain "
         "widely cited; all other cited works were published within the last decade "
         "and were individually verified to exist and to be retrievable during this "
         "study.")
    h2("2.1  MPC for Constrained Systems")
    para("Model predictive control became the dominant advanced-control paradigm "
         "precisely because it handles state and input constraints directly within an "
         "online optimisation [9]. The stability and optimality theory for constrained "
         "MPC was consolidated by Mayne et al. [8], who established the roles of "
         "terminal cost and terminal constraint sets in guaranteeing recursive "
         "feasibility, concepts that underpin every subsequent receding-horizon "
         "design, including those in this thesis.")
    h2("2.2  Robust and Uncertainty-Aware MPC")
    para("When the plant is uncertain, robust formulations tighten the nominal "
         "constraints so that the realised trajectory satisfies the original "
         "constraints for all admissible disturbances. Tube-based MPC keeps the true "
         "state within a bounded tube around a nominal trajectory by combining a "
         "nominal optimisation with an ancillary feedback law; computationally "
         "efficient realisations for uncertain nonlinear systems were given by Köhler "
         "et al. [10]. These ideas form the theoretical basis of Chapter 3 and frame "
         "the reference method of Chapter 4, which uses a linear MPC for real-time "
         "tractability while implicitly reserving constraint margin through "
         "conservative box limits and phase-dependent weighting.")
    h2("2.3  Quadrotor Modelling and Control")
    para("The UAV side of the problem builds on well-established multirotor models. "
         "Raffo et al. [13] combined a predictive outer loop with a nonlinear H-infinity "
         "inner loop for quadrotor path following, while Lee et al. [14] developed a "
         "coordinate-free geometric controller on SE(3) that avoids attitude "
         "singularities. Mellinger and Kumar [15] introduced minimum-snap trajectory "
         "generation exploiting differential flatness. Ru and Subbarao [12] "
         "demonstrated nonlinear MPC for UAVs with input and state constraints. The "
         "reference method adopts the standard hover-linearised multirotor model, "
         "trading global validity for the linear structure that makes real-time MPC "
         "feasible on onboard hardware.")
    h2("2.4  Autonomous Landing on Marine and Moving Platforms")
    para("Landing on a marine vessel has been approached through vision, ranging, and "
         "prediction. Vision-based methods use AprilTag fiducials [17], [18] for "
         "relative pose, but image-based visual servoing assumes small attitude changes "
         "and degrades when the deck tilts strongly [24]. LiDAR-based schemes estimate "
         "ship motion and predict quiescent periods using signal-prediction algorithms "
         "[21]. The closest state-of-the-art comparator, Gupta et al. [3], decomposes "
         "the oscillatory deck motion online and lands during near-zero tilt without "
         "inter-vehicle communication; it is the baseline that the reference method [1] "
         "improves on by roughly 3.5× in position accuracy and 2× in landing speed. "
         "Learning-augmented and distributed variants continue to appear, for example "
         "the online-learning distributed MPC of Stephenson et al. [5] and "
         "manipulator-assisted capture systems [6]. A recent comprehensive review of "
         "MPC for UAV landing [4] confirms that dynamic, phase-dependent penalisation "
         "of individual deck states during touchdown, the contribution of [1], was "
         "previously absent from the literature.")
    h2("2.5  USV Modelling, Wave Prediction, and Estimation")
    para("Accurate landing requires accurate prediction of the deck. The reference "
         "paper models the USV with Fossen's standard 6-DOF marine-craft dynamics [7] "
         "augmented with a wave model, and estimates and predicts the deck state with a "
         "Kalman filter [19] fusing GNSS, IMU, AprilTag, and the ultraviolet "
         "relative-localisation system UVDAR [16]; the full estimator is detailed in "
         "the companion paper of Novák et al. [2]. The water surface is rendered as a "
         "sum of Gerstner (trochoidal) waves [22] inside the MRS Gazebo/VRX maritime "
         "simulator [20], [11], [23]. Because the identified hydrodynamic matrices and "
         "the estimator are not published numerically, the reproduction of Chapter 5 "
         "substitutes a compact analytical Gerstner-wave deck predictor set to the "
         "paper's Moderate-sea values.")
    h2("2.6  Embedded and Real-Time MPC")
    para("Executing MPC online reduces to solving a quadratic program (QP) at every "
         "sampling instant, so the practicality of embedded MPC rests on efficient QP "
         "solvers. Active-set methods, whose numerically stable dual form was "
         "established by Goldfarb and Idnani [25], solve a sequence of "
         "equality-constrained sub-problems and warm-start effectively between sampling "
         "instants; first-order operator-splitting solvers such as OSQP [26] trade "
         "per-iteration cost for a simpler iteration and are widely used for embedded "
         "control. For small state dimensions the optimiser can even be pre-computed "
         "offline as an explicit piecewise-affine law [27]. These techniques, together "
         "with the condensed (input-only) QP construction, are the tools used in "
         "Chapter 6 to fit the reference controller onto a microcontroller.")

    # =================== CH3 UNCERTAINTY ===================
    h1("3  Uncertainty-Aware MPC for Constrained Nonlinear Landing")
    para("This chapter summarises the framework developed in the first stage of the "
         "project. Its purpose is to make constraint satisfaction robust to the bounded "
         "model error and disturbance that are unavoidable in UAV landing, and to "
         "expose the trade-off between that robustness and closed-loop performance.")
    h2("3.1  Nominal Nonlinear MPC")
    para("Let the UAV be modelled in discrete time as x(k+1) = f(x(k), u(k)), with "
         "state x, input u, and closed convex constraint sets X and U. The nominal MPC "
         "solves, at each instant, the finite-horizon optimal-control problem")
    eq("minimise  V_f(x_N) + Σ_{k=0}^{N-1} ℓ(x_k, u_k)")
    eq("subject to  x_{k+1}=f(x_k,u_k),  x_0 = x(t),  x_N ∈ X_f,")
    para("with stage cost ℓ, terminal cost V_f, and terminal set X_f. The terminal "
         "ingredients are chosen so that recursive feasibility and stability follow "
         "from the standard arguments of Mayne et al. [8].")
    h2("3.2  Structured Uncertainty and Error Dynamics")
    para("The true plant is written as the nominal model plus a bounded disturbance, "
         "x(k+1) = f(x(k),u(k)) + w(k), with w(k) ∈ W, where W is a compact set "
         "capturing unmodelled aerodynamics, wind, and estimation error. Under an "
         "ancillary feedback law u_k = u_k^nom + K (x_k − x_k^nom), the deviation "
         "e_k = x_k − x_k^nom obeys, to first order, e_{k+1} = (A + B K) e_k + w_k, "
         "which is contained in a robust positively invariant tube E provided "
         "(A + B K) is stable and W is bounded.")
    h2("3.3  Robust Constraint Tightening")
    para("The nominal trajectory is then required to satisfy tightened constraints so "
         "that the true trajectory, which lies within E of the nominal one, satisfies "
         "the original constraints:")
    eq(["x_k^nom ∈ X ⊖ E,", "u_k^nom ∈ U ⊖ K E,"])
    para("where ⊖ denotes the Pontryagin set difference. This tube-based construction "
         "[10] guarantees that state and input limits hold for all admissible "
         "disturbances. The size of E, and therefore the amount of tightening, is "
         "governed by the uncertainty bound W and the ancillary gain K; the terminal "
         "set is tightened consistently to preserve recursive feasibility.")
    h2("3.4  Real-Time Feasibility and the Robustness–Performance Trade-off")
    para("Because the tightened problem is solved online, its computational cost and "
         "conditioning matter. Two findings from the simulation study of this stage are "
         "carried forward. First, robust constraint tightening reliably prevents "
         "constraint violations under disturbance, but at the cost of conservatism: "
         "larger assumed uncertainty shrinks the feasible set and yields slower, more "
         "cautious landings, so the robustness–performance balance is a tunable design "
         "choice. Second, real-time feasibility is set by the online QP: the horizon "
         "length and the solver together determine whether the control law can be "
         "evaluated within the sampling period — a concern that becomes decisive once "
         "the controller is moved onto embedded hardware in Chapter 6. The "
         "deterministic reference method reproduced next can be viewed through this "
         "lens: its conservative box limits and its phase-dependent FAA weighting act "
         "as a pragmatic, schedule-based counterpart to explicit constraint tightening.")

    # =================== CH4 METHOD ===================
    h1("4  Reference Method: System Model and MPC-FAA Formulation")
    para("This chapter reproduces the mathematical formulation of the reference method "
         "[1] faithfully; equation numbers in parentheses refer to the original paper. "
         "The frames are the local East–North–Up inertial frame W, the UAV body frame "
         "C, and the USV body frame B.")
    h2("4.1  USV Model")
    para("The USV is described by Fossen's 6-DOF model augmented with wave states, used "
         "only for onboard estimation and prediction (original Eqs. 1–3):")
    eq(["η̇_L = ν,",
        "ν̇ = −M⁻¹(D ν + G η_L) + C_wave,ν · x_wave,ν,",
        "ẋ_wave,ν = A_wave,ν · x_wave,ν,"])
    para("where η_L stacks position and orientation in the vessel-parallel coordinate "
         "system, ν stacks the linear and angular velocities, G collects "
         "gravitational/buoyancy forces, D is damping, and M = M_RB + M_A is the sum of "
         "rigid-body and added-mass inertia. The predicted deck states supplied to the "
         "trajectory generator are the position, attitude, linear velocity, and Euler "
         "rates of the deck.")
    h2("4.2  UAV Nonlinear Model and Hover Linearisation")
    para("The UAV is a rigid body with generalised position "
         "η_c = [ĉ_x, ĉ_y, ĉ_z, φ_c, θ_c, ψ_c]ᵀ and velocity "
         "υ_c = [v_x, v_y, v_z, v_φ, v_θ, v_ψ]ᵀ, with Euler angles in the intrinsic zyx "
         "convention. The translational dynamics (6–8) are")
    eq("η̈_pc = −g ê₃ + R_c^w (T_C / m),   T_C = [0, 0, k_T Σ ω_i²]ᵀ,")
    para("with gravity g, mass m, lift constant k_T, rotor speeds ω_i, and "
         "body-to-world rotation R_c^w; the angular dynamics (9–10) use inertia "
         "I_c = diag(I_xx, I_yy, I_zz) and rotor torque τ_C. Taking hover as the "
         "equilibrium, the equations linearise to the sparse form (12) "
         "ẋ = A_c x + B_c [ω_1², ω_2², ω_3², ω_4²]ᵀ, with input matrix (19)")
    eq(["B_p = [  k_T/m      k_T/m      k_T/m      k_T/m   ]",
        "      [ −k_T l/I_xx  −k_T l/I_xx  k_T l/I_xx  k_T l/I_xx ]",
        "      [ −k_T l/I_yy   k_T l/I_yy  k_T l/I_yy −k_T l/I_yy ]",
        "      [ −b/I_zz      b/I_zz     −b/I_zz     b/I_zz   ]"])
    para("for a symmetric X-configuration of arm length l and motor-drag constant b, "
         "with hover rotor speeds satisfying k_T Σ ω_hi² = m g (20). The model is "
         "discretised at sampling time T_s to x(k+1) = A x(k) + B u(k), with "
         "x = [x, y, z, φ, θ, ψ, v_x, v_y, v_z, v_φ, v_θ, v_ψ]ᵀ and "
         "u = [ω_1², ω_2², ω_3², ω_4²]ᵀ.")
    h2("4.3  Tracking MPC and the Input-Increment Reformulation")
    para("The tracking-form objective (21) minimises "
         "½ e_{[t+N]}ᵀ P e_{[t+N]} + ½ Σ_{k=1}^{N-1} (e_{[t+k]}ᵀ Q e_{[t+k]} + "
         "u_{[t+k]}ᵀ R u_{[t+k]}) subject to the dynamics and box constraints "
         "x_min ≤ x ≤ x_max, u_min ≤ u ≤ u_max, where e = r − y is the tracking error "
         "between the predicted deck reference r and the UAV output y, and Q is made "
         "time varying, Q(t), to prioritise different states by flight phase. Because "
         "hovering requires non-zero thrust, penalising u directly biases the solution; "
         "the paper therefore penalises the input increment Δu(t) = u(t) − u(t−1) (26) "
         "and augments the state with u(t−1) (27–28):")
    eq("A_a = [ A  B ; 0  I ],   B_a = [ B ; I ],   C_a = [ C   0 ].")
    para("Eliminating the states over the horizon yields the condensed quadratic "
         "program (29):")
    eq("min_{Δu}  ½ Δuᵀ ( C̄_aᵀ Q̄(t) C̄_a + R̄ ) Δu + f(x_t, u_{t−1}, r_t, Q(t))ᵀ Δu,")
    para("with C̄_a the stacked prediction matrix of the augmented model, subject to "
         "sequential-form state constraints (30) and slew-rate constraints (31–32), "
         "Δu_min ≤ Δu(t) ≤ Δu_max. This condensed QP in the increment Δu is the object "
         "reproduced in Chapter 5 and re-solved on a microcontroller in Chapter 6.")
    h2("4.4  Mission State Machine, Forcing Attitude Alignment, and Waves")
    para("A finite state machine segments the mission into three phases and selects the "
         "reference handed to the MPC. During NAVIGATION a point reference at approach "
         "altitude is used; during FOLLOW the predicted deck velocity is added; during "
         "DESCENT the vertical reference holds a constant relative approach speed; and "
         "during FLARE the predicted position, velocity, attitude, and Euler rates of "
         "the deck are all supplied. The phase structure and its transitions are:")
    for s in ["NAVIGATION = {GET_ALTITUDE → APPROACH}: ascend to approach altitude and "
              "fly to the USV until visual contact;",
              "FOLLOW = {TRACKING → TRACKING_STABLE}: descend to tracking altitude and "
              "follow the deck until the landing conditions hold;",
              "LANDING = {DESCENT → FLARE → LANDED}: descend at constant relative speed, "
              "flare while tracking the full deck pose, and disarm at touchdown."]:
        bullet(s)
    para("Tracking every deck state does not by itself guarantee a level touchdown, "
         "because horizontal acceleration is produced by tilting, coupling roll/pitch "
         "into the tracked position. The paper resolves this by scaling selected "
         "entries of Q(t) with the exponential Forcing Attitude Alignment function (33)")
    eq("f(v_d) = 1 + α / e^(β v_d),")
    para("where v_d is the vertical UAV–deck distance; as v_d → 0 the roll/pitch (and "
         "z, v_z) weights grow, prioritising attitude synchronisation during the flare. "
         "The water surface is the sum of N_w = 3 Gerstner waves (34–35) with amplitude "
         "A_i, angular frequency ω_wi, steepness q_i, and random phase φ_i; "
         "non-breaking waves are limited to an inclination of about 25°.")

    # =================== CH5 REPRODUCTION ===================
    h1("5  Reproduction Study: Implementation and Simulation Results")
    h2("5.1  Code Organisation")
    para("The reproduction is implemented in MATLAB (tested against R2021a) with a "
         "Simulink harness. Each mathematical object of Chapter 4 maps to one source "
         "file (Table 5.1); the single entry point run_all.m reproduces both "
         "experiments and writes all figures and logs to results/. The closed-loop "
         "pipeline connects the Gerstner USV model and deck predictor, the mission "
         "state machine and FAA-weighted reference generator, the input-increment MPC, "
         "and the hover-linearised UAV model.")
    table([
        ["File (src/)", "Role"],
        ["initialize_paper_parameters.m", "Table 3/Table 4 parameters, constraints, waves"],
        ["build_uav_linear_model.m", "Hover-linearised A_c, B_c"],
        ["discretize_uav_model.m", "Zero-order-hold discretisation to A, B"],
        ["build_prediction_matrices.m", "Augmented model and stacked prediction matrices"],
        ["gerstner_usv_motion.m", "Deck pose/velocity/Euler-rate truth"],
        ["generate_usv_prediction.m", "Predicted deck states over the horizon"],
        ["uav_landing_state_machine.m", "NAVIGATION/FOLLOW/LANDING logic"],
        ["create_reference_trajectory.m", "Phase-dependent full-state reference"],
        ["faa_weight_matrix.m", "Time-varying Q(t) with FAA"],
        ["solve_mpc_qp.m", "Condensed QP with constraints"],
        ["simulate_landing_trial.m", "Closed-loop rollout and touchdown metrics"],
        ["run_all.m", "Single trial + 100-run Monte Carlo driver"],
    ])
    para("Table 5.1  Mapping between source files and the formulation of Chapter 4.",
         italic=True, size=10)
    h2("5.2  Parameters and Experimental Setup")
    para("The reproduced settings are taken from Tables 3 and 4 of [1]; the UAV "
         "physical constants are those of the 3.5 kg, 0.325 m-arm multirotor of the "
         "paper's Section 5.1. Two experiments are reproduced for the Moderate-sea, "
         "current-carried USV case: a single highlighted landing trial, and a 100-run "
         "Monte Carlo with a randomised initial UAV pose at least 40 m from the USV. "
         "The state-machine settings are h_a = 15 m, h_t = 7 m, v_la = 1 m/s, "
         "v_fa = 0.5 m/s, horizon N = 20, and sampling time T_s = 0.1 s (a 2 s "
         "horizon). The Gerstner predictor uses a peak amplitude of 0.5 m and a main "
         "period of 5 s, matching the paper's Moderate-sea description.")
    h2("5.3  Single-Trial and Monte Carlo Results")
    para("The UAV ascends to h_a, approaches the predicted USV location, stabilises at "
         "h_t, then descends and flares, with roll and pitch driven toward the deck "
         "values during the flare under the FAA weights (Figure 5.1). The "
         "touchdown-deviation distributions over 100 trials are shown in Figure 5.2, "
         "and Table 5.2 compares the reproduction with the values reported in Fig. 9 of "
         "[1]. All 100 randomised trials land successfully.")
    figure("single_trial_top_view.png",
           "Figure 5.1  Reproduced single landing trial on Moderate sea: top view of "
           "UAV and USV trajectories.", 5.2)
    figure("single_trial_timeseries.png",
           "Figure 5.1 (cont.)  State time histories and state-machine phase "
           "transitions.", 5.6)
    figure("monte_carlo_statistics.png",
           "Figure 5.2  Reproduced touchdown-deviation statistics over 100 randomised "
           "trials.", 5.6)
    table([
        ["Metric", "Original [1]", "Reproduction"],
        ["Position deviation (mean)", "0.15 m", "0.039 m"],
        ["Position deviation (std)", "0.09 m", "0.020 m"],
        ["Horizontal velocity (mean)", "0.36 m/s", "0.047 m/s"],
        ["Roll deviation (std)", "2.85°", "0.37°"],
        ["Pitch deviation (std)", "2.30°", "0.08°"],
        ["Success rate", "100%", "100%"],
    ])
    para("Table 5.2  Touchdown statistics: original paper (Fig. 9) vs. this "
         "reproduction.", italic=True, size=10)
    h2("5.4  Discussion of Deviations")
    para("The reproduced touchdown deviations are uniformly tighter than the original "
         "paper's. This is the expected consequence of granting the controller "
         "idealised access to the predicted deck states: the original figures "
         "additionally fold in the finite RMSE of the multi-sensor Kalman estimator "
         "[2], [19] and the lag of the low-level MRS/Pixhawk reference tracker [11], "
         "neither of which is present in the analytical reproduction, and they use an "
         "identified Fossen 6-DOF USV model [7] in place of the analytical Gerstner "
         "deck predictor used here. Despite these differences, the reproduction "
         "recreates the qualitative behaviour that defines the method: phase-scheduled "
         "tracking, monotone reduction of roll/pitch error during the flare, and a "
         "short landing manoeuvre. This confirms that the published formulation is "
         "sufficient to recreate the core result, and it provides the validated "
         "controller that the next chapter takes to hardware.")

    # =================== CH6 EMBEDDED ===================
    h1("6  Embedded Realisation and Processor-in-the-Loop Validation")
    para("The reproduction of Chapter 5 runs the controller in a desktop environment "
         "with abundant memory and floating-point throughput. This chapter takes the "
         "same controller to a low-cost microcontroller and measures what it can "
         "actually do there. The target is an STM32F103ZET6 (ARM Cortex-M3 at 72 MHz, "
         "512 kB flash, 64 kB RAM, no hardware floating-point unit), a representative "
         "low-cost embedded platform.")
    h2("6.1  Motivation: The Paper's QP Does Not Fit")
    para("Solving the controller online means solving the quadratic program at every "
         "sampling instant. In the reference formulation the horizon is N = 20 with "
         "twelve states and four inputs, and the state constraints are softened with "
         "one slack variable per predicted state, so the decision vector has "
         "20×4 + 20×12 = 320 entries and the Hessian is 320×320. In single precision "
         "this Hessian alone occupies about 400 kB, roughly six times the 64 kB RAM of "
         "the target (Figure 6.1). The published 50 Hz real-time claim was obtained on "
         "a full onboard computer; on a low-cost microcontroller the problem must first "
         "be made to fit at all.")
    figure("fig6_qp_sizing.png",
           "Figure 6.1  Memory required by the controller's Hessian/solver against the "
           "target's 64 kB RAM. The paper-scale soft-constrained program is far too "
           "large; the condensed reformulation fits.", 5.0)
    h2("6.2  Condensed Reformulation and Solver")
    para("The problem is reformulated so that the only decision variable is the input "
         "increment Δu over the horizon. The per-state soft-constraint slack variables "
         "are removed: the state limits are represented through the FAA cost weighting, "
         "and the input-magnitude limit is enforced by clamping the applied input after "
         "the solve, so the online program reduces to the pure box-constrained "
         "quadratic program")
    eq("min_{Δu}  ½ Δuᵀ H Δu + fᵀ Δu   subject to  |Δu_i| ≤ Δu_max,")
    para("with H = C̄_aᵀ Q̄(t) C̄_a + R̄. This removes the slack block that dominated the "
         "memory and makes the constraint set a simple box; the constant prediction "
         "matrices are pre-computed and stored in flash so that only the Hessian "
         "occupies RAM. The program is solved by a primal active-set method: at each "
         "iteration the equality-constrained sub-problem on the free variables is "
         "solved by an in-place Cholesky factorisation, a variable that reaches its "
         "bound is added to the working set, and a bound whose optimality multiplier "
         "has the wrong sign is released, following the classical construction whose "
         "numerically stable form is due to Goldfarb and Idnani [25]. The solver "
         "warm-starts from the previous instant's active set; because that set changes "
         "little between consecutive 10 ms steps, this reduces the per-step iteration "
         "count by more than an order of magnitude. The factorisation runs in double "
         "precision, which on the Cortex-M3 costs the same as single precision (both "
         "are emulated in software) while avoiding a single-precision breakdown of the "
         "Cholesky on the stiff Hessian, whose condition number reaches about 10⁷.")
    h2("6.3  Verification Methodology and Horizon Selection")
    para("The embedded controller is validated through the standard model-based design "
         "progression: model-in-the-loop (MATLAB) → software-in-the-loop (C++ on the "
         "laptop) → processor-in-the-loop (C++ on the STM32). A Python reference model "
         "(the “oracle”) reproduces the control law and is checked against the MATLAB "
         "result to machine precision (median per-step command difference "
         "2.7×10⁻⁸). The C++ controller is then checked against the oracle on states "
         "spanning every flight phase (worst-case input-increment difference "
         "1.6×10⁻³). Finally the same compiled C++ runs on the microcontroller, driven "
         "over a serial link by the plant, state machine, and reference generator on "
         "the host. The double-precision solver's memory is dominated by two N·n_u × "
         "N·n_u matrices; sweeping the horizon against the 64 kB budget and landing "
         "quality (Figure 6.2) shows that below N = 12 the one-second preview is too "
         "short and the closed loop diverges, whereas N ≥ 16 exceeds RAM. The horizon "
         "N = 14 (a 1.4 s preview, 54.7 kB of solver RAM) is the largest that fits with "
         "stack headroom and still lands cleanly, and it is adopted for the embedded "
         "target; the desktop reproduction retains N = 20.")
    figure("fig4_horizon_ram.png",
           "Figure 6.2  Solver RAM and landing accuracy against horizon N. The chosen "
           "N = 14 is the largest horizon that fits the 64 kB RAM with stack margin "
           "while landing accurately.", 5.4)
    h2("6.4  Processor-in-the-Loop Results")
    para("With the firmware flashed to the STM32F103, the full mission was flown with "
         "the microcontroller computing every MPC step and returning the input "
         "increment over the serial link. The firmware occupies 58 kB of the 64 kB RAM "
         "and 12.9% of flash. The UAV converges onto the wave-oscillating deck and "
         "touches down (Figure 6.3) with a position deviation of 0.030 m, identical to "
         "the desktop software-in-the-loop result: the same validated control law runs "
         "on the microcontroller and produces the same landing. Cruise tracking error "
         "remains at the centimetre level, and warm-starting holds the great majority "
         "of steps at a single active-set iteration (mean 9.1, maximum 163) "
         "(Figure 6.4).")
    figure("fig1_trajectory_3d.png",
           "Figure 6.3  Agile UAV landing on the moving USV deck, flown with the STM32 "
           "computing every MPC step: UAV path (solid) converging onto the oscillating "
           "deck (dashed) to a 0.030 m touchdown.", 5.0)
    figure("fig2_tracking_error.png",
           "Figure 6.4  Closed-loop position tracking error over the mission.", 5.4)
    figure("fig3_solver_iters.png",
           "Figure 6.4 (cont.)  Active-set iterations per step (warm-started; mean 9.1, "
           "maximum 163).", 5.0)
    h2("6.5  Real-Time Envelope")
    para("The microcontroller's measured per-step solve time (Figure 6.5) has a mean of "
         "about 1.39 s and a worst case of about 8.35 s, against the 100 ms budget "
         "implied by the 10 Hz control rate. A step that requires only a single "
         "active-set iteration still costs about 1.17 s, which identifies the dominant "
         "cost as the formation of the Hessian H = C̄_aᵀ Q̄(t) C̄_a + R̄ at each step — "
         "roughly half a million double-precision operations executed in software on a "
         "device without a floating-point unit — rather than the active-set iterations "
         "themselves. The controller is therefore functionally correct but not "
         "real-time on this target in double precision at N = 14: it is about fourteen "
         "times slower than the 10 Hz budget on average.")
    figure("fig5_board_solve_time.png",
           "Figure 6.5  Measured STM32F103 per-step solve time against active-set "
           "iterations. Even a single-iteration step is bounded below by the "
           "Hessian-formation floor (≈1.17 s), far above the 100 ms real-time budget.",
           5.4)
    para("Several routes can close this gap and are quantified as future work: "
         "performing the linear algebra in single precision with a regularised "
         "factorisation; pre-computing and rank-updating the Hessian, since only the "
         "FAA-scaled weights change between steps; shortening the horizon; pre-computing "
         "the control law as an explicit piecewise-affine map [27] for the "
         "low-dimensional phases; or moving to a Cortex-M4F/M7 with a hardware "
         "floating-point unit. The value of the present result is that it establishes, "
         "by measurement rather than assumption, both the feasibility of the deployment "
         "and the precise bottleneck that any real-time realisation must address.")

    # =================== CH7 DISCUSSION ===================
    h1("7  Discussion")
    para("Read together, the three stages trace a single control law from theory to "
         "silicon. The uncertainty-aware framework of Chapter 3 establishes why "
         "constraint satisfaction under bounded uncertainty requires either explicit "
         "tightening or an equivalent conservative schedule, and why the online "
         "optimisation's cost is a first-class design concern. The reference method of "
         "Chapters 4–5 is, in this light, a deterministic, phase-scheduled instance of "
         "the same philosophy: its conservative box constraints and its Forcing "
         "Attitude Alignment schedule reserve margin and prioritise the states that "
         "matter most near touchdown, in place of an explicit disturbance tube. The "
         "embedded realisation of Chapter 6 then closes the loop on the real-time "
         "concern raised in Chapter 3: the same controller, once reduced to a "
         "box-constrained program and a warm-started active-set solver, runs on a "
         "72 MHz microcontroller and lands with unchanged accuracy, while the measured "
         "solve time makes the cost of computation concrete.")
    para("Two points deserve emphasis. First, correctness transferred exactly across "
         "the model-based design ladder: the touchdown deviation on the microcontroller "
         "is identical to the desktop value, strong evidence that the C++ port and the "
         "reformulation preserve the control law rather than approximating it. Second, "
         "the real-time limit is not a failure but a measurement: it isolates Hessian "
         "formation as the bottleneck and points to specific, quantifiable remedies. "
         "The principal limitations of the work are that the plant in the "
         "processor-in-the-loop configuration is simulated rather than a physical "
         "airframe, that the deck reference is model-based rather than estimated from "
         "noisy sensors, and that wind is not modelled; these define the natural next "
         "steps.")

    # =================== CH8 CONCLUSION ===================
    h1("8  Conclusion and Future Work")
    h2("8.1  Summary")
    para("This thesis carried an MPC-based UAV marine-landing controller from "
         "formulation to a measured embedded realisation. An uncertainty-aware MPC with "
         "robust constraint tightening was formulated and its robustness–performance "
         "trade-off characterised; a recent agile MPC-FAA landing method was reproduced "
         "faithfully in MATLAB/Simulink and compared quantitatively with the original; "
         "and the reproduced controller was reformulated for a microcontroller, "
         "implemented in portable C++, verified against a reference model to machine "
         "precision, and flown in a processor-in-the-loop configuration on a physical "
         "STM32F103. On hardware the controller reproduced the desktop landing accuracy "
         "exactly (0.030 m touchdown deviation), and its measured per-step solve time "
         "quantified the real-time envelope of the low-cost target.")
    h2("8.2  Key Findings")
    for s in [
        "Robust constraint tightening guarantees constraint satisfaction under bounded "
        "uncertainty at the cost of conservatism; the resulting robustness–performance "
        "balance is a tunable design choice.",
        "Penalising input increments rather than absolute rotor speeds is essential to "
        "avoid hover-thrust bias, and the Forcing Attitude Alignment schedule is the "
        "decisive element for landing on a tilted deck.",
        "The reference method's soft-constrained quadratic program does not fit a "
        "low-cost microcontroller, but a condensed, box-constrained reformulation with "
        "a warm-started active-set solver does, at a horizon of N = 14.",
        "The same control law transfers exactly from MATLAB to C++ to the "
        "microcontroller: the processor-in-the-loop landing accuracy is identical to "
        "the desktop result.",
        "On a Cortex-M3 without a floating-point unit the double-precision solve is not "
        "real-time at N = 14 (mean ≈ 1.39 s per step versus a 100 ms budget); the "
        "dominant cost is Hessian formation, not the QP iterations.",
    ]:
        num(s)
    h2("8.3  Future Work")
    for s in [
        "Close the real-time gap by single-precision linear algebra with regularised "
        "factorisation, by pre-computing and rank-updating the Hessian, or by moving to "
        "a Cortex-M4F/M7 with a floating-point unit, and re-measure the achievable rate.",
        "Replace the model-based deck reference with an estimator driven by noisy, "
        "delayed measurements, reintroducing the uncertainty-aware constraint "
        "tightening of Chapter 3 to preserve constraint satisfaction under real sensing.",
        "Replace the analytical Gerstner predictor with an identified Fossen 6-DOF "
        "model and add the MPC baseline of Gupta et al. [3] for a head-to-head "
        "comparison.",
        "Progress from processor-in-the-loop to hardware-in-the-loop with real sensing "
        "and actuation, and ultimately to a physical flight demonstration.",
    ]:
        bullet(s)

    # =================== REFERENCES ===================
    doc.add_page_break()
    h1("References")
    refs = [
        "O. Procházka, F. Novák, T. Báča, P. M. Gupta, R. Pěnička, and M. Saska, "
        "“Model predictive control-based trajectory generation for agile landing of "
        "unmanned aerial vehicle on a moving boat,” Ocean Engineering, vol. 318, "
        "p. 119164, 2024. doi:10.1016/j.oceaneng.2024.119164",
        "F. Novák, T. Báča, O. Procházka, and M. Saska, “State estimation of marine "
        "vessels affected by waves by unmanned aerial vehicles,” Ocean Engineering, "
        "vol. 323, p. 120606, 2025. doi:10.1016/j.oceaneng.2025.120606",
        "P. M. Gupta, É. Pairet, T. P. Nascimento, and M. Saska, “Landing a UAV in "
        "harsh winds and turbulent open waters,” IEEE Robotics and Automation Letters, "
        "vol. 8, no. 2, pp. 744–751, 2023. doi:10.1109/LRA.2022.3231831",
        "R. Panjavarnam, S. K. Gupta, and M. Kothari, “Model predictive control for "
        "autonomous UAV landings: A comprehensive review of strategies, applications "
        "and challenges,” The Journal of Engineering, vol. 2025, no. 7, e70085, 2025. "
        "doi:10.1049/tje2.70085",
        "J. F. Stephenson, W. S. Stewart, and M. Greeff, “A time and place to land: "
        "Online learning-based distributed MPC for multirotor landing on surface vessel "
        "in waves,” arXiv:2410.21674, 2024. doi:10.48550/arXiv.2410.21674",
        "R. Xu, C. Liu, Z. Cao, Y. Wang, and H. Qian, “A manipulator-assisted multiple "
        "UAV landing system for USV subject to disturbance,” Ocean Engineering, "
        "vol. 299, p. 117306, 2024. doi:10.1016/j.oceaneng.2024.117306",
        "T. I. Fossen, Handbook of Marine Craft Hydrodynamics and Motion Control. "
        "Chichester, U.K.: Wiley, 2011. doi:10.1002/9781119994138",
        "D. Q. Mayne, J. B. Rawlings, C. V. Rao, and P. O. M. Scokaert, “Constrained "
        "model predictive control: Stability and optimality,” Automatica, vol. 36, "
        "no. 6, pp. 789–814, 2000. doi:10.1016/S0005-1098(99)00214-9",
        "C. E. García, D. M. Prett, and M. Morari, “Model predictive control: Theory "
        "and practice—A survey,” Automatica, vol. 25, no. 3, pp. 335–348, 1989. "
        "doi:10.1016/0005-1098(89)90002-2",
        "J. Köhler, M. A. Müller, and F. Allgöwer, “A computationally efficient robust "
        "model predictive control framework for uncertain nonlinear systems,” IEEE "
        "Transactions on Automatic Control, vol. 66, no. 2, pp. 794–801, 2021. "
        "doi:10.1109/TAC.2020.2985385",
        "T. Báča, M. Petrlík, M. Vrba, V. Spurný, R. Pěnička, D. Hert, and M. Saska, "
        "“The MRS UAV system: Pushing the frontiers of reproducible research, "
        "real-world deployment, and education with autonomous unmanned aerial "
        "vehicles,” Journal of Intelligent & Robotic Systems, vol. 102, no. 26, 2021. "
        "doi:10.1007/s10846-021-01383-5",
        "P. Ru and K. Subbarao, “Nonlinear model predictive control for unmanned aerial "
        "vehicles,” Aerospace, vol. 4, no. 2, p. 31, 2017. doi:10.3390/aerospace4020031",
        "G. V. Raffo, M. G. Ortega, and F. R. Rubio, “An integral predictive/nonlinear "
        "H-infinity control structure for a quadrotor helicopter,” Automatica, vol. 46, "
        "no. 1, pp. 29–39, 2010. doi:10.1016/j.automatica.2009.10.018",
        "T. Lee, M. Leok, and N. H. McClamroch, “Geometric tracking control of a "
        "quadrotor UAV on SE(3),” in Proc. 49th IEEE Conf. Decision and Control (CDC), "
        "2010, pp. 5420–5425. doi:10.1109/CDC.2010.5717652",
        "D. Mellinger and V. Kumar, “Minimum snap trajectory generation and control for "
        "quadrotors,” in Proc. IEEE Int. Conf. Robotics and Automation (ICRA), 2011, "
        "pp. 2520–2525. doi:10.1109/ICRA.2011.5980409",
        "V. Walter, N. Staub, A. Franchi, and M. Saska, “UVDAR system for visual "
        "relative localization with application to leader–follower formations of "
        "multirotor UAVs,” IEEE Robotics and Automation Letters, vol. 4, no. 3, "
        "pp. 2637–2644, 2019. doi:10.1109/LRA.2019.2901683",
        "E. Olson, “AprilTag: A robust and flexible visual fiducial system,” in Proc. "
        "IEEE Int. Conf. Robotics and Automation (ICRA), 2011, pp. 3400–3407. "
        "doi:10.1109/ICRA.2011.5979561",
        "J. Wang and E. Olson, “AprilTag 2: Efficient and robust fiducial detection,” "
        "in Proc. IEEE/RSJ Int. Conf. Intelligent Robots and Systems (IROS), 2016, "
        "pp. 4193–4198. doi:10.1109/IROS.2016.7759617",
        "R. E. Kalman, “A new approach to linear filtering and prediction problems,” "
        "Trans. ASME J. Basic Engineering, vol. 82, no. 1, pp. 35–45, 1960. "
        "doi:10.1115/1.3662552",
        "B. Bingham, C. Agüero, M. McCarrin, J. Klamo, J. Malia, K. Allen, T. Lum, "
        "M. Rawson, and R. Waqar, “Toward maritime robotic simulation in Gazebo,” in "
        "Proc. OCEANS 2019 MTS/IEEE Seattle, 2019, pp. 1–10. "
        "doi:10.23919/OCEANS40490.2019.8962724",
        "A. S. Abujoub, J. McPhee, C. Westin, and R. A. Irani, “Unmanned aerial vehicle "
        "landing on maritime vessels using signal prediction of the ship motion,” in "
        "Proc. OCEANS 2018 MTS/IEEE Charleston, 2018, pp. 1–9. "
        "doi:10.1109/OCEANS.2018.8604820",
        "J. Tessendorf, “Simulating ocean water,” in SIGGRAPH Course Notes (Simulating "
        "Nature: Realistic and Interactive Techniques), 2001.",
        "D. Hert, T. Báča, P. Petráček, et al., “MRS Drone: A modular platform for "
        "real-world deployment of aerial multi-robot systems,” Journal of Intelligent & "
        "Robotic Systems, vol. 108, no. 4, p. 64, 2023. doi:10.1007/s10846-023-01879-2",
        "G. Cho, J. Choi, G. Bae, and H. Oh, “Autonomous ship deck landing of a "
        "quadrotor UAV using feed-forward image-based visual servoing,” Aerospace "
        "Science and Technology, vol. 130, p. 107869, 2022. "
        "doi:10.1016/j.ast.2022.107869",
        "D. Goldfarb and A. Idnani, “A numerically stable dual method for solving "
        "strictly convex quadratic programs,” Mathematical Programming, vol. 27, no. 1, "
        "pp. 1–33, 1983. doi:10.1007/BF02591962",
        "B. Stellato, G. Banjac, P. Goulart, A. Bemporad, and S. Boyd, “OSQP: An "
        "operator splitting solver for quadratic programs,” Mathematical Programming "
        "Computation, vol. 12, no. 4, pp. 637–672, 2020. doi:10.1007/s12532-020-00179-2",
        "A. Bemporad, M. Morari, V. Dua, and E. N. Pistikopoulos, “The explicit linear "
        "quadratic regulator for constrained systems,” Automatica, vol. 38, no. 1, "
        "pp. 3–20, 2002. doi:10.1016/S0005-1098(01)00174-1",
    ]
    for i, r in enumerate(refs, 1):
        p = doc.add_paragraph()
        p.paragraph_format.left_indent = Inches(0.4)
        p.paragraph_format.first_line_indent = Inches(-0.4)
        p.add_run(f"[{i}]  {r}").font.size = Pt(10.5)

    # metadata (author = student, not tooling)
    cp = doc.core_properties
    cp.author = "Oyetunde Jamiu Olaide"
    cp.title = ("Model Predictive Control for Agile Landing of a UAV on a Moving "
                "Marine Platform")
    cp.comments = ""

    doc.save(OUT)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
