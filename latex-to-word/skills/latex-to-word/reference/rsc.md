# RSC article template (Royal Society of Chemistry journals)

`build.sh` switches to the RSC pipeline when the `.tex` uses `\bibliographystyle{rsc}` (the RSC
LaTeX template: `article` class, two columns, 9 pt, `rsc.bst`):
`render_figs_rsc.py` → `mkref.py --achemso --cell-pt 9` → `prep_rsc.py` → pandoc with
`elsarticle.lua` → `post.py` with the options in `STEM_post.opts` → `tabbed_list.py` with the
options in `STEM_finish.opts` → `embed_svg.py`.
Tested with the RSC LaTeX article template on a full manuscript (10 figures, 6 tables, 19
equations, 102 references, a `\nomen` nomenclature list).

## What the template prints, and what the Word file does

| Template construct | In the PDF | In Word |
|---|---|---|
| `\twocolumn[ ... ]` front matter: `\noindent\LARGE{\textbf{title}}`, `\noindent\large{authors}`, `\noindent\normalsize{abstract}` | Title, authors, abstract across both columns | Title, Authors and Abstract paragraphs |
| `\footnotetext{\textit{$^{a}$~Address ...}}` (and `$^{\ast}$E-mail`) | Page-1 footnotes | Italic affiliation lines under the authors, marks a, b, ∗ kept |
| The template's own placeholder footnote (`\dag~Additional footnotes to the title and authors ...`, `[details of any supplementary information available ...]`) | Printed as written | Skipped, with a **warning**: ask the user to remove or replace it in the source; the title's † is dropped when no footnote carries it |
| natbib `[super,sort&compress,comma]`, no natmove | Superscript numbers where they are written, before the punctuation | Same; "1,2" and "1–4" |
| `rsc.bst` (mciteplus `.bbl`, `\@biblabel{#1}`) | "1 A. Name, B. Name, *J. Abbr.*, 2020, **12**, 345." | Same, under `\refname`: "References", or what the preamble renews it to (the template has a commented-out "Notes and references") |
| Captions (`\textbf{Fig. N}`, `\textbf{Table N}`, sans 8 pt) | "Fig. 1 ...", "Table 1 ..." | "**Fig. 1** ...", "**Table 1** ..."; `--prefix S` (`RSC_OPTS`) for an ESI built on this template |
| `tabular*` with `@{\extracolsep{\fill}}`, `\hline\\[-0.1em]` spacing rows | Full-width tables | Plain tables with the template's rules; 9 pt cells (the tables are `\small` in a 9 pt paper), "a ± b" kept on one line |
| `figure` / `figure*` | Column / text width | Same width, read from the log (`\textwidth`) and the source (`\columnsep`, 6.5 mm in the template); capped at the Word text width |
| A list macro `\newcommand{\nomen}[2]{\makebox[w][l]{#1}#2}` (any name) | Symbol, then the meaning at w | "Tabbed List" paragraphs: a tab and a hanging indent at w (`tabbed_list.py`) |
| `\noindent\textbf{Heading}\par` | Bold run-in line | Bold paragraph |
| `lineno` (`\linenumbers`, `\linelabel`), `\balance`, `\vspace`, `\renewcommand*\rmdefault{bch}`, the empty `\section*{}` | Line numbers, column balancing, Charter text | Dropped (Word gets Times New Roman 12 pt, no line numbers) |
| `\clearpage` / `\newpage` (e.g. after the front matter) | New page | Page break |

The prep script prints what it found, e.g. `rsc journal=rsc manuscript=article citations=super
sections=on numbered | figures=10 tables=6 equations=19 refs=102 ... warnings=0`. `warnings` must
be 0 before going on.

## Verification

- `scripts/compare_rsc.py main.docx main.pdf` and `scripts/check_scripts_rsc.py main.docx main.pdf`,
  plus `scripts/check_equations.py main.tex main.docx` as for the other classes.
- Both RSC checks read the layout from the PDF (`rsc_layout.py`), not from fixed coordinates:
  the column edges (the most common ends of full text lines), the body font (the most used one),
  and the figure fonts (fonts embedded as TrueType or Type 3, plus the usual figure-font names).
  Equation numbers are a "(N)" alone at a column's right edge; line numbers are the small digits
  outside the columns; the running footer is the bottom 40 pt; page-1 footnotes are the lines under
  7.5 pt in the lower half of page 1; a caption is a block starting "Fig. N" / "Table N" in a
  font other than the body font (so a paragraph starting "Table 4 compares ..." stays body text).

### Known differences in the checks (not errors)
- **Body text, inline math:** `mathptmx` stores math as Times glyphs, so the PDF side loses accents
  and moves sub-/superscripts ("ˆy" for ŷ, "h k" for h_i^k, "σ2n" for σ_n²) and drops symbols set
  in math fonts (e.g. "P" in a nomenclature line). Each of these differences should be a math
  expression; check any that is not.
- **Reference list:** page ranges ("6999–7013" read as "6999 7013") and long URLs broken across
  lines. Open the entry in Word to confirm, as for the other classes.
- **Table bag of words:** "Å3" in Word against "Å", "3" in the PDF (a superscript read as a
  separate word).
- **check_scripts_rsc.py:** Word has more sub-/superscripts than the PDF (math the PDF stores as
  glyphs), so look at the "only PDF" set: it should be empty or a glyph twin (∘ U+2218 in Word,
  ◦ U+25E6 in the PDF).

## Adapting it to an RSC-like class
`prep_rsc.py` reads the front matter from the `\twocolumn[...]` block and the affiliations from
`\footnotetext`. A paper that sets the front matter differently (a `tabular` title block, as in
older RSC templates, or `\maketitle`) needs that part of the prep script changed; the rest
(floats, tables, citations, references) carries over.
