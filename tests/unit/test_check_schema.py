"""scripts/check_schema.py: empty outputs/ is clean; valid rows pass; invalid rows fail."""
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "check_schema.py"
SCHEMA = ROOT / "schema.json"
SHA = "a" * 64

CELL_FIELDS = ["bulletin_year", "epi_week_first", "epi_week_last", "jurisdiction", "cell", "n_current", "n_late", "pdf_sha256"]


def _run(outputs):
    return subprocess.run([sys.executable, str(SCRIPT), "--schema", str(SCHEMA), "--outputs", str(outputs)],
                          capture_output=True, text=True, timeout=60)


def _write_matrix(path, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CELL_FIELDS)
        w.writeheader()
        w.writerows(rows)


def test_empty_outputs_exit_zero(tmp_path):
    r = _run(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr


def test_missing_outputs_dir_exit_zero(tmp_path):
    r = _run(tmp_path / "does_not_exist")
    assert r.returncode == 0, r.stdout + r.stderr


def test_valid_filing_matrix_passes(tmp_path):
    _write_matrix(tmp_path / "filing_matrix.csv", [
        dict(bulletin_year=2025, epi_week_first=48, epi_week_last=49, jurisdiction="Kerala",
             cell="current_listed", n_current=2, n_late=0, pdf_sha256=SHA)])
    r = _run(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr


def test_invalid_filing_matrix_fails(tmp_path):
    _write_matrix(tmp_path / "filing_matrix.csv", [
        dict(bulletin_year=2025, epi_week_first=48, epi_week_last=49, jurisdiction="Kerala",
             cell="silent", n_current=2, n_late=0, pdf_sha256=SHA)])
    r = _run(tmp_path)
    assert r.returncode == 1
    assert "filing_matrix.csv" in r.stdout


def test_csv_json_cells_and_nulls(tmp_path):
    """Nested fields (provenance, flags) are JSON-encoded cells; empty cells are null where allowed."""
    prov = ('{"pdf_sha256": "%s", "pdf_url": "https://idsp.mohfw.gov.in/x.pdf", "page": 3, '
            '"page_anchor": "https://idsp.mohfw.gov.in/x.pdf#page=3", "bulletin_year": 2025, '
            '"epi_week_first": 48, "epi_week_last": 49}') % SHA
    row = dict(row_id="0123456789abcdef", uid="", uid_raw="XX/YYY/2025/48/1", section="current_week",
               state="Andhra Pradesh", district="Kurnool", disease_raw="Cholera", cases="12", deaths="0",
               date_start="2025-11-20", date_reported="", date_start_raw="20-11-25", date_reported_raw="",
               interval_days_proxy="", interval_kind="start_to_report_proxy", detection_separable="false",
               status="Under control", action_text="Team visited.", provenance=prov,
               flags='["combined_bulletin"]', quality="clean")
    with open(tmp_path / "outbreaks.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(row))
        w.writeheader()
        w.writerow(row)
    r = _run(tmp_path)
    assert r.returncode == 0, r.stdout + r.stderr
