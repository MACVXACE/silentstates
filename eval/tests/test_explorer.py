"""explorer/matrix.html: rectangular, faithful to filing_matrix.csv, offline, and inside the wording rules."""
import csv
import importlib.util
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("build_matrix", ROOT / "explorer" / "build_matrix.py")
BM = importlib.util.module_from_spec(spec)
spec.loader.exec_module(BM)


def test_matrix_page_is_faithful_offline_and_wording_safe():
    page, nj, nw, counts = BM.render(ROOT / "outputs", ROOT / "data" / "manifest.csv")
    rows = list(csv.DictReader(open(ROOT / "outputs" / "filing_matrix.csv")))
    assert nj * nw == len(rows)
    assert counts == dict(Counter(r["cell"] for r in rows))
    tds = re.findall(r'<td class="([cln])(?: ann)?"><a ', page)
    assert Counter(tds) == Counter({"c": counts["current_listed"], "l": counts["late_only"],
                                    "n": counts["no_outbreak_listed"]})
    low = page.lower()
    assert not [b for b in BM.BANNED if b in low]
    # No external resources: only <a href> links to the official PDF hosts.
    assert not re.search(r'<(script|link|img)[^>]+(src|href)="https?://', page)
    hosts = set(re.findall(r'href="https://([^/]+)/', page))
    assert hosts <= {"idsp.mohfw.gov.in", "drive.google.com"}
    assert "no outbreak listed" in low
