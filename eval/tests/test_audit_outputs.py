"""eval/audit_outputs.py passes on the committed outputs and catches injected defects."""
import csv
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "eval"))
import audit_outputs as A  # noqa: E402


def test_committed_outputs_satisfy_all_invariants():
    inv, obs = A.audit(ROOT / "outputs", ROOT / "data" / "manifest.csv")
    assert {k: v for k, v in inv.items() if v} == {}
    assert obs["rows_total"] == 7006 and obs["matrix_cells"] == 5220


def test_injected_defects_are_detected(tmp_path):
    out = tmp_path / "outputs"
    shutil.copytree(ROOT / "outputs", out)
    with open(out / "outbreaks.csv", newline="") as fh:
        rd = csv.DictReader(fh)
        cols, rows = rd.fieldnames, list(rd)
    p = json.loads(rows[0]["provenance"])
    p["page_anchor"] = p["pdf_url"] + "#page=999"
    rows[0]["provenance"] = json.dumps(p)
    rows[1]["row_id"] = rows[2]["row_id"]            # duplicate id
    rows[4]["date_start"], rows[4]["flags"] = "", "[]"  # raw date silently dropped
    rows[5]["quality"] = "flagged"                    # quality without a blocking flag
    with open(out / "outbreaks.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    inv, _ = A.audit(out, ROOT / "data" / "manifest.csv")
    assert inv["prov_anchor_mismatch"] == 1 and inv["duplicate_row_id"] == 1
    assert inv["date_start_raw_dropped_silently"] == 1 and inv["quality_inconsistent"] >= 1
