"""
ext_run.py - regenerate thesis/ext_chapters.tex (Sections 5.5 to 5.7 of the thesis).

The text and every number in it come from ext_content.py, which reads the result files in
results/. main1.tex includes the generated file with \\input{ext_chapters}; this script
changes nothing else.

Usage:  python thesis/ext_run.py
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import ext_build as B
import ext_content as C


def main():
    tex = B.emit_tex(C.build())
    io.open(os.path.join(HERE, "ext_chapters.tex"), "w", encoding="utf-8", newline="\n").write(tex)
    print("wrote ext_chapters.tex", len(tex), "characters")


if __name__ == "__main__":
    main()
