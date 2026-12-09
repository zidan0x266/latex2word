"""Page layout of a two-column LaTeX PDF, read from the PDF itself (used by compare_rsc.py and
check_scripts_rsc.py): column edges, the body font and the fonts embedded by figure files."""
import collections


def two_modes(counter, gap=100):
    """the most common value and the most common one more than gap pt from it (sorted)"""
    if not counter:
        return ()
    a = counter.most_common(1)[0][0]
    b = next((v for v, _ in counter.most_common() if abs(v - a) > gap), None)
    return tuple(sorted(x for x in (a, b) if x is not None))


def layout(pdf):
    """-> dict: col_left, col_right (edges of the columns, pt), text_l, text_r (outer edges),
    body_font (most used font), fig_fonts (fonts embedded as TrueType or Type3: matplotlib, Office)"""
    x0s, x1s, chars, fig = collections.Counter(), collections.Counter(), collections.Counter(), set()
    for page in pdf:
        for f in page.get_fonts():
            if f[2] in ("TrueType", "Type3"):
                fig.add(f[3].split("+", 1)[-1])
        for b in page.get_text("dict")["blocks"]:
            for line in b.get("lines", []):
                if len("".join(s["text"] for s in line["spans"])) > 40:   # full text lines
                    x0s[round(line["bbox"][0])] += 1
                    x1s[round(line["bbox"][2])] += 1
                for s in line["spans"]:
                    chars[s["font"]] += len(s["text"].strip())
    col_left, col_right = two_modes(x0s), two_modes(x1s)
    body = chars.most_common(1)[0][0] if chars else ""
    return {"col_left": col_left, "col_right": col_right,
            "text_l": min(col_left) if col_left else 40, "text_r": max(col_right) if col_right else 572,
            "body_font": body, "fig_fonts": tuple(sorted(fig - {body}))}
