r"""Rewrite a manuscript written in the RSC journal template (article class, two columns,
natbib [super,sort&compress,comma], rsc.bst) into LaTeX that pandoc converts cleanly to docx.
The RSC counterpart of prep_achemso.py, whose table, equation, citation and bibliography code
it shares (rsc.bst writes the same mciteplus .bbl as achemso.bst).

Numbers for sections, floats, equations and citations are taken from the LaTeX run (STEM.aux,
STEM.bbl) so the Word file matches the compiled PDF. What the template prints, and the Word file
copies:
  - front matter from the template's \twocolumn[...] title block: \LARGE{\textbf{title}},
    \large{authors with \textit{$^{a}$} marks}, \normalsize{abstract} (no "Abstract" heading),
    and every \footnotetext (affiliations, E-mail, ESI note) as an italic affiliation line;
  - headings "1 Title", "1.1 Title", "1.1.1 Title" (\setcounter{secnumdepth}{5});
  - captions "Fig. N text" and "Table N text" with bold labels (\figurename{Fig.}~);
  - superscript citations where they are written (no natmove), "1,2" and "1-4";
  - a reference list "1<tab>A. Name, ..." (\@biblabel{#1}), under \refname;
  - tabular* with \extracolsep{\fill} as a plain tabular; "\hline\\[-0.1em]" spacing rows dropped;
  - list macros with two arguments set as \makebox[w][l]{#1}#2 (e.g. a \nomen{symbol}{meaning}
    nomenclature) as paragraphs with a tab at w and a hanging indent (tabbed_list.py).
Warns about the template's own placeholder text (e.g. the "Additional footnotes to the title and
authors" footnote), which the user should remove or replace.

usage: python3 prep_rsc.py BUILD_DIR STEM OUT.tex EQNUMS.json [CITES.json]
  BUILD_DIR must contain STEM.tex, STEM.aux, STEM.bbl and png/STEM_figs.json (render_figs_rsc.py).
  Also writes BUILD_DIR/STEM_post.opts (options for post.py), STEM_tables.json (rules of each
  table) and STEM_finish.opts (options for tabbed_list.py).
"""
import argparse
import json
import os
import re
import subprocess
import sys

ap = argparse.ArgumentParser()
ap.add_argument("build"); ap.add_argument("stem"); ap.add_argument("out_tex"); ap.add_argument("out_eq")
ap.add_argument("cites", nargs="?")
ap.add_argument("--sections", choices=["auto", "on", "off"], default="auto")
ap.add_argument("--numbered", choices=["auto", "on", "off"], default="auto")
ap.add_argument("--prefix", default="auto")
args = ap.parse_args()
build, stem = args.build, args.stem
endnote = json.load(open(args.cites, encoding="utf8")) if args.cites else None
warnings = []


def warn(msg):
    warnings.append(msg)
    print("WARNING:", msg, file=sys.stderr)


def read(name):
    with open(os.path.join(build, name), encoding="utf8") as f:
        return f.read()


def group(s, i):
    """s[i] == '{' -> (content, index after the matching '}')."""
    assert s[i] == "{", (s[i:i + 40])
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
    raise ValueError("unbalanced braces near: " + s[i:i + 60])


def skip_ws(s, i):
    while i < len(s) and s[i] in " \t\n":
        i += 1
    return i


def strip_comments(src):
    out = []
    for line in src.split("\n"):
        m = re.search(r"(?<!\\)%", line)
        if m is None:
            out.append(line + "\n")
            continue
        before = line[:m.start()]
        if before.strip() == "":
            continue  # comment-only line: TeX produces nothing, not even a blank line (= paragraph break)
        out.append(before)
    return "".join(out)


src = strip_comments(read(stem + ".tex"))
aux = read(stem + ".aux")
bbl = read(stem + ".bbl") if os.path.exists(os.path.join(build, stem + ".bbl")) else ""

labels = dict(re.findall(r"\\newlabel\{([^}]+)\}\{\{([^}]*)\}", aux))
bibnum = {k: int(v) for k, v in re.findall(r"\\bibcite\{([^}]+)\}\{\{(\d+)\}", aux)}
# natbib: \bibcite{key}{{num}{year}{{short authors}}{{long authors}}} -> what \citeauthor prints
bibauthor = {}
for m in re.finditer(r"\\bibcite\{([^}]+)\}\{", aux):
    fields, i = [], m.end()
    while i < len(aux) and aux[i] == "{" and len(fields) < 3:
        v, i = group(aux, i)
        fields.append(v)
    if len(fields) == 3:
        bibauthor[m.group(1)] = re.sub(r"^\{(.*)\}$", r"\1", fields[2], flags=re.S)

pre, rest = src.split("\\begin{document}", 1)
body = rest.split("\\end{document}", 1)[0]

# ---------------------------------------------------------------- class settings (RSC template)
journal, manuscript = "rsc", "article"
sections_on, numbered, abstract_on = True, True, True     # \setcounter{secnumdepth}{5}: "1 Title", "1.1 Title"
cite_mode = "super"                                       # natbib [super,sort&compress,comma], no natmove
ITALIC_NUMS, CITE_PREFIX = False, ""
LABEL_MARK = "N"                                          # \renewcommand\@biblabel[1]{#1}
PAGE_PREFIX, SEC_PREFIX, EQ_PREFIX = "", "", ""
suppinfo = False


def float_prefix(kind):
    return "" if args.prefix in ("auto", "none") else args.prefix


# ---------------------------------------------------------------- macros (also with arguments)
macros, argmacros = {}, {}
for m in re.finditer(r"\\(?:re)?newcommand\*?\{?\\([A-Za-z]+)\}?", pre):
    j = skip_ws(pre, m.end())
    nargs = 0
    if pre[j] == "[":
        k = pre.index("]", j)
        nargs, j = int(pre[j + 1:k]), skip_ws(pre, k + 1)
    if pre[j] != "{":
        continue
    val, _ = group(pre, j)
    if nargs:
        argmacros[m.group(1)] = (nargs, val)
    elif not m.group(1).startswith("the"):  # \thefigure etc. are counters, not text macros
        macros[m.group(1)] = val.replace("\\xspace", "")
# list macros: \newcommand{\nomen}[2]{\par\noindent\hangindent=1.7cm\makebox[1.7cm][l]{#1}#2\par}
UNITS_TW = {"cm": 567, "mm": 56.7, "in": 1440, "pt": 20, "em": 240}
tabbed = {}
for name, (nargs, val) in list(argmacros.items()):
    mb = re.search(r"\\makebox\[\s*([\d.]+)\s*(cm|mm|in|pt|em)\s*\]\[l\]\{#1\}\s*#2", val)
    if nargs == 2 and mb:
        tabbed[name] = round(float(mb.group(1)) * UNITS_TW[mb.group(2)])
        argmacros.pop(name)


def expand_macros(t):
    for _ in range(3):
        for name, val in macros.items():
            t = re.sub(r"\\%s(?![A-Za-z])(\{\})?" % name, lambda m: val, t)
    for name, (nargs, val) in argmacros.items():
        out, pos = [], 0
        for m in re.finditer(r"\\%s(?![A-Za-z])" % name, t):
            if m.start() < pos:
                continue
            i, vals = m.end(), []
            for _ in range(nargs):
                j = skip_ws(t, i)
                if j >= len(t) or t[j] != "{":   # single-token argument
                    vals.append(t[j]); i = j + 1
                else:
                    a, i = group(t, j)
                    vals.append(a)
            rep = val
            for n, a in enumerate(vals, 1):
                rep = rep.replace("#%d" % n, a)
            out.append(t[pos:m.start()] + rep)
            pos = i
        out.append(t[pos:])
        t = "".join(out)
    return t


# ---------------------------------------------------------------- front matter (RSC template)
def marks(t):
    t = re.sub(r"\\textit\{\$\^\{([^{}$]*)\}\$\}", r"\\textsuperscript{\\textit{\1}}", t)   # \textit{$^{a}$}
    t = re.sub(r"\$\^\{?\\ast\}?\$", "\\\\textsuperscript{\u2217}", t)                         # $^{\ast}$
    t = re.sub(r"\$\^\{?\\dag\}?\$", "\\\\textsuperscript{\u2020}", t)
    t = re.sub(r"\$\^\{?\\ddag\}?\$", "\\\\textsuperscript{\u2021}", t)
    t = re.sub(r"\$\^\{([^{}$]*)\}\$", r"\\textsuperscript{\1}", t)
    t = re.sub(r"\\dag(?![A-Za-z])\s*~?", "\u2020 ", t).replace("\\ddag", "\u2021")
    return re.sub(r"\s+", " ", t).strip()


tc = re.search(r"\\twocolumn\s*\[", body)
if not tc:
    sys.exit("RSC template: no \\twocolumn[...] title block")
depth, j = 0, tc.end() - 1                      # the [...] argument (it holds \includegraphics[..], \\[1ex])
while j < len(body):
    c = body[j]
    if c == "\\":
        j += 2
        continue
    if c == "[":
        depth += 1
    elif c == "]":
        depth -= 1
        if depth == 0:
            break
    j += 1
block, body = body[tc.end():j], body[j + 1:]


def arg_after(pat, s, what):
    m = re.search(pat, s)
    if not m:
        sys.exit(f"RSC template: {what} not found in the title block")
    return group(s, m.end() - 1)[0]


title = arg_after(r"\\LARGE\s*\{\s*\\textbf\s*\{", block, "title (\\LARGE{\\textbf{...}})")
authors_tex = arg_after(r"\\noindent\s*\\large\s*\{", block, "authors (\\noindent\\large{...})")
abstract = arg_after(r"\\noindent\s*\\normalsize\s*\{", block, "abstract (\\noindent\\normalsize{...})")
title = re.sub(r"\$\^\{?\\dag\}?\$|\\dag(?![A-Za-z])", "\\\\textsuperscript{\u2020}", title)
affs, out_, pos_ = [], [], 0
for m in re.finditer(r"\\footnotetext\s*(\[[^\]]*\])?\s*\{", body):   # title/author footnotes
    a, end = group(body, m.end() - 1)
    out_.append(body[pos_:m.start()])
    pos_ = end
    a = a.strip()
    if re.search(r"Additional footnotes to the title and authors|details of any supplementary information available", a):
        warn("the RSC template's placeholder footnote is still in the source (%s...): left out; "
             "tell the user (remove it, or replace it with the real ESI note)" % re.sub(r"\s+", " ", a)[:60])
        continue
    inner = re.fullmatch(r"\\textit\{(.*)\}", a, re.S)
    affs.append("\\textit{%s}" % marks(inner.group(1)).replace("~", " ", 1) if inner else marks(a))
body = "".join(out_) + body[pos_:]
if "\u2020" in title and not any("\u2020" in x for x in affs):
    title = title.replace("\\textsuperscript{\u2020}", "")        # its footnote was the placeholder: no mark
# what the template sets after the title block: fonts, an empty \section*{} for spacing
body = re.sub(r"\\renewcommand\*?\\rmdefault\{[^}]*\}|\\(normalfont|upshape|rmfamily)(?![A-Za-z])", "", body)
body = re.sub(r"\\section\*\{\s*\}", "", body)
body = re.sub(r"\\hline\s*\\\\\s*\[[^\]]*\]", r"\\hline", body)  # \hline\\[-0.1em]: spacing row, no content
authors = [x for x in re.split(r",|\band\b", re.sub(r"\\textit\{[^{}]*\}|\$[^$]*\$", "", authors_tex)) if x.strip()]
alts, affils = [], affs
front = ["\\begin{fmauthors}\n" + marks(authors_tex) + "\n\\end{fmauthors}"]
if affs:
    front.append("\\begin{fmaffils}\n" + "\n\n".join(affs) + "\n\\end{fmaffils}")
front.append(re.sub(r"\s*\n\s*", " ", abstract.strip()))
REFNAME = "References"
for m in re.finditer(r"\\renewcommand\*?\s*\{?\\refname\}?\s*\{", src):
    REFNAME = group(src, m.end() - 1)[0].strip()                 # e.g. "Notes and references"
toc_fig, toc_at_end, ALWAYS = None, True, "ZZACSHEADING"


def toc_block(heading_prefix=""):
    return ""


def tex_file(name):
    for p in (name, name + ".tex"):
        if os.path.isfile(os.path.join(build, p)):
            return p
    return None


def resolve_inputs(t):
    """\\IfFileExists{f}{yes}{no} as LaTeX decides it in the build folder, then \\input{f} inlined."""
    for _ in range(5):
        out, pos, changed = [], 0, False
        for m in re.finditer(r"\\IfFileExists\s*\{", t):
            if m.start() < pos:
                continue
            f, i = group(t, m.end() - 1)
            yes, i = group(t, skip_ws(t, i))
            no, i = group(t, skip_ws(t, i))
            out.append(t[pos:m.start()] + (yes if tex_file(f.strip()) else no))
            pos, changed = i, True
        t = "".join(out) + t[pos:]

        def inline(m):
            f = tex_file(m.group(1).strip())
            if f is None:
                warn(f"\\input{{{m.group(1)}}}: file not found in the build folder")
                return m.group(0)
            return strip_comments(read(f))
        t, n = re.subn(r"\\(?:input|include)\{([^}]+)\}", inline, t)
        if not changed and not n:
            break
    return t


doc = "\n\n".join(front) + "\n\n" + body
doc = resolve_inputs(doc)
doc = re.sub(r"\\begin\{tabular\*\}\{[^{}]*\}\{@\{\\extracolsep\{\\fill\}\}", r"\\begin{tabular}{", doc)   # tabular*: plain tabular
doc = re.sub(r"\\begin\{tabular\*\}\{[^{}]*\}", r"\\begin{tabular}", doc)
doc = doc.replace("\\end{tabular*}", "\\end{tabular}")
doc = re.sub(r"\\hline\s*\\\\\s*\[[^\]]*\]", r"\\hline", doc)
doc = re.sub(r"\\AA(?![A-Za-z])(\{\})?", "\u00c5", doc)          # also inside \text{} in math
doc = re.sub(r"\\linelabel\{[^}]*\}", "", doc)                    # lineno
doc = re.sub(r"\\linenumbers(?![A-Za-z])|\\balance(?![A-Za-z])", "", doc)
doc = re.sub(r"\\vspace\*?\{[^}]*\}", "", doc)


def tabbed_item(name):
    def conv(m):
        a, i = group(doc_n[0], m.end() - 1)
        b, i = group(doc_n[0], skip_ws(doc_n[0], i))
        return "\n\n\\begin{tabbedlist}\n%s ZZTAB %s\n\\end{tabbedlist}\n\n" % (a, b), i
    return conv


for name in tabbed:
    doc_n, out, pos = [doc], [], 0
    for m in re.finditer(r"\\%s\s*\{" % name, doc):
        if m.start() < pos:
            continue
        r_, end = tabbed_item(name)(m)
        out.append(doc[pos:m.start()] + r_)
        pos = end
    out.append(doc[pos:])
    doc = "".join(out)
doc = re.sub(r"\\noindent\s*\\textbf\{([^{}]*)\}\s*\\par", r"\\textbf{\1}\n\n", doc)   # bold run-in list headings
doc = expand_macros(doc)
title = expand_macros(title)

# ---------------------------------------------------------------- floats with pictures (render_figs_achemso.py)
with open(os.path.join(build, "png", stem + "_figs.json")) as f:
    figs = json.load(f)
FLOAT_NAMES = {"figure": "Fig.", "scheme": "Scheme", "chart": "Chart", "graph": "Graph"}
counters = {k: 0 for k in list(FLOAT_NAMES) + ["table"]}
fig_seq = [0]


def caption_of(env):
    m = re.search(r"\\caption(?![A-Za-z])\s*(\[[^\]]*\])?", env)
    if not m:
        return None
    cap, _ = group(env, skip_ws(env, m.end()))
    return cap


def convert_float(m):
    kind, env = m.group(1), m.group(2)
    counters[kind] += 1
    num = float_prefix(kind) + str(counters[kind])
    fig = figs[fig_seq[0]]
    fig_seq[0] += 1
    for l in re.findall(r"\\label\{([^}]+)\}", env):
        if labels.get(l) != num and not labels.get(l, "").startswith(num):
            warn(f"{kind} label {l}: aux says {labels.get(l)}, sequential count {num}")
    cap = caption_of(env)
    if cap is None:
        warn(f"{kind} {num} has no caption")
        cap = ""
    cap = re.sub(r"\\label\{[^}]+\}", "", cap).strip()
    return ("\\begin{figure}\n\\centering\n\\includegraphics[width=%.3fin]{png/%s.png}"
            "\n\\caption{\\textbf{%s %s} %s}\n\\end{figure}" % (fig["width_in"], fig["name"], FLOAT_NAMES[kind], num, cap))


doc = re.sub(r"\\begin\{(figure|scheme|chart|graph)\*?\}(?:\[[^\]]*\])?(.*?)\\end\{\1\*?\}", convert_float, doc, flags=re.S)
if fig_seq[0] != len(figs):
    warn(f"{fig_seq[0]} picture floats but {len(figs)} rendered figures")

# ---------------------------------------------------------------- tables (booktabs, optionally threeparttable)


def tnote(t):
    return re.sub(r"\\tnote\{([^}]*)\}", r"\\textsuperscript{\\textit{\1}}", t)


def convert_table(m):
    counters["table"] += 1
    env = m.group(1)
    num = float_prefix("table") + str(counters["table"])
    for l in re.findall(r"\\label\{([^}]+)\}", env):
        if labels.get(l) != num:
            warn(f"table label {l}: aux says {labels.get(l)}, sequential count {num}")
    cap = caption_of(env) or ""
    cap = re.sub(r"\s+", " ", tnote(re.sub(r"\\label\{[^}]+\}", "", cap))).strip()
    tabs = list(re.finditer(r"\\begin\{tabular\}", env))
    if len(tabs) != 1:
        warn(f"table {num}: {len(tabs)} tabular environments; passed to pandoc unchanged")
        table_rules.extend([None] * len(tabs))
        return m.group(0)
    spec, si = group(env, tabs[0].end())
    rows = env[si:env.index("\\end{tabular}")]
    rules = rules_of(rows)
    sep = re.search(r"\\setlength\s*\{?\\tabcolsep\}?\s*\{\s*([\d.]+)\s*pt\s*\}", env[:tabs[0].start()])
    if sep:
        rules["colsep_pt"] = float(sep.group(1))   # \setlength{\tabcolsep}{3pt}: Word cell margins
    table_rules.append(rules)
    rows = re.sub(r"\\(addlinespace|cmidrule)(\([^)]*\))?(\[[^\]]*\])?(\{[^}]*\})?", "", tnote(rows))
    rows = re.sub(r"\\cline\{[^}]*\}", "", rows)
    # RSC: "0.908 $\pm$ 0.007" in an 8-column table: one unbreakable value, as in the PDF
    rows = re.sub(r"\s*\$\\pm\$\s*", "\u00a0\u00b1\u00a0", rows)
    # indents such as "\quad on them": a literal em space, which pandoc keeps at the start of a cell
    rows = re.sub(r"\\qquad(?![A-Za-z])\s*", "\u2003\u2003", rows)
    rows = re.sub(r"\\quad(?![A-Za-z])\s*", "\u2003", rows)
    notes = []
    # text set below the tabular without threeparttable (e.g. "$^a$ Measured at 298 K."):
    # full-width notes, centred as achemso sets the float
    foot = env[env.index("\\end{tabular}") + len("\\end{tabular}"):]
    foot = re.sub(r"\\(footnotesize|small|scriptsize|centering|par|medskip|smallskip|bigskip)(?![A-Za-z])", "", foot)
    foot = re.sub(r"\\(vspace|setlength)\*?\{[^}]*\}(\{[^}]*\})?|\\label\{[^}]*\}", "", foot)
    foot = re.sub(r"\\begin\{tablenotes\}.*?\\end\{tablenotes\}", "", foot, flags=re.S)
    foot = [re.sub(r"\s+", " ", p).strip() for p in re.split(r"\n\s*\n", foot)]
    foot = [p for p in foot if p and not re.fullmatch(r"\\end\{threeparttable\}", p)]
    nm = re.search(r"\\begin\{tablenotes\}(?:\[[^\]]*\])?(.*?)\\end\{tablenotes\}", env, re.S)
    if nm:
        for tag, txt in re.findall(r"\\item(?:\[([^\]]*)\])?(.*?)(?=\\item|$)", nm.group(1), re.S):
            txt = re.sub(r"\\(footnotesize|small|scriptsize)(?![A-Za-z])", "", txt)
            txt = re.sub(r"\s+", " ", txt).strip()
            notes.append(("\\textsuperscript{\\textit{%s}} " % tag if tag else "") + txt)
    out = ("\\begin{table}\n\\caption{\\textbf{Table %s} %s}\n\\begin{tabular}{%s}%s\\end{tabular}\n\\end{table}\n"
           % (num, cap, spec, rows))
    if notes:
        out += "\n\\begin{tablenotes}\n" + "\n\n".join(notes) + "\n\\end{tablenotes}\n"
    if foot:
        out += "\n\\begin{tablefoot}\n" + "\n\n".join(foot) + "\n\\end{tablefoot}\n"
    return out


def rules_of(rows):
    """Rules inside a tabular, for post.py: {"top", "bottom": "thick"|"thin"|None,
    "mid": [[after_row, first_col, last_col], ...]} (rows and columns from 0; last_col -1 = all)."""
    toks = re.finditer(r"\\(toprule|midrule|bottomrule|hline)(?:\[[^\]]*\])?|\\(cline|cmidrule)(?:\([^)]*\))?(?:\[[^\]]*\])?"
                       r"\{(\d+)-(\d+)\}|(?<!\\)\\\\(?:\[[^\]]*\])?", rows)
    n, mid, top, last_rule, pending = 0, [], None, None, []
    for t in toks:
        if t.group(0).startswith("\\\\"):
            n += 1
            pending = []
            continue
        kind = t.group(1) or t.group(2)
        weight = "thick" if kind in ("toprule", "bottomrule") else "thin"
        if n == 0:
            top = weight
            continue
        if kind in ("cline", "cmidrule"):
            rule = [n - 1, int(t.group(3)) - 1, int(t.group(4)) - 1]
        else:
            rule = [n - 1, 0, -1]
        mid.append(rule)
        pending.append(rule)
        last_rule = weight
    # rules after the last row are the bottom rule, not a rule under that row
    bottom = None
    if pending:
        for r in pending:
            mid.remove(r)
        bottom = last_rule
    return {"top": top, "bottom": bottom, "mid": mid}


table_rules = []


doc = re.sub(r"\\begin\{table\*?\}(?:\[[^\]]*\])?(.*?)\\end\{table\*?\}", convert_table, doc, flags=re.S)

# ---------------------------------------------------------------- equations
eqnums = []


def convert_eq(m):
    n = EQ_PREFIX + str(len(eqnums) + 1)
    inner = m.group(1)
    for l in re.findall(r"\\label\{([^}]+)\}", inner):
        if labels.get(l) != n:
            warn(f"equation label {l}: aux says {labels.get(l)}, sequential count {n}")
    inner = re.sub(r"\\label\{[^}]+\}", "", inner).strip()
    eqnums.append(n)
    return "\n\\[\n" + inner + "\n\\]\n"


doc = re.sub(r"\\begin\{equation\}(.*?)\\end\{equation\}", convert_eq, doc, flags=re.S)
if re.search(r"\\begin\{(align|eqnarray|gather|multline|equation\*)", doc) or "\\[" in body:
    warn("other display-math environments present; numbering list may not line up")

# ---------------------------------------------------------------- headings
sec = [0, 0, 0]


def convert_heading(m):
    level = {"section": 0, "subsection": 1, "subsubsection": 2}[m.group(1)]
    text, end = group(doc_ref[0], m.end() - 1)
    text_labels = re.findall(r"\\label\{([^}]+)\}", text)
    text = re.sub(r"\\label\{[^}]+\}", "", text).strip()
    if text.startswith(ALWAYS):
        return "\\section*{%s}" % text[len(ALWAYS):], end
    if not sections_on:
        return "", end                                   # \SectionsOff: no heading in the PDF
    if m.group(2) or not numbered:
        return "\\%s*{%s}" % (m.group(1), text), end
    sec[level] += 1
    for k in range(level + 1, 3):
        sec[k] = 0
    num = SEC_PREFIX + ".".join(str(c) for c in sec[:level + 1])
    for l in text_labels:
        if labels.get(l) != num:
            warn(f"section label {l}: aux says {labels.get(l)}, computed {num}")
    return "\\%s*{%s %s}" % (m.group(1), num, text), end   # achemso numbering: "1 Title", no dot


doc_ref = [doc]
out, pos = [], 0
for m in re.finditer(r"\\(section|subsection|subsubsection)(\*?)\{", doc):
    if m.start() < pos:
        continue
    rep, end = convert_heading(m)
    out.append(doc[pos:m.start()] + rep)
    pos = end
out.append(doc[pos:])
doc = "".join(out)

# ---------------------------------------------------------------- citations
def citelink(n):
    num = CITE_PREFIX + str(n)
    return "\\hyperlink{bib%d}{%s}" % (n, "\\textit{%s}" % num if ITALIC_NUMS else num)


def compress(nums):
    nums = sorted(set(nums))
    parts, i = [], 0
    while i < len(nums):
        j = i
        while j + 1 < len(nums) and nums[j + 1] == nums[j] + 1:
            j += 1
        if j - i >= 2:
            parts.append(f"{citelink(nums[i])}--{citelink(nums[j])}")
        else:
            parts.extend(citelink(n) for n in nums[i:j + 1])
        i = j + 1
    return (", " if cite_mode == "round" else ",").join(parts)


def tex_escape(t):
    return re.sub(r"([&%#_$])", r"\\\1", t)


def endnote_cite(keys):
    """{Author, Year #Rec;...}: EndNote's unformatted citation, resolved by Update Citations."""
    keys = sorted(keys, key=lambda k: bibnum.get(k, 0))
    return "\\{" + ";".join(tex_escape("%s, %s #%s" % (endnote[k]["author"], endnote[k]["year"], endnote[k]["rec"]))
                            for k in keys) + "\\}"


def cite_text(keys):
    if endnote is not None:
        for k in keys:
            if k not in endnote:
                warn(f"citation {k} has no EndNote record")
        return endnote_cite([k for k in keys if k in endnote])
    nums = []
    for k in keys:
        if k in bibnum:
            nums.append(bibnum[k])
        else:
            warn(f"citation {k} not in aux")
    inner = compress(nums) if nums else "?"
    if cite_mode == "super":
        return "\\textsuperscript{%s}" % inner
    if cite_mode == "super-round":
        return "\\textsuperscript{(%s)}" % inner
    return "(%s)" % inner


def cite(m):
    pre_ws, cmd, keys, punct = m.group(1), m.group(2), m.group(3), m.group(4) or ""
    keys = [k.strip() for k in keys.split(",") if k.strip()]
    if cmd == "citenum":   # a plain number; with EndNote there is no #bibN bookmark to link to
        link = (lambda n: CITE_PREFIX + str(n)) if endnote is not None else citelink
        nums = ", ".join(link(bibnum[k]) if k in bibnum else "?" for k in keys)
        return pre_ws + nums + punct
    if cmd not in ("cite", "citep"):
        warn(f"\\{cmd} converted like \\cite")
    if cite_mode in ("super", "super-round"):
        # natbib superscripts drop the space before them; natmove moves them after . , ; :
        return cite_text(keys) + punct                  # RSC: no natmove; natbib \\unskip drops the space
    return pre_ws + cite_text(keys) + punct


def citeauthor(m):
    keys = [k.strip() for k in m.group(1).split(",") if k.strip()]
    for k in keys:
        if k not in bibauthor:
            warn(f"\\citeauthor{{{k}}}: not in aux")
    return ", ".join(bibauthor.get(k, "?") for k in keys)


doc = re.sub(r"\\citeauthor\{([^}]+)\}", citeauthor, doc)
if re.search(r"\\(citeauthor\*|citeyear|citealt|Citeauthor)", doc):
    warn("\\citeauthor*, \\citeyear, \\citealt or \\Citeauthor present: not converted, check by hand")
doc_ref = [doc]
doc = re.sub(r"(\s*)\\(cite|citep|citet|citenum)\*?\{([^}]+)\}([.,;:])?", cite, doc)


def ref(m):
    k = ("sub@" if m.group(1) == "subref" else "") + m.group(2)
    if k not in labels:
        warn(f"reference {k} not in aux")
        return "??"
    return "(%s)" % labels[k] if m.group(1) == "eqref" else labels[k]


doc = re.sub(r"\\(subref|ref|autoref|eqref)\{([^}]+)\}", ref, doc)
doc = re.sub(r"\\label\{[^}]+\}", "", doc)

# ---------------------------------------------------------------- chemistry: scripts as text, not math


def ce(m):
    return re.sub(r"(?<=[A-Za-z)\]])(\d+)", r"\\textsubscript{\1}", m.group(1))


def ce_math(m):
    return "\\mathrm{" + re.sub(r"(?<=[A-Za-z)\]])(\d+)", r"_{\1}", m.group(1)) + "}"


def math_segments(v, fn):
    pat = r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$.*?(?<!\\)\$|\\\[.*?\\\]|\\\(.*?\\\)"
    return re.sub(pat, lambda m: fn(m.group(0)), v, flags=re.S)


def script(t):
    return t.replace("-", "\u2212")    # charge: minus sign, as LaTeX math sets it


for t in ("doc", "title"):
    v = globals()[t]
    v = math_segments(v, lambda seg: re.sub(r"\\ce\{([^{}]*)\}", ce_math, seg))
    # U^*: LaTeX sets math * as the asterisk operator (U+2217); pandoc writes "*" even for \ast
    v = math_segments(v, lambda seg: re.sub(r"\^\s*(\{\s*(\*|\\ast)\s*\}|\*|\\ast(?![A-Za-z]))", "^{\u2217}", seg))
    v = re.sub(r"\\ce\{([^{}]*)\}", ce, v)
    v = re.sub(r"\$\\mathrm\{([A-Za-z]+)\}\^\{([0-9+\-]+)\}\$",
               lambda m: m.group(1) + "\\textsuperscript{%s}" % script(m.group(2)), v)       # $\mathrm{La}^{3+}$
    v = re.sub(r"\$\\mathrm\{([A-Za-z]+)\}_\{\\mathrm\{([A-Za-z]+)\}\}\$",
               r"\1\\textsubscript{\2}", v)                                                   # $\mathrm{O}_{\mathrm{w}}$
    v = re.sub(r"\$_\{?\\mathrm\{([^{}]*)\}\}?\$", r"\\textsubscript{\1}", v)                 # $_\mathrm{W}$
    v = re.sub(r"\$_\{([A-Za-z0-9]+)\}\$", r"\\textsubscript{\1}", v)
    v = re.sub(r"\$_([A-Za-z0-9])\$", r"\\textsubscript{\1}", v)                               # $_3$
    v = re.sub(r"\$\^\{([A-Za-z0-9+\-]+)\}\$", lambda m: "\\textsuperscript{%s}" % script(m.group(1)), v)
    v = re.sub(r"\$\^([A-Za-z0-9])\$", r"\\textsuperscript{\1}", v)                            # nm$^3$
    v = v.replace("$'$", "\u2032").replace("$^\\prime$", "\u2032")
    v = v.replace("\u2013-", "\u2014")   # T1 font ligature: an en dash followed by "-" prints as an em dash
    globals()[t] = v
if "\\ce{" in doc:
    warn("unconverted \\ce{} with nested braces remains")

# ---------------------------------------------------------------- layout markers
doc = re.sub(r"\\(clearpage|newpage)", "\n\nZZPAGEBREAK\n\n", doc)
for c in ("bibliographystyle", "biboptions", "captionsetup"):
    doc = re.sub(r"\\%s\{[^}]*\}" % c, "", doc)
doc = re.sub(r"\\FloatBarrier(?![A-Za-z])", "", doc)
# T1 letters pandoc does not know
for c, u in (("DJ", "\u0110"), ("dj", "\u0111"), ("NG", "\u014a"), ("ng", "\u014b")):
    doc = re.sub(r"\\%s(?![A-Za-z])(\{\}|[ \t]+)?" % c, u, doc)

# ---------------------------------------------------------------- bibliography from the mciteplus .bbl
items = re.findall(r"\\bibitem(?:\[(?:[^\[\]]|\[[^\]]*\])*\])?\{([^}]+)\}(.*?)\\EndOfBibitem", bbl, re.S)
refs = []
for n, (key_, txt) in enumerate(items, 1):
    if bibnum.get(key_) != n:
        warn(f"bib order mismatch for {key_}: aux {bibnum.get(key_)} vs bbl position {n}")
    end_punct = "." if "\\mciteBstWouldAddEndPuncttrue" in txt else ""
    txt = txt.split("\\mciteBstWouldAddEndPunct")[0]
    txt = re.sub(r"\\relax\s*$", "", txt.strip())
    txt = re.sub(r"\\newblock\s*", " ", txt)
    # the DOI as printed, linked to its resolver (a bare "10.xxxx/..." link would go nowhere); the
    # bbl gives it verbatim, so the shown text escapes what LaTeX would read as markup
    txt = re.sub(r"\\doi\{([^}]*)\}", lambda m: "\\href{https://doi.org/%s}{%s}" % (
        m.group(1), re.sub(r"([%&$])", r"\\\1", m.group(1)).replace("~", "\\textasciitilde{}")), txt)
    txt = re.sub(r"\\href\s*\{([^}]*)\}\s*\{", r"\\href{\1}{", txt)
    txt = expand_macros(re.sub(r"\s+", " ", txt).strip()) + end_punct
    refs.append(f"ZZBIB{LABEL_MARK}{n}L{CITE_PREFIX}{n}ZZ {txt}")
bib_block = ("\\section*{%s}\n\n" % REFNAME) + "\\begin{bibentries}\n\n" + "\n\n".join(refs) + "\n\n\\end{bibentries}\n"
if endnote is not None:
    bib_block = "\\section*{%s}\n" % REFNAME  # EndNote appends its bibliography at the end of the document
    if toc_fig and toc_at_end:
        bib_block = "\n\nZZPAGEBREAK\n\n" + toc_block() + "\n\nZZPAGEBREAK\n\n" + bib_block
        print("EndNote: the TOC entry stands before References, since EndNote appends the bibliography at "
              "the end; move it after the bibliography once EndNote has updated it")
doc, nsub = re.subn(r"\\bibliography\{[^}]*\}", lambda m: bib_block, doc)
if nsub > 1:
    warn("more than one \\bibliography command")
if nsub == 0 and bibnum:
    warn("citations but no \\bibliography command")

if toc_fig and toc_at_end and endnote is None:
    doc += "\n\nZZPAGEBREAK\n\n" + toc_block()                # \AtEndDocument: a page of its own
final = "\\title{%s}\n\\begin{document}\n\\maketitle\n\n%s\n\\end{document}\n" % (title.strip(), doc)
with open(args.out_tex, "w", encoding="utf8") as f:
    f.write(final)
with open(args.out_eq, "w") as f:
    json.dump(eqnums, f)
with open(os.path.join(build, stem + "_tables.json"), "w") as f:
    json.dump(table_rules, f)
post_opts = ["--tables", "--rules", stem + "_tables.json"] + \
    (["--page-prefix", PAGE_PREFIX] if PAGE_PREFIX else [])
post_opts += ["--cell-pt", "9"]   # RSC tables are \small in a 9 pt paper: 9 pt cells fit the wide tables
with open(os.path.join(build, stem + "_post.opts"), "w") as f:
    f.write(" ".join(post_opts) + "\n")
with open(os.path.join(build, stem + "_finish.opts"), "w") as f:
    f.write(("--hang-tw %d" % max(tabbed.values())) if tabbed else "")
floats = " ".join(f"{k}s={v}" for k, v in counters.items() if v)
print(f"rsc journal={journal} manuscript={manuscript} citations={cite_mode} sections={'on' if sections_on else 'off'}"
      f"{' numbered' if numbered and sections_on else ''} | {floats} equations={len(eqnums)} refs={len(refs)} "
      f"{'toc=' + ('end ' if toc_at_end else 'abstract ') if toc_fig else ''}"
      f"authors={len(authors)} affiliations={len(affils)}+{len(alts)} warnings={len(warnings)}")
