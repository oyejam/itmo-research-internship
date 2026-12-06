"""
tex2omml.py - convert LaTeX math into native Word equations (Office Math Markup Language).

LaTeX is parsed to MathML with latex2mathml, and the MathML tree is then rebuilt as OMML by the
code below, object by object, the way Word builds the same equation when it is typed in the
equation editor: fractions (m:f), scripts (m:sSub, m:sSup, m:sSubSup), n-ary operators with their
operand (m:nary), auto-sizing delimiters (m:d), matrices (m:m), accents (m:acc, m:bar), limits
below an operator (m:limLow) and multi-line equation arrays with alignment points (m:eqArr).
The result is an editable Word equation, not an image and not formatted text.

Public functions
    latex_to_omml(tex)       -> <m:oMath>
    aligned_to_omml(lines)   -> <m:oMath> holding one m:eqArr (lines are 'lhs & rhs')
    split_align(body)        -> list of lines of an align environment
"""
import re

from lxml import etree
import latex2mathml.converter as _l2m

M_NS = "http://schemas.openxmlformats.org/officeDocument/2006/math"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
XML_NS = "http://www.w3.org/XML/1998/namespace"
M = "{%s}" % M_NS
W = "{%s}" % W_NS
MATH_FONT = "Cambria Math"

NARY = {"\u2211", "\u220f", "\u222b", "\u222c", "\u222d", "\u222e", "\u22c3", "\u22c2", "\u2210"}
FUNC_LIMITS = {"min", "max", "lim", "sup", "inf", "limsup", "liminf"}
ACCENT = {"^": "\u0302", "\u02c6": "\u0302", "\u02d9": "\u0307", "\u00a8": "\u0308", "~": "\u0303",
          "\u2192": "\u20d7", "\u02dc": "\u0303", "\u02c7": "\u030c", "\u00b4": "\u0301", "`": "\u0300"}
BAR = {"\u00af", "\u203e", "_", "\u2015", "\u0305"}
STOP_OPS = set("+-=<>,;") | {"\u2212", "\u00b1", "\u2264", "\u2265", "\u2208", "\u2248", "\u2192", "\u2296", "\u2260",
                              "\u2261", "\u2209", "\u2282", "\u2286", "\u00d7"}
OPEN = {"(": ")", "[": "]", "{": "}"}
CLOSE = {v: k for k, v in OPEN.items()}


def _tag(n):
    return etree.QName(n).localname


def _text(n):
    return "".join(n.itertext())


# --------------------------------------------------------------------------- OMML builders
def _m(tag, *children, **attrs):
    e = etree.Element(M + tag)
    for k, v in attrs.items():
        e.set(M + k, v)
    for c in children:
        if c is not None:
            e.append(c)
    return e


def _extend(parent, items):
    for it in items:
        parent.append(it)
    return parent


def _wrpr():
    rpr = etree.Element(W + "rPr")
    f = etree.SubElement(rpr, W + "rFonts")
    f.set(W + "ascii", MATH_FONT)
    f.set(W + "hAnsi", MATH_FONT)
    return rpr


def _run(text, sty=None, nor=False):
    r = etree.Element(M + "r")
    if sty or nor:
        rp = etree.SubElement(r, M + "rPr")
        if nor:
            etree.SubElement(rp, M + "nor")
        if sty:
            s = etree.SubElement(rp, M + "sty")
            s.set(M + "val", sty)
    r.append(_wrpr())
    t = etree.SubElement(r, M + "t")
    t.text = text
    if text != text.strip() or nor:
        t.set("{%s}space" % XML_NS, "preserve")
    return r


def _run_key(r):
    rp = r.find(M + "rPr")
    return None if rp is None else etree.tostring(rp)


def _merge_runs(items):
    """join neighbouring runs with identical formatting, as Word does when typing"""
    out = []
    for it in items:
        if (out and it.tag == M + "r" and out[-1].tag == M + "r" and _run_key(it) == _run_key(out[-1])
                and it.find(M + "rPr") is None):
            out[-1].find(M + "t").text += it.find(M + "t").text
        else:
            out.append(it)
    return out


def _bold_decode(ch):
    c = ord(ch)
    if 0x1D400 <= c <= 0x1D419:
        return chr(ord("A") + c - 0x1D400), "b"
    if 0x1D41A <= c <= 0x1D433:
        return chr(ord("a") + c - 0x1D41A), "b"
    return ch, None


# --------------------------------------------------------------------------- conversion
def _is_fence(n):
    return _tag(n) == "mo" and n.get("fence") == "true"


def _conv_leaf(n):
    t = _tag(n)
    s = _text(n).strip()
    if t == "mn":
        return [_run(s)]
    if t == "mi":
        variant = n.get("mathvariant")
        out = []
        for ch in s:
            ch2, sty = _bold_decode(ch)
            if variant == "bold":
                sty = "b"
            elif variant == "normal":
                sty = "p"
            elif variant == "double-struck":
                sty = "p"
            elif len(s) > 1 and sty is None:
                sty = "p"
            elif "\u0391" <= ch2 <= "\u03a9" and sty is None:
                sty = "p"               # capital Greek letters are upright in LaTeX
            out.append(_run(ch2, sty))
        return out
    if t == "mo":
        if s == "-":
            s = "\u2212"
        if len(s) > 1 and s.isalpha():
            return [_run(s, "p")]
        return [_run(s)] if s else []
    if t == "mtext":
        txt = _text(n)
        if txt.strip() == "":
            return [_run("\u2004", nor=True)] if txt else []
        return [_run(txt, nor=True)]
    if t == "mspace":
        w = n.get("width", "0em")
        try:
            em = float(w.replace("em", ""))
        except ValueError:
            em = 0.0
        if em >= 1.5:
            return [_run("\u2003\u2003", nor=True)]
        if em >= 0.9:
            return [_run("\u2003", nor=True)]
        if em >= 0.4:
            return [_run("\u2004", nor=True)]
        return []
    return None


def _conv_node(n):
    """convert one MathML node (not a sequence) to a list of OMML elements"""
    t = _tag(n)
    leaf = _conv_leaf(n)
    if leaf is not None:
        return leaf
    kids = list(n)
    if t in ("mrow", "mstyle", "mpadded", "mphantom", "math", "semantics"):
        if (len(kids) >= 2 and _is_fence(kids[0]) and _is_fence(kids[-1])):
            return [_delim(_text(kids[0]).strip(), _text(kids[-1]).strip(), kids[1:-1])]
        return _conv_seq(kids)
    if t == "mfrac":
        num, den = kids[0], kids[1]
        return [_m("f", _m("fPr"), _m("num", *_conv_node(num)), _m("den", *_conv_node(den)))]
    if t == "msqrt":
        return [_m("rad", _m("radPr", _m("degHide", val="on")), _m("deg"), _m("e", *_conv_seq(kids)))]
    if t == "mroot":
        return [_m("rad", _m("radPr"), _m("deg", *_conv_node(kids[1])), _m("e", *_conv_node(kids[0])))]
    if t in ("msub", "msup", "msubsup"):
        return _scripts(t, kids)
    if t in ("munder", "mover", "munderover"):
        return _limits(t, kids)
    if t == "mtable":
        return [_matrix(kids)]
    if t in ("mtr", "mtd"):
        return _conv_seq(kids)
    # unknown element: fall back to its text so that nothing is silently lost
    s = _text(n).strip()
    return [_run(s)] if s else []


def _base_text(base):
    return _text(base).strip()


def _scripts(t, kids):
    base = kids[0]
    bt = _base_text(base)
    if bt in NARY and base is not None and _tag(base) == "mo":
        sub = kids[1] if t in ("msub", "msubsup") else None
        sup = kids[2] if t == "msubsup" else (kids[1] if t == "msup" else None)
        return [_nary(bt, sub, sup, "undOvr" if _DISPLAY[0] else "subSup")]
    if t == "msub" and bt in FUNC_LIMITS:
        return [_m("limLow", _m("limLowPr"), _m("e", _run(bt, "p")), _m("lim", *_conv_node(kids[1])))]
    e = _m("e", *_conv_node(base))
    if t == "msub":
        return [_m("sSub", _m("sSubPr"), e, _m("sub", *_conv_node(kids[1])))]
    if t == "msup":
        return [_m("sSup", _m("sSupPr"), e, _m("sup", *_conv_node(kids[1])))]
    return [_m("sSubSup", _m("sSubSupPr"), e, _m("sub", *_conv_node(kids[1])), _m("sup", *_conv_node(kids[2])))]


def _limits(t, kids):
    base = kids[0]
    bt = _base_text(base)
    if bt in NARY:
        sub = kids[1] if t in ("munder", "munderover") else None
        sup = kids[2] if t == "munderover" else (kids[1] if t == "mover" else None)
        return [_nary(bt, sub, sup, "undOvr")]
    if t == "mover":
        acc = _text(kids[1]).strip()
        if acc in BAR:
            return [_m("bar", _m("barPr", _m("pos", val="top")), _m("e", *_conv_node(base)))]
        if acc in ACCENT:
            return [_m("acc", _m("accPr", _m("chr", val=ACCENT[acc])), _m("e", *_conv_node(base)))]
        return [_m("limUpp", _m("limUppPr"), _m("e", *_conv_node(base)), _m("lim", *_conv_node(kids[1])))]
    if t == "munder":
        return [_m("limLow", _m("limLowPr"), _m("e", *_conv_node(base)), _m("lim", *_conv_node(kids[1])))]
    return [_m("limLow", _m("limLowPr"),
               _m("e", _m("limUpp", _m("limUppPr"), _m("e", *_conv_node(base)), _m("lim", *_conv_node(kids[2])))),
               _m("lim", *_conv_node(kids[1])))]


def _nary(chr_, sub, sup, loc):
    pr = _m("naryPr", _m("chr", val=chr_), _m("limLoc", val=loc), _m("grow", val="1"),
            _m("subHide", val="off" if sub is not None else "on"),
            _m("supHide", val="off" if sup is not None else "on"))
    e = _m("nary", pr,
           _m("sub", *(_conv_node(sub) if sub is not None else [])),
           _m("sup", *(_conv_node(sup) if sup is not None else [])),
           _m("e"))
    return e


def _delim(beg, end, inner_nodes):
    pr = _m("dPr", _m("begChr", val=beg), _m("endChr", val=end), _m("grow", val="1"))
    return _m("d", pr, _m("e", *_conv_seq(inner_nodes)))


def _matrix(rows):
    ncol = max((len(list(r)) for r in rows), default=1)
    body = []
    for r in rows:
        mr = _m("mr")
        for c in list(r):
            mr.append(_m("e", *_conv_seq(list(c))))
        body.append(mr)
    has_frac = any(mr.iter(M + "f") for mr in body)
    pr = _m("mPr", _m("plcHide", val="on"), *([_m("rSpRule", val="2")] if has_frac else []),
            _m("mcs", _m("mc", _m("mcPr", _m("count", val=str(ncol)), _m("mcJc", val="center")))))
    return _extend(_m("m", pr), body)


def _group_brackets(nodes):
    """pair up typed ( ) and [ ] so that they become auto-sizing delimiters, as Word does while typing"""
    items = []            # list of ("n", node) or ("d", beg, end, inner_nodes)
    stack = []            # (open_char, position in items)
    for n in nodes:
        txt = _text(n).strip() if _tag(n) == "mo" else None
        if txt in OPEN and len(txt) == 1:
            stack.append((txt, len(items)))
            items.append(("n", n))
        elif txt in CLOSE and len(txt) == 1 and stack and stack[-1][0] == CLOSE[txt]:
            o, pos = stack.pop()
            inner = [x[1] if x[0] == "n" else x for x in items[pos + 1:]]
            del items[pos:]
            items.append(("d", o, txt, inner))
        else:
            items.append(("n", n))
    return items


def _conv_item(it):
    if it[0] == "n":
        return _conv_node(it[1])
    _, beg, end, inner = it
    return [_m("d", _m("dPr", _m("begChr", val=beg), _m("endChr", val=end), _m("grow", val="1")),
               _m("e", *_conv_items(_regroup(inner))))]


def _regroup(inner):
    out = []
    for x in inner:
        out.append(("n", x) if not isinstance(x, tuple) else x)
    return out


def _is_nary_item(it):
    if it[0] != "n":
        return False
    n = it[1]
    t = _tag(n)
    kids = list(n)
    if t in ("msub", "msup", "msubsup", "munder", "mover", "munderover") and kids:
        return _tag(kids[0]) == "mo" and _base_text(kids[0]) in NARY
    return False


def _stops_operand(it):
    if it[0] == "d":
        return False
    n = it[1]
    t = _tag(n)
    if t in ("mtext", "mspace"):
        return True
    if t == "mo":
        s = _text(n).strip()
        return s in STOP_OPS
    return False


def _conv_items(items):
    out = []
    i = 0
    while i < len(items):
        it = items[i]
        conv = _conv_item(it)
        if _is_nary_item(it) and conv and conv[0].tag == M + "nary":
            j = i + 1
            operand = []
            while j < len(items) and not _stops_operand(items[j]):
                operand.extend(_conv_item(items[j]))
                j += 1
                # a script directly after an operand term still belongs to it (handled by the node itself)
            e = conv[0].find(M + "e")
            _extend(e, _merge_runs(operand))
            out.extend(conv)
            i = j
            continue
        out.extend(conv)
        i += 1
    return out


def _conv_seq(nodes):
    items = _group_brackets(list(nodes))
    return _merge_runs(_conv_items(items))


def _parse(tex):
    return etree.fromstring(_l2m.convert(preprocess(tex)).encode("utf-8"))


_SIUNIT = {r"\degree": r"^{\circ}", r"\percent": r"\%"}


def _si(m):
    num, unit = m.group(1), m.group(2)
    unit = _SIUNIT.get(unit, unit)
    if unit.startswith("^"):
        return num + unit
    return num + r"\ \mathrm{" + unit + "}"


def preprocess(tex):
    t = tex
    t = re.sub(r"\\SI\{([^}]*)\}\{((?:[^{}]|\{[^}]*\})*)\}", _si, t)
    t = t.replace(r"\R", r"\mathbb{R}")
    t = re.sub(r"\\bm\b", r"\\mathbf", t)
    t = t.replace(r"\tfrac", r"\frac").replace(r"\dfrac", r"\frac")
    t = re.sub(r"\\textstyle\s*", "", t)
    t = re.sub(r"\\\\\[[^\]]*\]", r"\\\\", t)
    t = t.replace(r"\!", "")
    t = re.sub(r"\\mbox\{", r"\\text{", t)
    t = re.sub(r"\\(?:big|Big|bigg|Bigg)l?\s*([(\[])", r"\\left\1", t)
    t = re.sub(r"\\(?:big|Big|bigg|Bigg)r?\s*([)\]])", r"\\right\1", t)
    t = re.sub(r"\\(?:big|Big|bigg|Bigg)l?r?\s*\|", "|", t)
    t = re.sub(r"\\[;:]", r"\\ ", t)
    t = t.replace(r"\ominus", "\u2296")
    return t.strip()


_DISPLAY = [False]          # display equations put the limits of sums above and below, as LaTeX does


def latex_to_omml(tex, display=False):
    _DISPLAY[0] = display
    root = _parse(tex)
    omath = etree.Element(M + "oMath", nsmap={"m": M_NS, "w": W_NS})
    _extend(omath, _conv_node(root))
    return omath


def _amp_run():
    r = etree.Element(M + "r")
    t = etree.SubElement(r, M + "t")
    t.text = "&"
    return r


def aligned_to_omml(lines):
    _DISPLAY[0] = True
    omath = etree.Element(M + "oMath", nsmap={"m": M_NS, "w": W_NS})
    arr = etree.SubElement(omath, M + "eqArr")
    etree.SubElement(arr, M + "eqArrPr")
    for ln in lines:
        e = etree.SubElement(arr, M + "e")
        for i, part in enumerate(ln.split("&")):
            if i:
                e.append(_amp_run())
            part = part.strip()
            if part.endswith("\\"):                  # a control space such as '\ ' at the end of a part
                part = part[:-1].strip()
            if part:
                _extend(e, _conv_node(_parse(part)))
    return omath


def split_align(body):
    rows = re.split(r"\\\\(?:\[[^\]]*\])?", body)
    return [r.strip() for r in rows if r.strip()]
