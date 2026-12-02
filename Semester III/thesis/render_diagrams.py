"""
render_diagrams.py - render the TikZ diagrams of main1.tex to PNG for the Word version.

The PDF thesis draws the three diagrams (state machine, closed-loop pipeline, verification
ladder) with TikZ. Word cannot read TikZ, so each figure environment that contains a
tikzpicture is compiled on its own with the same packages and colours, and the PDF page is
rasterised at 300 dpi into figures/diagram_<label>.png (label without the "fig:" prefix).

Usage:  python thesis/render_diagrams.py        (needs pdflatex and PyMuPDF)
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

import pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")

PREAMBLE = r"""\documentclass[12pt,border=6pt]{standalone}
\usepackage{amsmath,amssymb,amsfonts,bm,xcolor,siunitx}
\usepackage{tikz}
\usetikzlibrary{arrows.meta, positioning, fit, backgrounds, calc}
\definecolor{envblue}{RGB}{46,109,164}
\definecolor{ctrlamber}{RGB}{201,123,58}
\definecolor{plantteal}{RGB}{40,124,124}
\begin{document}
"""


def diagrams(tex):
    for m in re.finditer(r"\\begin\{figure\}.*?\\end\{figure\}", tex, re.S):
        block = m.group(0)
        t = re.search(r"\\begin\{tikzpicture\}.*?\\end\{tikzpicture\}", block, re.S)
        lab = re.search(r"\\label\{fig:([^}]+)\}", block)
        if t and lab:
            yield lab.group(1), t.group(0)


def main():
    tex = open(os.path.join(HERE, "main1.tex"), encoding="utf-8").read()
    made = []
    for name, code in diagrams(tex):
        work = tempfile.mkdtemp(prefix="diagram_")
        try:
            src = os.path.join(work, "d.tex")
            with open(src, "w", encoding="utf-8") as fh:
                fh.write(PREAMBLE + code + "\n\\end{document}\n")
            r = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", "d.tex"],
                               cwd=work, capture_output=True, text=True)
            pdf = os.path.join(work, "d.pdf")
            if r.returncode != 0 or not os.path.exists(pdf):
                sys.exit("pdflatex failed for diagram " + name + "\n" + r.stdout[-1500:])
            doc = pymupdf.open(pdf)
            out = os.path.join(FIG, "diagram_" + name + ".png")
            doc[0].get_pixmap(dpi=300).save(out)
            doc.close()
            made.append(out)
        finally:
            shutil.rmtree(work, ignore_errors=True)
    for p in made:
        print("wrote", os.path.relpath(p, HERE))
    if not made:
        sys.exit("no tikz figures found")


if __name__ == "__main__":
    main()
