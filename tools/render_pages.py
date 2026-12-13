"""Render page images for DEV-split bulletins only (caller passes the PDFs). usage: render_pages.py <out_dir> <pdf>..."""
import sys, hashlib, json
from pathlib import Path
import pypdfium2 as pdfium
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True); idx = {}
for p in sys.argv[2:]:
    sha = hashlib.sha256(Path(p).read_bytes()).hexdigest()
    doc = pdfium.PdfDocument(p); idx[sha] = len(doc)
    for i in range(len(doc)):
        img = doc[i].render(scale=1.6).to_pil().convert("RGB")
        img.save(out / f"{sha[:12]}-p{i+1}.jpg", quality=78, optimize=True)
(out / "index.json").write_text(json.dumps(idx))
print(idx)
