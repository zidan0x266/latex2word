"""Finish "Tabbed List" paragraphs (prep_rsc.py: list macros set as \\makebox[w][l]{#1}#2, such as a
\\nomen{symbol}{meaning} nomenclature): a left tab and a hanging indent at w, no space between
the lines, and the ZZTAB marker between the two arguments turned into a Word tab.

usage: python3 tabbed_list.py IN.docx OUT.docx [--hang-tw TWIPS]   (default 964 tw = 1.7 cm)
"""
import re
import sys
import zipfile

src, dst = sys.argv[1:3]
flags = sys.argv[3:]
TW = int(flags[flags.index("--hang-tw") + 1]) if "--hang-tw" in flags else 964
with zipfile.ZipFile(src) as z:
    parts = {n: z.read(n) for n in z.namelist()}
doc = parts["word/document.xml"].decode("utf8")
n0 = doc.count("ZZTAB")
doc = doc.replace('<w:pStyle w:val="TabbedList" />',
                  f'<w:pStyle w:val="TabbedList" /><w:tabs><w:tab w:val="left" w:pos="{TW}" /></w:tabs>'
                  f'<w:spacing w:before="0" w:after="0" /><w:ind w:left="{TW}" w:hanging="{TW}" />')
# the marker sits in a text run with the spaces around it: split the run there with a tab
doc = re.sub(r'<w:t(?: xml:space="preserve")?>([^<]*?) ?ZZTAB ?([^<]*)</w:t>',
             lambda m: (f'<w:t xml:space="preserve">{m.group(1)}</w:t>' if m.group(1) else "") + "<w:tab />"
                       + (f'<w:t xml:space="preserve">{m.group(2)}</w:t>' if m.group(2) else ""), doc)
left = doc.count("ZZTAB")
parts["word/document.xml"] = doc.encode("utf8")
with zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) as out:
    for n, b in parts.items():
        out.writestr(n, b)
if n0:
    print(f"tabbed list items: {n0 - left} of {n0}" + (f"; WARNING: {left} ZZTAB markers left" if left else ""))
