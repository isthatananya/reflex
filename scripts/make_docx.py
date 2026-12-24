"""CHALLENGES.md -> challenges.docx"""
import re

from docx import Document
from docx.shared import Pt

from reflex.config import ROOT


def runs(p, text):
    for part in re.split(r"(\*\*.+?\*\*|`.+?`)", text):
        if part.startswith("**"):
            p.add_run(part[2:-2]).bold = True
        elif part.startswith("`"):
            p.add_run(part[1:-1]).font.name = "Consolas"
        elif part:
            p.add_run(part)


d = Document()
d.styles["Normal"].font.name, d.styles["Normal"].font.size = "Calibri", Pt(11)
d.core_properties.author, d.core_properties.title = "Ananya Bhattacharya", "Reflex: challenges and fixes"
for line in (ROOT / "CHALLENGES.md").read_text(encoding="utf-8").splitlines():
    if m := re.match(r"(#+) (.+)", line):
        d.add_heading(m[2], len(m[1]) - 1)
    elif line.startswith("- "):
        runs(d.add_paragraph(style="List Bullet"), line[2:])
    elif line.strip():
        runs(d.add_paragraph(), line)
d.save(ROOT / "challenges.docx")
print("wrote challenges.docx")
