"""
ext_build.py - turn a structured description of the added material into LaTeX.

A description is a list of blocks:
  ("chapter", title, label)           ("section", title)
  ("p", text)                         ("bullets", [text, ...])      ("enum", [text, ...])
  ("eq", tex, plain)                  ("fig", file, caption, label, width)
  ("tab", caption, label, header, rows, colspec)
Inline markup in text: $math$, `code`, **bold**, {ref:label}, {cite:key}.

The thesis has six chapters, so the three blocks of added material appear in Chapter 5 as
sections: a "chapter" block is emitted as \\section and a "section" block as \\subsection.
"""
import re

def tex_escape(t):
    t = t.replace("&", r"\&").replace("%", r"\%").replace("#", r"\#").replace("_", r"\_")
    t = re.sub(r'"([^"]*)"', r"``\1''", t)
    return t


def tokens(text):
    """split into (kind, payload) with kinds text, math, code, bold, ref, cite"""
    pat = re.compile(r"\$[^$]+\$|`[^`]+`|\*\*[^*]+\*\*|\{ref:[^}]+\}|\{cite:[^}]+\}")
    out, pos = [], 0
    for m in pat.finditer(text):
        if m.start() > pos:
            out.append(("text", text[pos:m.start()]))
        s = m.group(0)
        if s.startswith("$"):
            out.append(("math", s[1:-1]))
        elif s.startswith("`"):
            out.append(("code", s[1:-1]))
        elif s.startswith("**"):
            out.append(("bold", s[2:-2]))
        elif s.startswith("{ref:"):
            out.append(("ref", s[5:-1]))
        else:
            out.append(("cite", s[6:-1]))
        pos = m.end()
    if pos < len(text):
        out.append(("text", text[pos:]))
    return out


def to_tex(text):
    parts = []
    for k, v in tokens(text):
        if k == "text":
            parts.append(tex_escape(v))
        elif k == "math":
            parts.append("$" + v + "$")
        elif k == "code":
            parts.append(r"\texttt{" + v.replace("_", r"\_").replace("%", r"\%").replace("&", r"\&") + "}")
        elif k == "bold":
            parts.append(r"\textbf{" + tex_escape(v) + "}")
        elif k == "ref":
            parts.append(r"\ref{" + v + "}")
        else:
            parts.append(r"\cite{" + v + "}")
    return "".join(parts)


def emit_tex(blocks):
    out = []
    for b in blocks:
        k = b[0]
        if k == "chapter":
            out.append(f"\n\\section{{{to_tex(b[1])}}}\\label{{{b[2]}}}\n")
        elif k == "section":
            lab = f"\\label{{{b[2]}}}" if len(b) > 2 and b[2] else ""
            out.append(f"\\subsection{{{to_tex(b[1])}}}{lab}\n")
        elif k == "p":
            out.append(to_tex(b[1]) + "\n")
        elif k in ("bullets", "enum"):
            env = "itemize" if k == "bullets" else "enumerate"
            out.append(f"\\begin{{{env}}}[itemsep=2pt]\n" + "".join(f"  \\item {to_tex(i)}\n" for i in b[1]) + f"\\end{{{env}}}\n")
        elif k == "eq":
            out.append("\\begin{equation}" + (f"\\label{{{b[3]}}}" if len(b) > 3 and b[3] else "") + "\n" + b[1] + "\n\\end{equation}\n")
        elif k == "fig":
            w = b[4] if len(b) > 4 else 0.8
            out.append("\\begin{figure}[H]\n\\centering\n"
                       f"\\includegraphics[width={w}\\linewidth]{{{b[1]}}}\n"
                       f"\\caption{{{to_tex(b[2])}}}\n\\label{{{b[3]}}}\n\\end{{figure}}\n")
        elif k == "tab":
            cap, label, header, rows, spec = b[1], b[2], b[3], b[4], b[5]
            body = " & ".join(to_tex(str(h)) for h in header) + r" \\" + "\n\\midrule\n"
            body += "".join(" & ".join(to_tex(str(c)) for c in r) + r" \\" + "\n" for r in rows)
            out.append("\\begin{table}[H]\n\\centering\\small\n"
                       f"\\caption{{{to_tex(cap)}}}\\label{{{label}}}\n"
                       "\\begin{adjustbox}{max width=\\linewidth}\n"
                       f"\\begin{{tabular}}{{{spec}}}\n\\toprule\n{body}\\bottomrule\n\\end{{tabular}}\n"
                       "\\end{adjustbox}\n\\end{table}\n")
        out.append("")
    return "\n".join(out)
