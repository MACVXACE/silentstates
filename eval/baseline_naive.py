"""Reproducible pdfplumber baselines for K1 (PREREG §1 K1; PLAYBOOK B2).

    python eval/baseline_naive.py --check          # synthetic PDF built in a temp dir; no corpus needed
    python eval/baseline_naive.py                  # the 25 SPLIT.md PDFs from data/raw -> outputs/naive_*.csv
    python eval/baseline_naive.py --all-pdfs       # every manifest PDF (slow; same code path)

Arms (exactly as pre-registered):
- naive_default: `page.extract_tables()` with pdfplumber defaults.
- naive_tuned:   `page.extract_tables(table_settings={"vertical_strategy": "text", "horizontal_strategy": "text"})`.

The pre-registration fixes the table extractor but not how a table cell becomes a field. To score anything a column
mapping is unavoidable; the one used here is deliberately minimal and identical for both arms:
1. A table row whose cells contain the keywords of the bulletin header ("Unique", "District", "Disease", "Cases",
   "Deaths", "Reporting") defines the column -> field map. The map carries forward to later tables in the same PDF
   (bulletin tables continue across pages without repeating the header).
2. Without a header seen yet, the bulletin's printed column order is assumed (UID, State, District, Disease, Cases,
   Deaths, Date of start, Date of reporting, Status, Comments).
3. A row is emitted when its UID cell starts with a two-character state code and a slash. Cell text is kept raw
   (newlines -> spaces); no date, count, state-name or UID repair. The scorer (eval/common.py) normalises dates and
   whitespace identically for every arm.
Rows are never invented: a row the extractor did not return is simply absent (and scores 0 under the PREREG rule).

Output columns: pdf_sha256, page, uid_raw, uid, state, district, disease_raw, cases, deaths, date_start, date_reported.
Only counts are printed; no cell value is printed (holdout PDFs are among the inputs).
"""
import argparse
import csv
import re
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
ARMS = {
    "naive_default": None,
    "naive_tuned": {"vertical_strategy": "text", "horizontal_strategy": "text"},
}
OUT_COLS = ["pdf_sha256", "page", "uid_raw", "uid", "state", "district", "disease_raw", "cases", "deaths",
            "date_start", "date_reported"]
DEFAULT_ORDER = ["uid", "state", "district", "disease_raw", "cases", "deaths", "date_start", "date_reported",
                 "status", "comments"]
UID_START = re.compile(r"^[A-Z0-9]{2}\s*/")
HEADER_KEYS = [  # (field, regex on a casefolded header cell); first match wins per cell
    ("uid", r"unique|\bid\b"),
    ("state", r"name of state|state"),
    ("district", r"district"),
    ("disease_raw", r"disease|illness"),
    ("cases", r"\bcases?\b"),
    ("deaths", r"\bdeaths?\b"),
    ("date_start", r"start|outbreak"),
    ("date_reported", r"reporting"),
    ("status", r"status"),
    ("comments", r"comment|action"),
]


def clean(cell):
    return "" if cell is None else re.sub(r"\s+", " ", str(cell)).strip()


def header_map(row):
    """-> {field: col_index} if the row looks like the bulletin header (>= 4 keyword hits), else None."""
    cells = [clean(c).casefold() for c in row]
    found = {}
    for i, c in enumerate(cells):
        if not c:
            continue
        for field, rx in HEADER_KEYS:
            if field not in found and re.search(rx, c):
                found[field] = i
                break
    return found if len(found) >= 4 and "uid" in found else None


def rows_from_tables(tables, carried):
    """Turn extract_tables() output into field dicts. -> (rows, carried_map)."""
    out = []
    for table in tables:
        for row in table:
            hm = header_map(row)
            if hm:
                carried = hm
                continue
            cmap = carried or {f: i for i, f in enumerate(DEFAULT_ORDER)}
            ui = cmap.get("uid", 0)
            if ui >= len(row):
                continue
            uid = clean(row[ui])
            if not UID_START.match(uid):
                continue
            rec = {f: (clean(row[i]) if i < len(row) else "") for f, i in cmap.items()}
            rec["uid_raw"] = uid
            out.append(rec)
    return out, carried


def extract_pdf(path, settings):
    """-> list of (page_number, field dict) for one arm."""
    import pdfplumber
    res, carried = [], None
    with pdfplumber.open(path) as pdf:
        for pno, page in enumerate(pdf.pages, 1):
            tables = page.extract_tables(table_settings=settings) if settings else page.extract_tables()
            rows, carried = rows_from_tables(tables, carried)
            res.extend((pno, r) for r in rows)
    return res


def run(pdfs, out_dir):
    """pdfs: list of (sha256, path). Writes outputs/naive_<arm>.csv. -> {arm: n_rows}."""
    counts = {}
    for arm, settings in ARMS.items():
        path = Path(out_dir) / f"{arm}.csv"
        n = 0
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=OUT_COLS, lineterminator="\n", extrasaction="ignore")
            w.writeheader()
            for sha, pdf in pdfs:
                for pno, rec in extract_pdf(pdf, settings):
                    w.writerow({"pdf_sha256": sha, "page": pno, **rec})
                    n += 1
        counts[arm] = n
    return counts


def make_synthetic_pdf(path):
    """A two-page ruled table in the bulletin's column order, built with pymupdf. Invented values only.
    Page 2 continues the table without a header row (as the bulletins do)."""
    import pymupdf
    header = ["Unique ID", "Name of State/UT", "Name of District", "Disease/ Illness", "No. of Cases",
              "No. of Deaths", "Date of start of outbreak", "Date of Reporting", "Current Status", "Comments"]
    rows_p1 = [["ZZ/AAA/2099/1/1", "Kerala", "Alpha", "Cholera", "3", "0", "01-01-2099", "02-01-2099", "Under control", "RRT visited"],
               ["ZZ/AAA/2099/1/2", "Goa", "Beta", "Dengue", "5", "1", "03-01-2099", "04-01-2099", "Under surveillance", "Samples sent"]]
    rows_p2 = [["ZZ/AAA/2099/1/3", "Assam", "Gamma", "Measles", "7", "0", "05-01-2099", "06-01-2099", "Under control", "Vaccination"]]
    doc = pymupdf.open()
    widths = [70, 55, 50, 50, 35, 35, 55, 55, 55, 70]
    for rows, with_header in ((rows_p1, True), (rows_p2, False)):
        page = doc.new_page(width=595, height=842)
        y = 60
        body = ([header] if with_header else []) + rows
        for r in body:
            x = 20
            for wd, txt in zip(widths, r):
                rect = pymupdf.Rect(x, y, x + wd, y + 30)
                page.draw_rect(rect, color=(0, 0, 0), width=0.7)
                page.insert_textbox(rect + (2, 2, -2, -2), txt, fontsize=5)
                x += wd
            y += 30
    doc.save(path)
    return 3


def check():
    with tempfile.TemporaryDirectory() as td:
        pdf = Path(td) / "synthetic.pdf"
        expected = make_synthetic_pdf(pdf)
        counts = run([("f" * 64, pdf)], td)
        ok = True
        for arm in ARMS:
            _, rows = C.read_csv(Path(td) / f"{arm}.csv")
            uids = [C.norm_uid(r["uid_raw"]) for r in rows]
            want = {f"zz/aaa/2099/1/{i}" for i in (1, 2, 3)}
            fields_ok = sum(1 for r in rows if r["district"] in ("Alpha", "Beta", "Gamma"))
            print(f"check {arm}: {counts[arm]} rows (expected {expected}); uids found {len(want & set(uids))}/3; "
                  f"rows with district in its own column {fields_ok}")
            ok &= arm != "naive_default" or (want <= set(uids) and fields_ok == expected)
        # naive_tuned is reported, not asserted: text-strategy tables on a synthetic layout are not a contract.
        print("baseline_naive --check:", "OK" if ok else "FAIL")
        return 0 if ok else 1


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--all-pdfs", action="store_true")
    ap.add_argument("--manifest", default=str(ROOT / "data" / "manifest.csv"))
    ap.add_argument("--raw", default=str(ROOT / "data" / "raw"))
    ap.add_argument("--split", default=str(ROOT / "ground_truth" / "SPLIT.md"))
    ap.add_argument("--out", default=str(ROOT / "outputs"))
    a = ap.parse_args(argv)
    if a.check:
        return check()
    _, man = C.read_csv(a.manifest)
    want = None if a.all_pdfs else {r["pdf_sha256"] for r in C.load_split(a.split)}
    pdfs = [(r["sha256"], Path(a.raw) / r["file"]) for r in man if want is None or r["sha256"] in want]
    missing = [p for _, p in pdfs if not p.exists()]
    if missing:
        print(f"baseline_naive: {len(missing)} of {len(pdfs)} PDFs missing from {a.raw}; run `make fetch` first")
        return 2
    counts = run(pdfs, a.out)
    print(f"baseline_naive: {len(pdfs)} PDFs; " + ", ".join(f"{k} {v} rows" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
