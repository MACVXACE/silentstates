"""eval/baseline_naive.py: column mapping on bulletin-shaped header text, and the synthetic-PDF end-to-end check."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
import baseline_naive as B  # noqa: E402

# Header cell text as printed in the bulletins (A4 notes: "Unique ID.", "Name of State/UT", 9-column late table).
CURRENT_HDR = ["Unique ID.", "Name of\nState/UT", "Name of\nDistrict", "Disease/ Illness", "No. of\nCases",
               "No. of\nDeaths", "Date of\nstart of\noutbreak", "Date of\nReporting", "Current\nStatus",
               "Comments/ Action\nTaken"]
LATE_HDR = ["Unique ID.", "Name of State/UT", "Name of District", "Disease/ Illness", "No. of Cases",
            "No. of Deaths", "Date of start of outbreak", "Current Status", "Comments/ Action Taken"]


def test_header_map_current_and_late_tables():
    m = B.header_map(CURRENT_HDR)
    assert m == {"uid": 0, "state": 1, "district": 2, "disease_raw": 3, "cases": 4, "deaths": 5, "date_start": 6,
                 "date_reported": 7, "status": 8, "comments": 9}
    late = B.header_map(LATE_HDR)
    assert "date_reported" not in late and late["status"] == 7


def test_rows_keep_raw_text_and_carry_header_forward():
    t1 = [CURRENT_HDR, ["KL/TSR/2025/10/5", "Kerala", "Thrissur", "ADD", "12", "0", "01-03-\n2025", "04-03-2025", "x", "y"]]
    rows, carried = B.rows_from_tables([t1], None)
    assert rows[0]["date_start"] == "01-03- 2025" and rows[0]["cases"] == "12"
    t2 = [["MH/PUN/2025/11/9", "Maharashtra", "Pune", "Dengue", "", "", "10/03/2025", "", "x", "y"],
          ["Total", "", "", "", "", "", "", "", "", ""]]
    rows2, _ = B.rows_from_tables([t2], carried)
    assert len(rows2) == 1 and rows2[0]["deaths"] == ""  # blank stays blank, never 0; non-UID rows dropped


def test_late_table_rows_have_no_reporting_date():
    rows, _ = B.rows_from_tables([[LATE_HDR, ["AS/LAK/2024/50/1", "Assam", "L", "D", "1", "0", "01-12-2024", "x", "y"]]], None)
    assert rows[0].get("date_reported", "") == ""


@pytest.mark.skipif(importlib.util.find_spec("pdfplumber") is None or importlib.util.find_spec("pymupdf") is None,
                    reason="pdfplumber/pymupdf not installed")
def test_synthetic_pdf_check_passes():
    assert B.check() == 0
