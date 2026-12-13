"""A7: a/demo.py runs on outputs only and prints pending for keys not computed yet."""
import json

from a import demo as D
from a.parse import HEADER_FIELDS, OUTBREAK_FIELDS, write_csv
from tests.unit.test_matrix import header, row
from a import numbers as N


def test_demo_prints_table_rows_and_anchor(tmp_path, capsys):
    rows = [row("West Bengal", uid="WB/PAR/2026/3/76", disease_raw="Nipah Virus",
                provenance={"pdf_sha256": "c" * 64, "pdf_url": "u", "page": 13, "page_anchor": "u#page=13",
                            "bulletin_year": 2026, "epi_week_first": 3, "epi_week_last": 3}, interval=1),
            row("Andhra Pradesh", uid=D.KURNOOL_UID, interval=203, flags=["interval_gt_60d"], quality="flagged")]
    write_csv(tmp_path / "outbreaks.csv", rows, OUTBREAK_FIELDS)
    write_csv(tmp_path / "week_headers.csv", [header()], HEADER_FIELDS)
    N.main(["--outputs", str(tmp_path)])
    assert D.main(["--outputs", str(tmp_path)]) == 0
    out = capsys.readouterr().out
    assert "u#page=13" in out and D.KURNOOL_UID in out and "pending / pending" in out
    assert "no outbreak listed" in out and "explorer/matrix.html" in out
    queue = out.split("Monday-Morning 7-1-7 Review Queue")[1]
    assert "1. WB/PAR/2026/3/76" in queue and "u#page=13" in queue and "triage disease" in queue
    assert "records_717/WB-PAR-2026-3-76_" in queue and "make forms)" in queue      # no .docx in tmp outputs
    assert D.KURNOOL_UID not in queue                                                   # flagged rows never queued
    for banned in ("did not report", "silent state", "failed to report", "detection delay", "weeks late"):
        assert banned not in out.lower()


def test_fmt():
    assert D.fmt(None) == "pending" and D.fmt([0, 2]) == "0–2" and D.fmt(7006) == "7,006" and D.fmt(100.0) == "100"
