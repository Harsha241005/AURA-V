"""Render selected PDF pages to PNG for a visual check:  python docs/render_pages.py 1 2 6 ..."""
import sys
from pathlib import Path

import pypdfium2 as pdfium

pdf = pdfium.PdfDocument(str(Path(__file__).resolve().parents[2] / "AURA-V_Project_Report.pdf"))
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for n in map(int, sys.argv[2:]):
    pdf[n - 1].render(scale=1.1).to_pil().save(out / f"page_{n:02d}.png")
print(f"{len(pdf)} pages; rendered {sys.argv[2:]} to {out}")
