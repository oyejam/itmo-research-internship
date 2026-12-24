"""
build_docx.py - Word version of the Research Internship report, built directly from report.tex.

The Word file and the PDF come from the same source, so they cannot drift apart. The converter
reads report.tex and writes
  - headings with automatic multilevel numbering (1, 1.1, 1.1.1) linked to Heading 1-3,
  - equations as native Word equations (Office Math, see tex2omml.py), numbered (chapter.n),
  - figures and tables with numbered captions, all figures as PNG,
  - IEEE-numbered citations and the reference list,
  - a table of contents, list of figures and list of tables as real Word fields,
  - roman page numbers for the front matter and arabic numbers for the six chapters.
The fields are then filled by Word itself (finalize_word.ps1), so the file opens with the table of
contents already built and page numbers already correct, without any "Update Field" step.

Usage (inside the project environment):  python report/build_docx.py [--no-word]
Output: report/Report_ResearchInternship.docx
"""
import datetime
import os
import re
import subprocess
import sys
import unicodedata

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor
from lxml import etree

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import tex2omml as T

FIG = os.path.join(HERE, "figures")
OUT = os.path.join(HERE, "Report_ResearchInternship.docx")
TEXT_W = 6.27                                   # A4 with 1 inch margins, in inches
FONT = "Times New Roman"
MONO = "Consolas"
# inline math that is only a subscript or superscript of plain text, as in CVaR$_{95}$
LONE_SCRIPT = re.compile(r"^\s*([_^])\s*\{?\s*((?:[A-Za-z0-9.,+-]|\\top|\\prime|\\ast)+)\s*\}?\s*$")
SCRIPT_SYMBOLS = {r"\top": "⊤", r"\prime": "′", r"\ast": "∗"}
BLUE = RGBColor(0x1F, 0x4E, 0x9B)
NBSP = "\u00a0"


# =========================================================================== reading the source
def read_source():
    s = open(os.path.join(HERE, "report.tex"), encoding="utf-8").read()
    while True:                                  # expand \input{name} (the chapters are separate files)
        m = re.search(r"\\input\{([^}]*)\}", s)
        if m is None:
            break
        part = open(os.path.join(HERE, m.group(1) + ".tex"), encoding="utf-8").read()
        s = s[:m.start()] + part + s[m.end():]
    s = re.sub(r"(?<!\\)%[^\n]*", "", s)
    return s


def read_group(s, i):
    """s[i] == '{' ; returns (content, index after the closing brace)"""
    assert s[i] == "{", s[i:i + 40]
    depth, j = 0, i
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    raise ValueError("unbalanced braces near " + s[i:i + 60])


def read_opt(s, i):
    if i < len(s) and s[i] == "[":
        j = s.index("]", i)
        return s[i + 1:j], j + 1
    return None, i


def env_end(s, i, name):
    """index of the \\end{name} that closes a \\begin{name} whose body starts at i"""
    depth, j = 1, i
    b, e = "\\begin{" + name + "}", "\\end{" + name + "}"
    while True:
        nb, ne = s.find(b, j), s.find(e, j)
        if ne < 0:
            raise ValueError("missing " + e)
        if 0 <= nb < ne:
            depth += 1
            j = nb + len(b)
        else:
            depth -= 1
            if depth == 0:
                return ne
            j = ne + len(e)


# =========================================================================== block parser
DISPLAY_ENVS = {"equation", "figure", "table", "itemize", "enumerate", "description", "quote",
                "thebibliography", "center"}
SKIP_CMDS = {"clearpage", "newpage", "tableofcontents", "listoffigures", "listoftables"}


def parse_blocks(s):
    blocks, buf, i, n = [], [], 0, len(s)

    def flush():
        text = re.sub(r"\s+", " ", "".join(buf)).strip()
        buf.clear()
        if text:
            blocks.append(("p", text))

    while i < n:
        if s.startswith("\\begin{", i):
            j = s.index("}", i)
            name = s[i + 7:j]
            j += 1
            _, j = read_opt(s, j) if name not in ("tabular",) else (None, j)
            end = env_end(s, j, name)
            body = s[j:end]
            flush()
            blocks.append((name, body))
            i = end + len("\\end{" + name + "}")
            continue
        m = re.match(r"\\(chapter|section|subsection|subsubsection)(\*?)\{", s[i:])
        if m:
            flush()
            title, j = read_group(s, i + m.end() - 1)
            label = None
            k = j
            while k < n and s[k] in " \t":
                k += 1
            if s.startswith("\\label{", k):
                label, j = read_group(s, k + 6)
            blocks.append(("h", m.group(1), m.group(2) == "*", title, label))
            i = j
            continue
        m = re.match(r"\\(clearpage|newpage|tableofcontents|listoffigures|listoftables)\b", s[i:])
        if m:
            flush()
            if m.group(1) in ("tableofcontents", "listoffigures", "listoftables"):
                blocks.append((m.group(1), ""))
            i += m.end()
            continue
        m = re.match(r"\\pagenumbering\{([a-z]+)\}", s[i:])
        if m:
            flush()
            blocks.append(("pagenumbering", m.group(1)))
            i += m.end()
            continue
        m = re.match(r"\\addcontentsline\{[^}]*\}\{[^}]*\}\{[^}]*\}", s[i:])
        if m:
            i += m.end()
            continue
        m = re.match(r"\n[ \t]*\n", s[i:])
        if m:
            flush()
            i += m.end()
            continue
        buf.append(s[i])
        i += 1
    flush()
    return blocks


# =========================================================================== numbering of labels
class Doc:
    """labels, bibliography numbers and counters shared by the whole conversion"""

    def mathrefs(self, tex):
        """equation references inside math become plain text '(n)'"""
        return re.sub(r"\\eqref\{([^}]*)\}", lambda m: r"\text{(" + self.labels[m.group(1)] + ")}", tex)

    def __init__(self, blocks):
        self.labels = {}
        self.cites = {}
        self.bib = []
        self.parsed = []
        ch = sec = sub = fig = tab = eq = 0
        for b in blocks:
            k = b[0]
            if k == "h":
                _, level, star, title, label = b
                if level == "chapter" and not star:
                    ch += 1
                    sec = sub = fig = tab = eq = 0
                    num = str(ch)
                elif level == "section":
                    sec += 1
                    sub = 0
                    num = f"{ch}.{sec}"
                elif level == "subsection":
                    sub += 1
                    num = f"{ch}.{sec}.{sub}"
                else:
                    num = ""
                if label:
                    self.labels[label] = num
                self.parsed.append(("h", level, star, title, num))
            elif k == "equation":
                eq += 1
                lab = re.findall(r"\\label\{([^}]*)\}", b[1])
                for l in lab:
                    self.labels[l] = f"{ch}.{eq}"
                self.parsed.append(("eq", b[1], f"{ch}.{eq}"))
            elif k == "figure":
                fig += 1
                for l in re.findall(r"\\label\{([^}]*)\}", b[1]):
                    self.labels[l] = f"{ch}.{fig}"
                self.parsed.append(("fig", b[1], f"{ch}.{fig}"))
            elif k == "table":
                tab += 1
                for l in re.findall(r"\\label\{([^}]*)\}", b[1]):
                    self.labels[l] = f"{ch}.{tab}"
                self.parsed.append(("tab", b[1], f"{ch}.{tab}"))
            elif k == "thebibliography":
                body = b[1]
                body = body[body.index("}") + 1:] if body.startswith("{") else body
                for n, m in enumerate(re.finditer(r"\\bibitem\{([^}]*)\}", body), 1):
                    self.cites[m.group(1)] = n
                self.parsed.append(("bib", b[1]))
            else:
                self.parsed.append(b)


# =========================================================================== inline text
ACCENTS = {"'": "\u0301", '"': "\u0308", "`": "\u0300", "^": "\u0302", "~": "\u0303", "v": "\u030c"}
IGNORED = {"centering", "raggedright", "arraybackslash", "normalfont", "ttfamily", "small", "footnotesize",
           "scriptsize", "large", "Large", "bfseries", "itshape", "noindent", "par", "label"}


def si_text(num, unit):
    unit = unit.strip()
    if unit == r"\percent":
        return num + NBSP + "%"
    if unit == r"\degree":
        return num + "\u00b0"
    return num + NBSP + unit.replace(r"\%", "%")


def parse_inline(text, doc, fmt=()):
    """-> list of ('t', string, fmt) | ('m', tex) | ('link', url, text) | ('br',)"""
    segs, cur, i, n = [], [], 0, len(text)

    def flush():
        if cur:
            segs.append(("t", "".join(cur), fmt))
            cur.clear()

    def sub(t, f=fmt):
        flush()
        segs.extend(parse_inline(t, doc, f))

    while i < n:
        c = text[i]
        if c == "$":
            j = text.index("$", i + 1)
            flush()
            segs.append(("m", text[i + 1:j]))
            i = j + 1
            continue
        if c == "\\":
            m = re.match(r"\\([a-zA-Z]+)", text[i:])
            if m:
                cmd = m.group(1)
                j = i + m.end()
                if cmd == "v":
                    k = j
                    while k < n and text[k] == " ":
                        k += 1
                    if text[k] == "{":
                        arg, k2 = read_group(text, k)
                    else:
                        arg, k2 = text[k], k + 1
                    cur.append(unicodedata.normalize("NFC", arg + ACCENTS["v"]))
                    i = k2
                    continue
                if cmd in ("emph", "textit"):
                    arg, j = read_group(text, j)
                    sub(arg, tuple(x for x in fmt if x != "i") if "i" in fmt else fmt + ("i",))
                elif cmd == "textbf":
                    arg, j = read_group(text, j)
                    sub(arg, fmt + ("b",))
                elif cmd == "texttt":
                    arg, j = read_group(text, j)
                    sub(arg, fmt + ("c",))
                elif cmd == "mbox":
                    arg, j = read_group(text, j)
                    sub(arg)
                elif cmd == "cite":
                    arg, j = read_group(text, j)
                    cur.append(", ".join("[%d]" % doc.cites[k.strip()] for k in arg.split(",")))
                elif cmd == "ref":
                    arg, j = read_group(text, j)
                    cur.append(doc.labels[arg])
                elif cmd == "eqref":
                    arg, j = read_group(text, j)
                    cur.append("(" + doc.labels[arg] + ")")
                elif cmd == "SI":
                    a, j = read_group(text, j)
                    b, j = read_group(text, j)
                    cur.append(si_text(a, b))
                elif cmd == "href":
                    url, j = read_group(text, j)
                    label, j = read_group(text, j)
                    flush()
                    segs.append(("link", url, label if label.startswith("http") or label.startswith("[") else
                                 "".join(x[1] for x in parse_inline(label, doc) if x[0] == "t")))
                elif cmd == "label":
                    _, j = read_group(text, j)
                elif cmd in ("dots", "ldots"):
                    cur.append("\u2026")
                elif cmd == "quad":
                    cur.append("\u2003")
                elif cmd == "qquad":
                    cur.append("\u2003\u2003")
                elif cmd in IGNORED:
                    pass
                else:
                    raise ValueError("unsupported LaTeX command in text: \\" + cmd + " near " + text[max(0, i - 40):i + 40])
                i = j
                continue
            nxt = text[i + 1] if i + 1 < n else ""
            if nxt in "%&_#${}":
                cur.append(nxt)
                i += 2
            elif nxt in ("'", '"', "`", "^", "~"):
                k = i + 2
                if text[k] == "{":
                    arg, k = read_group(text, k)
                else:
                    arg, k = text[k], k + 1
                cur.append(unicodedata.normalize("NFC", arg + ACCENTS[nxt]))
                i = k
            elif nxt == ",":
                cur.append(NBSP)
                i += 2
            elif nxt == " ":
                cur.append(" ")
                i += 2
            elif nxt == "\\":
                flush()
                segs.append(("br",))
                i += 2
            elif nxt in ";!":
                i += 2
            else:
                raise ValueError("unsupported escape \\" + nxt)
            continue
        if c == "{":
            arg, j = read_group(text, i)
            sub(arg)
            i = j
            continue
        if c == "~":
            cur.append(NBSP)
        elif text.startswith("---", i):
            cur.append("\u2014")
            i += 3
            continue
        elif text.startswith("--", i):
            cur.append("\u2013")
            i += 2
            continue
        elif text.startswith("``", i):
            cur.append("\u201c")
            i += 2
            continue
        elif text.startswith("''", i):
            cur.append("\u201d")
            i += 2
            continue
        elif c == "'":
            cur.append("\u2019")
        elif c == "`":
            cur.append("\u2018")
        else:
            cur.append(c)
        i += 1
    flush()
    return segs


def plain(text, doc):
    out = []
    for s in parse_inline(text, doc):
        if s[0] == "t":
            out.append(s[1])
        elif s[0] == "m":
            out.append("x" * max(1, int(len(s[1]) * 0.55)))      # width estimate of a formula
        elif s[0] == "link":
            out.append(s[2])
    return "".join(out)


# =========================================================================== OOXML helpers
def set_font(style, name, size=None, bold=None, italic=None, color=None):
    f = style.font
    f.name = name
    rpr = style.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
        if rf is not None and rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    for a in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rf.set(qn(a), name)
    if size:
        f.size = Pt(size)
    if bold is not None:
        f.bold = bold
    if italic is not None:
        f.italic = italic
    if color is not None:
        f.color.rgb = color


def add_style(doc, name, base="Normal", style_id=None):
    st = doc.styles.add_style(name, WD_STYLE_TYPE.PARAGRAPH)
    st.base_style = doc.styles[base]
    if style_id:
        st.element.set(qn("w:styleId"), style_id)
    st.quick_style = True
    return st


PPR_ORDER = ["pStyle", "keepNext", "keepLines", "pageBreakBefore", "framePr", "widowControl", "numPr",
             "suppressLineNumbers", "pBdr", "shd", "tabs", "suppressAutoHyphens", "kinsoku", "wordWrap",
             "overflowPunct", "topLinePunct", "autoSpaceDE", "autoSpaceDN", "bidi", "adjustRightInd", "snapToGrid",
             "spacing", "ind", "contextualSpacing", "mirrorIndents", "suppressOverlap", "jc", "textDirection",
             "textAlignment", "textboxTightWrap", "outlineLvl", "divId", "cnfStyle", "rPr", "sectPr", "pPrChange"]
TBLPR_ORDER = ["tblStyle", "tblpPr", "tblOverlap", "bidiVisual", "tblStyleRowBandSize", "tblStyleColBandSize", "tblW",
               "jc", "tblCellSpacing", "tblInd", "tblBorders", "shd", "tblLayout", "tblCellMar", "tblLook"]
TCPR_ORDER = ["cnfStyle", "tcW", "gridSpan", "hMerge", "vMerge", "tcBorders", "shd", "noWrap", "tcMar",
              "textDirection", "tcFitText", "vAlign", "hideMark"]


def insert_ordered(parent, child, order):
    """insert child at the position the schema prescribes (Word is strict about child order)"""
    name = etree.QName(child).localname
    later = set(order[order.index(name) + 1:])
    for sib in parent:
        if etree.QName(sib).localname in later:
            sib.addprevious(child)
            return child
    parent.append(child)
    return child


def tab_stop_xml(style, pos_twips, leader="dot", val="right"):
    ppr = style.element.get_or_add_pPr()
    tabs = parse_xml(f'<w:tabs {nsdecls("w")}><w:tab w:val="{val}" w:leader="{leader}" w:pos="{pos_twips}"/></w:tabs>')
    insert_ordered(ppr, tabs, PPR_ORDER)


def setup_styles(doc):
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.27), Inches(11.69)
    sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Inches(1)

    n = doc.styles["Normal"]
    set_font(n, FONT, 12)
    n.paragraph_format.space_after = Pt(0)
    n.paragraph_format.space_before = Pt(0)

    body = add_style(doc, "Thesis Body", "Normal", "ThesisBody")
    body.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    body.paragraph_format.line_spacing = 1.5
    body.paragraph_format.space_after = Pt(8)
    body.paragraph_format.widow_control = True

    for name, size, before, after, brk in (("Heading 1", 18, 0, 18, True), ("Heading 2", 14, 16, 8, False),
                                           ("Heading 3", 12, 12, 6, False)):
        h = doc.styles[name]
        set_font(h, FONT, size, bold=True, italic=False, color=RGBColor(0, 0, 0))
        pf = h.paragraph_format
        pf.space_before, pf.space_after = Pt(before), Pt(after)
        pf.keep_with_next = True
        pf.keep_together = True
        pf.line_spacing = 1.15
        if brk:
            pf.page_break_before = True

    un = add_style(doc, "Unnumbered Heading", "Heading 1", "UnnumberedHeading")
    un.element.get_or_add_pPr().get_or_add_numPr().get_or_add_numId().val = 0
    ch = add_style(doc, "Contents Heading", "Normal", "ContentsHeading")
    set_font(ch, FONT, 18, bold=True, color=RGBColor(0, 0, 0))
    ch.paragraph_format.page_break_before = True
    ch.paragraph_format.space_after = Pt(18)
    ch.paragraph_format.keep_with_next = True

    for nm, sid, left, bold in (("toc 1", "TOC1", 0, True), ("toc 2", "TOC2", 0.3, False), ("toc 3", "TOC3", 0.75, False)):
        st = add_style(doc, nm, "Normal", sid)
        set_font(st, FONT, 12, bold=bold)
        st.paragraph_format.left_indent = Inches(left)
        st.paragraph_format.space_before = Pt(8 if bold else 0)
        st.paragraph_format.space_after = Pt(2)
        st.paragraph_format.line_spacing = 1.1
        tab_stop_xml(st, 9020)
    tf = add_style(doc, "table of figures", "Normal", "TableofFigures")
    set_font(tf, FONT, 12)
    tf.paragraph_format.space_after = Pt(4)
    tf.paragraph_format.line_spacing = 1.1
    tab_stop_xml(tf, 9020)

    for nm, sid, before, after, keep in (("Figure Caption", "FigureCaption", 4, 14, False),
                                         ("Table Caption", "TableCaption", 12, 6, True)):
        st = add_style(doc, nm, "Normal", sid)
        set_font(st, FONT, 11)
        st.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        st.paragraph_format.space_before, st.paragraph_format.space_after = Pt(before), Pt(after)
        st.paragraph_format.keep_with_next = keep
        st.paragraph_format.line_spacing = 1.1
    sc = add_style(doc, "Subfigure Caption", "Normal", "SubfigureCaption")
    set_font(sc, FONT, 10)
    sc.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
    sc.paragraph_format.space_before = Pt(2)

    ref = add_style(doc, "Reference Entry", "Normal", "ReferenceEntry")
    set_font(ref, FONT, 11)
    ref.paragraph_format.left_indent = Inches(0.5)
    ref.paragraph_format.first_line_indent = Inches(-0.5)
    ref.paragraph_format.space_after = Pt(5)
    ref.paragraph_format.line_spacing = 1.1
    tab_stop_xml(ref, 720, leader="none", val="left")

    li = add_style(doc, "Thesis List", "Normal", "ThesisList")
    li.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    li.paragraph_format.line_spacing = 1.25
    li.paragraph_format.space_after = Pt(4)
    qu = add_style(doc, "Thesis Quote", "Normal", "ThesisQuote")
    qu.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    qu.paragraph_format.left_indent = qu.paragraph_format.right_indent = Inches(0.5)
    qu.paragraph_format.line_spacing = 1.25
    qu.paragraph_format.space_after = Pt(8)
    tc = add_style(doc, "Table Text", "Normal", "TableText")
    set_font(tc, FONT, 10)
    tc.paragraph_format.line_spacing = 1.05
    tc.paragraph_format.space_before = Pt(2)
    tc.paragraph_format.space_after = Pt(2)


# ---- numbering definitions -----------------------------------------------------------------
HEAD_NUM, BULLET_NUM, DECIMAL_ABS = 100, 101, 102


def _lvl(i, fmt, text, left, hang, pstyle=None, font=None):
    ps = f'<w:pStyle w:val="{pstyle}"/>' if pstyle else ""
    rf = f'<w:rPr><w:rFonts w:ascii="{font}" w:hAnsi="{font}" w:hint="default"/></w:rPr>' if font else ""
    return (f'<w:lvl w:ilvl="{i}"><w:start w:val="1"/><w:numFmt w:val="{fmt}"/>{ps}<w:suff w:val="tab"/>'
            f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/>'
            f'<w:pPr><w:tabs><w:tab w:val="num" w:pos="{left}"/></w:tabs><w:ind w:left="{left}" w:hanging="{hang}"/></w:pPr>{rf}</w:lvl>')


def setup_numbering(doc):
    numbering = doc.part.numbering_part.element
    first_num = numbering.find(qn("w:num"))

    def put_abs(xml):
        el = parse_xml(xml)
        if first_num is not None:
            first_num.addprevious(el)
        else:
            numbering.append(el)

    head = "".join([_lvl(0, "decimal", "%1", 567, 567, "Heading1"), _lvl(1, "decimal", "%1.%2", 709, 709, "Heading2"),
                    _lvl(2, "decimal", "%1.%2.%3", 851, 851, "Heading3")] +
                   [_lvl(i, "decimal", ".".join("%%%d" % (k + 1) for k in range(i + 1)), 1000 + 100 * i, 1000 + 100 * i)
                    for i in range(3, 9)])
    put_abs(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{HEAD_NUM}"><w:multiLevelType w:val="multilevel"/>{head}</w:abstractNum>')
    bullets = "".join(_lvl(i, "bullet", "\u2022" if i % 2 == 0 else "\u25e6", 540 + 360 * i, 360, font=FONT) for i in range(9))
    put_abs(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{BULLET_NUM}"><w:multiLevelType w:val="hybridMultilevel"/>{bullets}</w:abstractNum>')
    dec = "".join(_lvl(i, "decimal", "%%%d." % (i + 1), 540 + 360 * i, 360) for i in range(9))
    put_abs(f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{DECIMAL_ABS}"><w:multiLevelType w:val="hybridMultilevel"/>{dec}</w:abstractNum>')
    for num_id, abs_id in ((HEAD_NUM, HEAD_NUM), (BULLET_NUM, BULLET_NUM)):
        numbering.append(parse_xml(f'<w:num {nsdecls("w")} w:numId="{num_id}"><w:abstractNumId w:val="{abs_id}"/></w:num>'))
    for name, ilvl in (("Heading 1", 0), ("Heading 2", 1), ("Heading 3", 2)):
        npr = doc.styles[name].element.get_or_add_pPr().get_or_add_numPr()
        npr.get_or_add_ilvl().val = ilvl
        npr.get_or_add_numId().val = HEAD_NUM


_next_num = [200]


def new_decimal_list(doc):
    numbering = doc.part.numbering_part.element
    nid = _next_num[0]
    _next_num[0] += 1
    numbering.append(parse_xml(
        f'<w:num {nsdecls("w")} w:numId="{nid}"><w:abstractNumId w:val="{DECIMAL_ABS}"/>'
        f'<w:lvlOverride w:ilvl="0"><w:startOverride w:val="1"/></w:lvlOverride></w:num>'))
    return nid


def set_num(par, num_id, ilvl=0):
    npr = par._p.get_or_add_pPr().get_or_add_numPr()
    npr.get_or_add_ilvl().val = ilvl
    npr.get_or_add_numId().val = num_id


# ---- fields and runs -----------------------------------------------------------------------
def add_field(par, instr, placeholder="", bold=False):
    def r(child):
        run = OxmlElement("w:r")
        if bold:
            rpr = OxmlElement("w:rPr")
            rpr.append(OxmlElement("w:b"))
            run.append(rpr)
        run.append(child)
        par._p.append(run)

    b = OxmlElement("w:fldChar")
    b.set(qn("w:fldCharType"), "begin")
    r(b)
    it = OxmlElement("w:instrText")
    it.set(qn("xml:space"), "preserve")
    it.text = f" {instr} "
    r(it)
    sp = OxmlElement("w:fldChar")
    sp.set(qn("w:fldCharType"), "separate")
    r(sp)
    t = OxmlElement("w:t")
    t.text = placeholder
    r(t)
    e = OxmlElement("w:fldChar")
    e.set(qn("w:fldCharType"), "end")
    r(e)


def add_hyperlink(par, url, text):
    rid = par.part.relate_to(url, RT.HYPERLINK, is_external=True)
    h = OxmlElement("w:hyperlink")
    h.set(qn("r:id"), rid)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    col = OxmlElement("w:color")
    col.set(qn("w:val"), "0563C1")
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rpr.append(col)
    rpr.append(u)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = text
    t.set(qn("xml:space"), "preserve")
    run.append(t)
    h.append(run)
    par._p.append(h)


def add_inline(par, text, doc, fmt=(), size=None, mono_col=False):
    for seg in parse_inline(text, doc, fmt):
        k = seg[0]
        if k == "t":
            run = par.add_run(seg[1])
            f = seg[2]
            if "b" in f:
                run.bold = True
            if "i" in f:
                run.italic = True
            if "c" in f or mono_col:
                run.font.name = MONO
                rpr = run._r.get_or_add_rPr()
                rpr.find(qn("w:rFonts")).set(qn("w:eastAsia"), MONO)
                run.font.size = Pt((size or 12) - 1.5)
            elif size:
                run.font.size = Pt(size)
        elif k == "m":
            lone = LONE_SCRIPT.match(seg[1])
            if lone:
                # a subscript or superscript with nothing before it (CVaR$_{95}$, LDL$^{\top}$) is set as text: as an equation,
                # Word would show an empty box for the missing base
                body = lone.group(2)
                for cmd, ch in SCRIPT_SYMBOLS.items():
                    body = body.replace(cmd, ch)
                run = par.add_run(body)
                run.font.subscript = lone.group(1) == "_"
                run.font.superscript = lone.group(1) == "^"
                if size:
                    run.font.size = Pt(size)
            else:
                par._p.append(T.latex_to_omml(doc.mathrefs(seg[1])))
        elif k == "link":
            add_hyperlink(par, seg[1], seg[2])
        elif k == "br":
            par.add_run().add_break()


# =========================================================================== emitters
class Builder:
    def __init__(self, doc_obj, parsed):
        self.d = doc_obj
        self.parsed = parsed
        self.doc = Document()
        setup_styles(self.doc)
        setup_numbering(self.doc)
        self.section_no = 1

    # ---- helpers
    def par(self, style, text=None, align=None):
        p = self.doc.add_paragraph(style=style)
        if text is not None:
            add_inline(p, text, self.d)
        if align is not None:
            p.alignment = align
        return p

    def body(self, text):
        self.par("Thesis Body", text)

    # ---- title page
    def title_page(self):
        d = self.doc
        for _ in range(3):
            d.add_paragraph()

        def line(text, size=12, bold=False, italic=False, color=None, after=6):
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(after)
            r = p.add_run(text)
            r.font.size = Pt(size)
            r.bold, r.italic = bold, italic
            if color is not None:
                r.font.color.rgb = color
            return p

        line("ITMO University", 16, True, after=4)
        line("Faculty of Control Systems and Robotics", 16, True, after=10)
        line("Master\u2019s in Robotics and Artificial Intelligence", 13, after=24)
        line("Research Internship Report, Semester III", 13, True, after=24)
        line("Calibrated Forecast Uncertainty for Model Predictive Control of UAV Landing on a Moving Vessel", 20, True, color=BLUE, after=14)
        line("An Independent Test Bed, the Cost of Forecast Error, and Online Conformal Intervals "
             "Inside the Landing Controller", 13, italic=True, after=36)
        for label, val in (("Student:", "Oyetunde Jamiu Olaide"), ("Student ID:", "520194"),
                           ("Supervisor:", "Prof. Sergey M. Vlasov")):
            p = d.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.space_after = Pt(6)
            a = p.add_run(label + " ")
            a.bold = True
            a.font.size = Pt(13)
            b = p.add_run(val)
            b.font.size = Pt(13)
        for _ in range(4):
            d.add_paragraph()
        line("ITMO University, Saint Petersburg, Russia", 13, after=4)
        today = datetime.date.today()
        line(today.strftime("%B ") + str(today.day) + ", " + str(today.year), 13)

    def new_section(self, fmt):
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        sec.left_margin = sec.right_margin = sec.top_margin = sec.bottom_margin = Inches(1)
        pg = sec._sectPr.find(qn("w:pgNumType"))
        if pg is None:
            pg = OxmlElement("w:pgNumType")
            cols = sec._sectPr.find(qn("w:cols"))
            if cols is not None:
                cols.addprevious(pg)
            else:
                sec._sectPr.append(pg)
        pg.set(qn("w:fmt"), fmt)
        pg.set(qn("w:start"), "1")
        self.section_no += 1
        if self.section_no == 2:
            sec.footer.is_linked_to_previous = False
            p = sec.footer.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            add_field(p, "PAGE", "1")
        return sec

    # ---- headings and fields
    def heading(self, level, star, title, num):
        if star:
            style = "Unnumbered Heading"
        else:
            style = {"chapter": "Heading 1", "section": "Heading 2", "subsection": "Heading 3"}.get(level)
            if style is None:
                raise ValueError("unsupported heading level " + level)
        p = self.doc.add_paragraph(style=style)
        add_inline(p, title, self.d)

    def toc_block(self, kind):
        title, instr = {
            "tableofcontents": ("Table of Contents", r'TOC \o "1-3" \h \z \u'),
            "listoffigures": ("List of Figures", r'TOC \h \z \t "Figure Caption,1"'),
            "listoftables": ("List of Tables", r'TOC \h \z \t "Table Caption,1"')}[kind]
        self.doc.add_paragraph(title, style="Contents Heading")
        p = self.doc.add_paragraph()
        add_field(p, instr, "")

    # ---- equations
    def equation(self, body, num):
        body = self.d.mathrefs(re.sub(r"\\label\{[^}]*\}", "", body).strip())
        m = re.search(r"\\begin\{aligned\}(.*)\\end\{aligned\}", body, re.S)
        omath = T.aligned_to_omml(T.split_align(m.group(1))) if m else T.latex_to_omml(body, display=True)
        tbl = self.doc.add_table(rows=1, cols=3)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        widths = (0.6, TEXT_W - 1.2, 0.6)
        no_borders(tbl)
        zero_cell_margins(tbl)
        fixed_layout(tbl, widths)
        row = tbl.rows[0]
        cant_split(row)
        for c, w in zip(row.cells, widths):
            c.width = Inches(w)
            vcenter(c)
        mid = row.cells[1].paragraphs[0]
        mid.alignment = WD_ALIGN_PARAGRAPH.CENTER
        para = etree.SubElement(mid._p, T.M + "oMathPara")
        pr = etree.SubElement(para, T.M + "oMathParaPr")
        jc = etree.SubElement(pr, T.M + "jc")
        jc.set(T.M + "val", "center")
        para.append(omath)
        r = row.cells[2].paragraphs[0]
        r.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r.add_run("(" + num + ")")
        spacer(self.doc, 4)

    # ---- figures
    def figure(self, body, num):
        caption = top_level_caption(body)
        label = re.search(r"\\label\{([^}]*)\}", body[body.rfind("\\caption"):]).group(1)
        subs = re.findall(r"\\begin\{subfigure\}\{([^}]*)\}(.*?)\\end\{subfigure\}", body, re.S)
        if subs:
            tbl = self.doc.add_table(rows=1, cols=len(subs))
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = False
            no_borders(tbl)
            widths = [TEXT_W / len(subs)] * len(subs)
            fixed_layout(tbl, widths)
            for k, ((w, inner), cell) in enumerate(zip(subs, tbl.rows[0].cells)):
                cell.width = Inches(widths[k])
                fn = re.search(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]*)\}", inner).group(1)
                cap = top_level_caption(inner)
                p = cell.paragraphs[0]
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.keep_with_next = True
                p.add_run().add_picture(os.path.join(FIG, fn), width=Inches(widths[k] - 0.15))
                c = cell.add_paragraph(style="Subfigure Caption")
                add_inline(c, "(" + "ab"[k] + ") " + cap, self.d)
        else:
            if "\\begin{tikzpicture}" in body:
                fn = "diagram_" + label.split(":", 1)[1] + ".png"
                width = 0.8 if "statemachine" not in label else 0.42
                if "hardware" in label:
                    width = 0.98
            else:
                m = re.search(r"\\includegraphics\[width=([\d.]*)\\linewidth\]\{([^}]*)\}", body)
                width, fn = (float(m.group(1)) if m.group(1) else 1.0), m.group(2)
            path = os.path.join(FIG, fn)
            p = self.doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_before = Pt(6)
            p.add_run().add_picture(path, width=Inches(TEXT_W * width))
        c = self.doc.add_paragraph(style="Figure Caption")
        r = c.add_run("Figure " + num + ": ")
        r.bold = True
        add_inline(c, caption, self.d)

    # ---- tables
    def table(self, body, num):
        caption = top_level_caption(body)
        c = self.doc.add_paragraph(style="Table Caption")
        r = c.add_run("Table " + num + ": ")
        r.bold = True
        add_inline(c, caption, self.d)
        j = body.index("\\begin{tabular}") + len("\\begin{tabular}")
        spec, j = read_group(body, j)
        end = body.index("\\end{tabular}")
        rows_src = body[j:end]
        rows_src = re.sub(r"\\(toprule|midrule|bottomrule)", "", rows_src)
        rows = [r for r in re.split(r"\\\\(?:\[[^\]]*\])?", rows_src) if r.strip()]
        cells = [[x.strip() for x in re.split(r"(?<!\\)&", r)] for r in rows]
        cols = parse_colspec(spec)
        ncol = len(cols)
        assert all(len(r) == ncol for r in cells), (spec, cells[0])
        # widths
        fsize = 10 if ncol < 6 else 8.5
        cw = 0.0072 * fsize                      # average character width in inches
        lens = []
        for k in range(ncol):
            body = max((len(plain(r[k], self.d)) for r in cells[1:]), default=0)
            head = max((len(w) for w in plain(cells[0][k], self.d).split()), default=0)
            lens.append(max(body, head))
        fixed = [col[1] for col in cols]
        if all(f is not None for f in fixed):
            widths = [TEXT_W * f for f in fixed]
        else:
            nat = [min(max(l, 4), 48) * cw * 1.1 + 0.22 for l in lens]
            widths = [TEXT_W * f if f else nat[k] for k, f in enumerate(fixed)]
            tot = sum(widths)
            if tot > TEXT_W:
                widths = [w * TEXT_W / tot for w in widths]
        tbl = self.doc.add_table(rows=len(cells), cols=ncol)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        tbl.autofit = False
        fixed_layout(tbl, widths)
        for i, row in enumerate(cells):
            cant_split(tbl.rows[i])
            for k, txt in enumerate(row):
                cell = tbl.cell(i, k)
                cell.width = Inches(widths[k])
                vcenter(cell)
                p = cell.paragraphs[0]
                p.style = self.doc.styles["Table Text"]
                p.alignment = {"l": WD_ALIGN_PARAGRAPH.LEFT, "c": WD_ALIGN_PARAGRAPH.CENTER,
                               "r": WD_ALIGN_PARAGRAPH.RIGHT}[cols[k][0]]
                if i == 0:
                    p.paragraph_format.keep_with_next = True
                add_inline(p, txt, self.d, fmt=("b",) if i == 0 else (), size=fsize, mono_col=cols[k][2])
                borders = {}
                if i == 0:
                    borders["top"] = 12
                    borders["bottom"] = 6
                if i == len(cells) - 1:
                    borders["bottom"] = 12
                if borders:
                    cell_borders(cell, borders)
        spacer(self.doc, 10)

    def abbrevs(self, body):
        """list of abbreviations: a borderless two-column table, abbreviation | meaning"""
        rows = [r for r in re.split(r"\\\\(?:\[[^\]]*\])?", body) if r.strip()]
        cells = [[x.strip() for x in re.split(r"(?<!\\)&", r, maxsplit=1)] for r in rows]
        widths = (1.3, TEXT_W - 1.3)
        tbl = self.doc.add_table(rows=len(cells), cols=2)
        tbl.alignment = WD_TABLE_ALIGNMENT.LEFT
        tbl.autofit = False
        no_borders(tbl)
        fixed_layout(tbl, widths)
        for i, (short, meaning) in enumerate(cells):
            cant_split(tbl.rows[i])
            for k, txt in enumerate((short, meaning)):
                cell = tbl.cell(i, k)
                cell.width = Inches(widths[k])
                p = cell.paragraphs[0]
                p.style = self.doc.styles["Table Text"]
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
                add_inline(p, txt, self.d, fmt=("b",) if k == 0 else (), size=10.5)

    # ---- lists, quote, description
    def itemize(self, body):
        for item in split_items(body):
            p = self.par("Thesis List", item[1])
            set_num(p, BULLET_NUM)

    def enumerate_(self, body):
        nid = new_decimal_list(self.doc)
        for item in split_items(body):
            p = self.par("Thesis List", item[1])
            set_num(p, nid)

    def description(self, body):
        for label, text in split_items(body):
            p = self.par("Thesis List")
            add_inline(p, label or "", self.d, fmt=("b",))
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_after = Pt(1)
            q = self.par("Thesis List", text)
            q.paragraph_format.left_indent = Inches(0.4)

    def quote(self, body):
        self.par("Thesis Quote", re.sub(r"\s+", " ", body).strip())

    # ---- bibliography
    def bibliography(self, body):
        body = body[body.index("}") + 1:] if body.startswith("{") else body
        self.doc.add_paragraph("References", style="Unnumbered Heading")
        parts = re.split(r"\\bibitem\{([^}]*)\}", body)
        for k in range(1, len(parts), 2):
            key, txt = parts[k], re.sub(r"\s+", " ", parts[k + 1]).strip()
            txt = re.sub(r"\\addcontentsline\{[^}]*\}\{[^}]*\}\{[^}]*\}", "", txt).strip()
            p = self.doc.add_paragraph(style="Reference Entry")
            p.add_run("[%d]\t" % self.d.cites[key])
            add_inline(p, txt, self.d)

    # ---- driver
    def run(self):
        self.title_page()
        self.new_section("lowerRoman")
        for b in self.parsed:
            k = b[0]
            if k == "h":
                self.heading(b[1], b[2], b[3], b[4])
            elif k == "p":
                self.body(b[1])
            elif k == "eq":
                self.equation(b[1], b[2])
            elif k == "fig":
                self.figure(b[1], b[2])
            elif k == "tab":
                self.table(b[1], b[2])
            elif k == "itemize":
                self.itemize(b[1])
            elif k == "enumerate":
                self.enumerate_(b[1])
            elif k == "description":
                self.description(b[1])
            elif k == "quote":
                self.quote(b[1])
            elif k == "bib":
                self.bibliography(b[1])
            elif k == "abbrevs":
                self.abbrevs(b[1])
            elif k in ("tableofcontents", "listoffigures", "listoftables"):
                self.toc_block(k)
            elif k == "pagenumbering":
                self.new_section("decimal")
            elif k == "center":
                continue                     # the title page is built by title_page()
            else:
                raise ValueError("unhandled block " + k)
        zoom = self.doc.settings.element.find(qn("w:zoom"))
        if zoom is not None and zoom.get(qn("w:percent")) is None:
            zoom.set(qn("w:percent"), "100")
        cp = self.doc.core_properties
        cp.author = "Oyetunde Jamiu Olaide"
        cp.last_modified_by = "Oyetunde Jamiu Olaide"
        cp.title = ("Calibrated Forecast Uncertainty for Model Predictive Control of UAV Landing on a Moving "
                    "Vessel")
        cp.subject = "Research Internship Report, ITMO University"
        cp.keywords = "model predictive control; UAV landing; conformal prediction; forecast uncertainty"
        cp.comments = ""
        cp.category = ""
        cp.created = datetime.datetime.now()
        cp.modified = datetime.datetime.now()
        return self.doc


# =========================================================================== small utilities
def top_level_caption(body):
    """the \\caption{...} that is not inside a subfigure"""
    stripped = re.sub(r"\\begin\{subfigure\}.*?\\end\{subfigure\}", "", body, flags=re.S)
    i = stripped.index("\\caption{") + len("\\caption")
    cap, _ = read_group(stripped, i)
    return re.sub(r"\s+", " ", cap).strip()


def split_items(body):
    parts = re.split(r"\\item(?![a-zA-Z])", body)
    out = []
    for p in parts[1:]:
        p = p.lstrip()
        label = None
        if p.startswith("["):
            j = p.index("]")
            label = p[1:j]
            p = p[j + 1:]
        out.append((label, re.sub(r"\s+", " ", p).strip()))
    return out


def parse_colspec(spec):
    """-> list of (align, width fraction or None, monospace)"""
    cols, i = [], 0
    mono = False
    centred = False
    while i < len(spec):
        c = spec[i]
        if c == ">" or c == "<":
            grp, j = read_group(spec, i + 1)
            if c == ">":
                mono = "ttfamily" in grp
                centred = "centering" in grp
            i = j
        elif c == "@":
            _, i = read_group(spec, i + 1)
        elif c in "lcr":
            cols.append((c, None, mono))
            mono = False
            centred = False
            i += 1
        elif c == "p":
            w, j = read_group(spec, i + 1)
            m = re.match(r"([\d.]+)\\linewidth", w)
            cols.append(("c" if centred else "l", float(m.group(1)) if m else None, mono))
            mono = False
            centred = False
            i = j
        else:
            i += 1
    return cols


def no_borders(tbl):
    tblPr = tbl._tbl.tblPr
    b = parse_xml(f'<w:tblBorders {nsdecls("w")}>' + "".join(
        f'<w:{e} w:val="nil"/>' for e in ("top", "left", "bottom", "right", "insideH", "insideV")) + "</w:tblBorders>")
    insert_ordered(tblPr, b, TBLPR_ORDER)


def zero_cell_margins(tbl):
    mar = parse_xml(f'<w:tblCellMar {nsdecls("w")}><w:left w:w="0" w:type="dxa"/><w:right w:w="0" w:type="dxa"/>'
                    f'</w:tblCellMar>')
    insert_ordered(tbl._tbl.tblPr, mar, TBLPR_ORDER)


def fixed_layout(tbl, widths_in):
    tblPr = tbl._tbl.tblPr
    lay = tblPr.find(qn("w:tblLayout"))
    if lay is None:
        lay = OxmlElement("w:tblLayout")
        insert_ordered(tblPr, lay, TBLPR_ORDER)
    lay.set(qn("w:type"), "fixed")
    tw = tblPr.find(qn("w:tblW"))
    if tw is None:
        tw = OxmlElement("w:tblW")
        insert_ordered(tblPr, tw, TBLPR_ORDER)
    tw.set(qn("w:type"), "dxa")
    tw.set(qn("w:w"), str(int(sum(widths_in) * 1440)))
    grid = tbl._tbl.tblGrid
    for gc, w in zip(grid.findall(qn("w:gridCol")), widths_in):
        gc.set(qn("w:w"), str(int(w * 1440)))


def cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    trPr.append(OxmlElement("w:cantSplit"))


def vcenter(cell):
    tcPr = cell._tc.get_or_add_tcPr()
    v = OxmlElement("w:vAlign")
    v.set(qn("w:val"), "center")
    insert_ordered(tcPr, v, TCPR_ORDER)


def cell_borders(cell, spec):
    tcPr = cell._tc.get_or_add_tcPr()
    b = OxmlElement("w:tcBorders")
    for edge in ("top", "bottom"):
        if edge in spec:
            e = OxmlElement("w:" + edge)
            e.set(qn("w:val"), "single")
            e.set(qn("w:sz"), str(spec[edge]))
            e.set(qn("w:color"), "000000")
            b.append(e)
    insert_ordered(tcPr, b, TCPR_ORDER)


def spacer(doc, pts):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(0)
    p.paragraph_format.line_spacing = Pt(pts)
    r = p.add_run("")
    r.font.size = Pt(2)


# =========================================================================== main
def main(finalize=True):
    src = read_source()
    body = src[src.index("\\chapter*{Abstract}"):src.index("\\end{document}")]
    blocks = parse_blocks(body)
    d = Doc(blocks)
    b = Builder(d, d.parsed)
    doc = b.run()
    doc.save(OUT)
    print("wrote", os.path.basename(OUT))
    if finalize:
        ps1 = os.path.join(HERE, "finalize_word.ps1")
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, OUT],
                           capture_output=True, text=True)
        print(r.stdout.strip())
        if r.returncode != 0:
            print(r.stderr.strip())
            sys.exit("Word finalisation failed")


if __name__ == "__main__":
    if "--out" in sys.argv:
        OUT = os.path.abspath(sys.argv[sys.argv.index("--out") + 1])
    main(finalize="--no-word" not in sys.argv)
