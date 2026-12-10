import glob
import os
import re

import docx
from pypdf import PdfReader

MAX_CHARS = 1800  # per manual
out = []

for path in sorted(glob.glob("data/manuals/**/*.*", recursive=True)):
    name = os.path.basename(path)
    lines = []
    if path.lower().endswith(".docx"):
        d = docx.Document(path)
        for p in d.paragraphs:
            t = p.text.strip()
            if not t:
                continue
            is_heading = p.style.name.lower().startswith("heading")
            is_step = re.match(r"^(step\s*\d+|\d+[.)])", t, re.I)
            if is_heading or is_step or len(lines) < 6:
                lines.append(t[:140])
    elif path.lower().endswith(".pdf"):
        r = PdfReader(path)
        for i, page in enumerate(r.pages, 1):
            text = (page.extract_text() or "").strip().splitlines()
            if text:
                lines.append(f"[p{i}] " + text[0][:140])
    else:
        continue
    block = "\n".join(lines)[:MAX_CHARS]
    out.append(f"=== {name} ===\n{block}\n")

os.makedirs("eval", exist_ok=True)
with open("eval/manual_outline.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out))
print("saved eval/manual_outline.txt", len(out), "manuals")