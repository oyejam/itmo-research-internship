"""
make_references.py - writes references.tex from the entries below, in the order of first citation.

The Word converter numbers the references by first citation, LaTeX by the order of the bibitems, so the list has to be
in citation order for the two files to agree. Every entry was checked against the publisher record (Crossref) or the
arXiv listing (title, authors, year, venue, pages) on 2026-12-06; see report/REFERENCE_CHECK.md.

Usage: python report/make_references.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DOI = r"\href{https://doi.org/%s}{https://doi.org/%s}"
ARX = r"\href{https://arxiv.org/abs/%s}{https://arxiv.org/abs/%s}"


def doi(d):
    return DOI % (d, d)


def arx(i):
    return ARX % (i, i)


ENTRIES = {
    "prochazka2024": r"O. Proch\'azka, F. Nov\'ak, T. B\'a\v{c}a, P. M. Gupta, R. P\v{e}ni\v{c}ka, and M. Saska, ``Model predictive control-based trajectory generation for agile landing of unmanned aerial vehicle on a moving boat,'' \emph{Ocean Engineering}, vol.~313, p.~119164, 2024. " + doi("10.1016/j.oceaneng.2024.119164"),
    "gupta2023": r"P. M. Gupta, \'E. Pairet, T. P. Nascimento, and M. Saska, ``Landing a UAV in harsh winds and turbulent open waters,'' \emph{IEEE Robotics and Automation Letters}, vol.~8, no.~2, pp.~744-751, 2023. " + doi("10.1109/LRA.2022.3231831"),
    "stephenson2024": r"J. F. Stephenson, W. S. Stewart, and M. Greeff, ``A time and place to land: Online learning-based distributed MPC for multirotor landing on surface vessel in waves,'' in \emph{Proc. Int. Conf. Unmanned Aircraft Systems (ICUAS)}, 2025, pp.~193-199. " + doi("10.1109/ICUAS65942.2025.11007817"),
    "garcia1989": r"C. E. Garc\'ia, D. M. Prett, and M. Morari, ``Model predictive control: Theory and practice: a survey,'' \emph{Automatica}, vol.~25, no.~3, pp.~335-348, 1989. " + doi("10.1016/0005-1098(89)90002-2"),
    "mayne2000": r"D. Q. Mayne, J. B. Rawlings, C. V. Rao, and P. O. M. Scokaert, ``Constrained model predictive control: Stability and optimality,'' \emph{Automatica}, vol.~36, no.~6, pp.~789-814, 2000. " + doi("10.1016/S0005-1098(99)00214-9"),
    "novak2025": r"F. Nov\'ak, T. B\'a\v{c}a, O. Proch\'azka, and M. Saska, ``State estimation of marine vessels affected by waves by unmanned aerial vehicles,'' \emph{Ocean Engineering}, vol.~323, p.~120606, 2025. " + doi("10.1016/j.oceaneng.2025.120606"),
    "novak2024": r"F. Nov\'ak, T. B\'a\v{c}a, O. Proch\'azka, and M. Saska, ``Towards UAV-USV collaboration in harsh maritime conditions including large waves,'' arXiv:2408.10163, 2024. " + arx("2408.10163"),
    "panjavarnam2025": r"K. Panjavarnam, Z. H. Ismail, C. H. H. Tang, K. Sekiguchi, and G. G. Casas, ``Model predictive control for autonomous UAV landings: A comprehensive review of strategies, applications and challenges,'' \emph{The Journal of Engineering}, vol.~2025, no.~1, art. e70085, 2025. " + doi("10.1049/tje2.70085"),
    "li2026": r"K. Li, X. Zhou, D. Zhang, and X. Li, ``Prediction-informed landing window planning for UAV landing on USV in high sea states,'' arXiv:2610.13190, 2026. " + arx("2610.13190"),
    "prachand2026": r"C. Prachand, R. Shankar, Abhishek, S. R. Sahoo, and K. S. Venkatesh, ``Autonomous UAV landing on a heaving platform using gated recurrent unit prediction and control-barrier-constrained optimization,'' arXiv:2611.39076, 2026. " + arx("2611.39076"),
    "schitz2026": r"P. Schitz, P. Mercorelli, and J. C. Dauer, ``Robust helicopter ship deck landing with guaranteed timing using shrinking-horizon model predictive control,'' arXiv:2602.22714, 2026. " + arx("2602.22714"),
    "stephenson2026": r"J. Stephenson and M. Greeff, ``Impact-aware model predictive control for UAV landing on a heaving platform,'' arXiv:2604.21078, 2026. " + arx("2604.21078"),
    "wavelander2026": r"C.-K. Li \emph{et al.}, ``WaveLander: A generalizable hierarchical control framework for UAV landing on wave-disturbed platforms via reinforcement learning,'' arXiv:2607.01281, 2026. " + arx("2607.01281"),
    "depaula2026": r"L. G. L. de Paula, J. M. Castiblanco Quintero, H.-S. Shin, and A. Tsourdos, ``Visual servoing model predictive control for autonomous shipboard rotorcraft landing in high sea states,'' \emph{Journal of Guidance, Control, and Dynamics}, vol.~49, no.~6, pp.~1617-1629, 2026. " + doi("10.2514/1.G009512"),
    "depaula2027": r"L. G. L. de Paula, H.-S. Shin, and A. Tsourdos, ``Uncertainty-aware visual servoing predictive control for small quadcopter landing on moving decks,'' \emph{Aerospace Science and Technology}, vol.~180, art. 114094, 2027. " + doi("10.1016/j.ast.2026.114094"),
    "hendrick2024": r"C. M. Hendrick and J. F. Horn, ``Scalable guidance and control laws for model-scale analysis of autonomous ship landing systems,'' \emph{CEAS Aeronautical Journal}, vol.~15, no.~3, pp.~583-602, 2024. " + doi("10.1007/s13272-023-00704-8"),
    "abdelkhalek2026": r"M. Abdelkhalek and I. Bayezit, ``Cooperative-platform relative navigation and predictive-terminal guidance for shipboard UAV landing in GPS-denied environments,'' \emph{IEEE Transactions on Control Systems Technology}, vol.~34, no.~6, pp.~3286-3301, 2026. " + doi("10.1109/TCST.2026.3738857"),
    "qin2026": r"B. Qin, M. Ye, and D. Wan, ``Real-time interval forecasting of ship motion responses using conformalized quantile regression,'' in \emph{Proc. 36th International Ocean and Polar Engineering Conf. (ISOPE)}, 2026, pp.~1356-1362. \href{https://dcwan.sjtu.edu.cn/userfiles/294-2026-DCW-024.pdf}{https://dcwan.sjtu.edu.cn/userfiles/294-2026-DCW-024.pdf}",
    "tamuly2026": r"P. Tamuly, J. Del Ser, H. Fathnejat, and V. Nava, ``Adaptive conformalized RNN ensembles for uncertainty-aware motion prediction of floating offshore wind turbines in stochastic marine environments,'' \emph{Results in Engineering}, vol.~32, art. 114034, 2026. " + doi("10.1016/j.rineng.2026.114034"),
    "kohler2021": r"J. K\"ohler, M. A. M\"uller, and F. Allg\"ower, ``A computationally efficient robust model predictive control framework for uncertain nonlinear systems,'' \emph{IEEE Transactions on Automatic Control}, vol.~66, no.~2, pp.~794-801, 2021. " + doi("10.1109/TAC.2020.2985385"),
    "vovk2005": r"V. Vovk, A. Gammerman, and G. Shafer, \emph{Algorithmic Learning in a Random World}. New York, NY, USA: Springer, 2005. " + doi("10.1007/b106715"),
    "angelopoulos2023": r"A. N. Angelopoulos and S. Bates, ``Conformal prediction: A gentle introduction,'' \emph{Foundations and Trends in Machine Learning}, vol.~16, no.~4, pp.~494-591, 2023. " + doi("10.1561/2200000101"),
    "gibbs2021": r"I. Gibbs and E. Cand\`es, ``Adaptive conformal inference under distribution shift,'' in \emph{Advances in Neural Information Processing Systems}, vol.~34, 2021, arXiv:2106.00170. " + arx("2106.00170"),
    "zaffran2022": r"M. Zaffran, A. Dieuleveut, O. F\'eron, Y. Goude, and J. Josse, ``Adaptive conformal predictions for time series,'' arXiv:2202.07282, 2022. " + arx("2202.07282"),
    "barber2023": r"R. F. Barber, E. J. Cand\`es, A. Ramdas, and R. J. Tibshirani, ``Conformal prediction beyond exchangeability,'' \emph{The Annals of Statistics}, vol.~51, no.~2, pp.~816-845, 2023. " + doi("10.1214/23-AOS2276"),
    "dixit2022": r"A. Dixit, L. Lindemann, S. X. Wei, M. Cleaveland, G. J. Pappas, and J. W. Burdick, ``Adaptive conformal prediction for motion planning among dynamic agents,'' in \emph{Proc. 5th Annu. Learning for Dynamics and Control Conf.}, PMLR vol.~211, 2023, pp.~300-314. " + arx("2212.00278"),
    "zhou2024": r"H. Zhou, Y. Zhang, and W. Luo, ``Safety-critical control with uncertainty quantification using adaptive conformal prediction,'' arXiv:2407.03569, 2024. " + arx("2407.03569"),
    "cherenson2026": r"D. M. Cherenson and D. Panagou, ``Staggered integral online conformal prediction for safe dynamics adaptation with multi-step coverage guarantees,'' arXiv:2604.06058, 2026. " + arx("2604.06058"),
    "eom2026": r"J. Eom and T. Ersal, ``Distribution-free risk-aware planning and control under uncertainty using conformal spectral risk control,'' arXiv:2606.04185, 2026. " + arx("2606.04185"),
    "huriot2026": r"S. Huriot, I. Tabbara, and H. Sibai, ``Safe control using learned safety filters and adaptive conformal inference,'' arXiv:2604.18482, 2026. " + arx("2604.18482"),
    "hasselmann1973": r"K. Hasselmann \emph{et al.}, ``Measurements of wind-wave growth and swell decay during the Joint North Sea Wave Project (JONSWAP),'' \emph{Deutsche Hydrographische Zeitschrift, Reihe A}, vol.~8, no.~12, 1973.",
    "mitsuyasu1975": r"H. Mitsuyasu \emph{et al.}, ``Observations of the directional spectrum of ocean waves using a cloverleaf buoy,'' \emph{Journal of Physical Oceanography}, vol.~5, no.~4, pp.~750-760, 1975. " + doi("10.1175/1520-0485(1975)005<0750:OOTDSO>2.0.CO;2"),
    "fossen2011": r"T. I. Fossen, \emph{Handbook of Marine Craft Hydrodynamics and Motion Control}. Chichester, U.K.: Wiley, 2011. " + doi("10.1002/9781119994138"),
    "lee2010": r"T. Lee, M. Leok, and N. H. McClamroch, ``Geometric tracking control of a quadrotor UAV on SE(3),'' in \emph{Proc. 49th IEEE Conf. Decision and Control (CDC)}, 2010, pp.~5420-5425. " + doi("10.1109/CDC.2010.5717652"),
    "arnstrom2022": r"D. Arnstr\"om, A. Bemporad, and D. Axehill, ``A dual active-set solver for embedded quadratic programming using recursive LDL$^{\top}$ updates,'' \emph{IEEE Transactions on Automatic Control}, vol.~67, no.~8, pp.~4362-4369, 2022. " + doi("10.1109/TAC.2022.3176430"),
    "clopper1934": r"C. J. Clopper and E. S. Pearson, ``The use of confidence or fiducial limits illustrated in the case of the binomial,'' \emph{Biometrika}, vol.~26, no.~4, pp.~404-413, 1934. " + doi("10.1093/biomet/26.4.404"),
    "efron1979": r"B. Efron, ``Bootstrap methods: Another look at the jackknife,'' \emph{The Annals of Statistics}, vol.~7, no.~1, pp.~1-26, 1979. " + doi("10.1214/aos/1176344552"),
    "mcnemar1947": r"Q. McNemar, ``Note on the sampling error of the difference between correlated proportions or percentages,'' \emph{Psychometrika}, vol.~12, no.~2, pp.~153-157, 1947. " + doi("10.1007/BF02295996"),
    "wilcoxon1945": r"F. Wilcoxon, ``Individual comparisons by ranking methods,'' \emph{Biometrics Bulletin}, vol.~1, no.~6, pp.~80-83, 1945. " + doi("10.2307/3001968"),
    "rockafellar2000": r"R. T. Rockafellar and S. Uryasev, ``Optimization of conditional value-at-risk,'' \emph{The Journal of Risk}, vol.~2, no.~3, pp.~21-41, 2000. " + doi("10.21314/JOR.2000.038"),
    "box2008": r"G. E. P. Box, G. M. Jenkins, and G. C. Reinsel, \emph{Time Series Analysis: Forecasting and Control}, 4th ed. Hoboken, NJ, USA: Wiley, 2008.",
}


def main():
    order = []
    names = ["abstract", "ch1", "ch2", "ch3", "ch4", "ch5", "ch5a", "ch5b", "ch5c", "ch5d", "ch6"]
    # citations are read in the order of the document: abstract, then the chapters (ch5 includes ch5a to ch5d in this order)
    for n in names:
        path = os.path.join(HERE, n + ".tex")
        if not os.path.exists(path):
            continue
        text = re.sub(r"(?<!\\)%[^\n]*", "", open(path, encoding="utf-8").read())
        for m in re.finditer(r"\\cite\{([^}]*)\}", text):
            for key in m.group(1).split(","):
                key = key.strip()
                if key not in order:
                    order.append(key)
    missing = [k for k in order if k not in ENTRIES]
    if missing:
        sys.exit("cited but not in ENTRIES: %s" % missing)
    unused = [k for k in ENTRIES if k not in order]
    lines = ["\\begin{thebibliography}{99}", "\\addcontentsline{toc}{chapter}{References}", ""]
    for k in order:
        lines += ["\\bibitem{%s} %s" % (k, ENTRIES[k]), ""]
    lines.append("\\end{thebibliography}")
    with open(os.path.join(HERE, "references.tex"), "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    print("%d references written; not cited: %s" % (len(order), unused))


if __name__ == "__main__":
    main()
