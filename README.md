# Model Predictive Control for UAV Landing on a Moving Marine Platform

Research internship, ITMO University, Faculty of Control Systems and Robotics
(Master's in Robotics and Artificial Intelligence).
Author: Oyetunde Jamiu Olaide (ID 520194). Supervisor: Prof. Sergey M. Vlasov.

The work is one line of enquiry carried over three semesters: robust MPC theory,
a faithful reproduction of a published landing controller, and its realisation
on a low-cost microcontroller.

| Folder | Content |
|---|---|
| `Semester I/` | Uncertainty-aware MPC for constrained nonlinear UAV landing: report, LaTeX source, and the preparatory MuJoCo assignment. |
| `Semester II/` | MATLAB/Simulink reproduction of Prochazka et al. (2024), the MPC with Forcing Attitude Alignment. Sources, results, report, notes. See `Semester II/README.md`. |
| `Semester III/` | Embedded C++ implementation on an STM32F103, processor-in-the-loop validation, real-time analysis, and the cumulative thesis. See `Semester III/README.md`. |
| `Literature/` | Reference books and papers. Kept on the local disk only (not tracked by git). |

Semester III reads the Semester II result file `Semester II/results/single_trial_result.mat`
as its MATLAB reference, so the two folders are expected to sit side by side.

Reference paper: O. Prochazka, F. Novak, T. Baca, P. M. Gupta, R. Penicka and
M. Saska, "Model predictive control-based trajectory generation for agile landing
of an unmanned aerial vehicle on a moving boat," Ocean Engineering, vol. 313,
p. 119164, 2024. doi: 10.1016/j.oceaneng.2024.119164
