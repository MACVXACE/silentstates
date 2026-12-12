"""A6: filing matrix, errata and interval outliers (a/matrix.py). Synthetic rows; no PDFs needed."""
from jsonschema import Draft202012Validator

from a import matrix as M
from a.parse import JURISDICTIONS, SCHEMA

SHA_A, SHA_B = "a" * 64, "b" * 64
URL_A = "https://idsp.mohfw.gov.in/WriteReadData/l892s/a.pdf"


def row(state, section="current_week", flags=(), sha=SHA_A, page=3, uid="KL/ERN/2024/30/1", interval=None, **kw):
    r = {"row_id": f"{state}{section}{uid}"[:16], "uid": uid, "uid_raw": uid, "section": section, "state": state,
         "district": "D", "disease_raw": "Measles", "date_start": "2024-07-20", "date_reported": "2024-07-22",
         "interval_days_proxy": interval, "flags": list(flags), "quality": "clean",
         "cases": 3, "deaths": 0, "date_start_raw": "20-07-2024", "date_reported_raw": "22-07-2024",
         "interval_kind": "start_to_report_proxy", "detection_separable": False, "status": "Under control",
         "action_text": "Cases treated.",
         "provenance": {"pdf_sha256": sha, "pdf_url": URL_A, "page": page, "page_anchor": f"{URL_A}#page={page}",
                        "bulletin_year": 2024, "epi_week_first": 30, "epi_week_last": 30}}
    r.update(kw)
    return r


def header(sha=SHA_A, week=30, submitted=20, present=True, consistency="consistent", nil=0):
    return {"bulletin_year": 2024, "epi_week_first": week, "epi_week_last": week, "pdf_sha256": sha,
            "header_present": present, "header_submitted_incl_nil": submitted if present else None,
            "header_nil": nil if present else None, "header_label_variant": "States/UT's" if present else "absent",
            "n_jurisdictions_listed_current": 1, "n_jurisdictions_listed_any": 1, "consistency": consistency}


FOLLOW_UP = row("Gujarat", "late_reported", ["section_ambiguous"], uid="GJ/BKT/2024/29/1638", page=49,
                quality="flagged")


def cell(cells, sha, state):
    return next(c for c in cells if c["pdf_sha256"] == sha and c["jurisdiction"] == state)


def test_matrix_is_36_jurisdictions_by_every_bulletin_and_schema_valid():
    cells = M.build_matrix([row("Kerala")], [header(SHA_A), header(SHA_B, week=31)])
    assert len(cells) == 36 * 2
    assert {c["jurisdiction"] for c in cells} == set(JURISDICTIONS)
    v = Draft202012Validator({"$defs": SCHEMA["$defs"], "$ref": "#/$defs/filing_cell"})
    assert [e.message for c in cells for e in v.iter_errors(c)] == []


def test_cell_values_current_late_and_no_outbreak_listed():
    rows = [row("Kerala"), row("Kerala", "late_reported"), row("Bihar", "late_reported"), row("Assam", sha=SHA_B)]
    cells = M.build_matrix(rows, [header(SHA_A), header(SHA_B, week=31)])
    k = cell(cells, SHA_A, "Kerala")
    assert (k["cell"], k["n_current"], k["n_late"]) == ("current_listed", 1, 1)
    assert cell(cells, SHA_A, "Bihar")["cell"] == "late_only"
    assert cell(cells, SHA_A, "Assam")["cell"] == "no_outbreak_listed"   # Assam is listed only in bulletin B
    assert cell(cells, SHA_B, "Assam")["cell"] == "current_listed"
    assert {c["cell"] for c in cells} <= {"current_listed", "late_only", "no_outbreak_listed"}


def test_follow_up_rows_are_excluded_from_the_matrix():
    cells = M.build_matrix([FOLLOW_UP], [header(SHA_A)])
    gj = cell(cells, SHA_A, "Gujarat")
    assert (gj["cell"], gj["n_current"], gj["n_late"]) == ("no_outbreak_listed", 0, 0)


def test_flagged_rows_with_a_state_still_count_as_listed():
    # A date or interval flag does not change which jurisdiction the bulletin lists.
    r = row("Andhra Pradesh", flags=["interval_gt_60d"], quality="flagged")
    assert cell(M.build_matrix([r], [header(SHA_A)]), SHA_A, "Andhra Pradesh")["cell"] == "current_listed"


def test_errata_lists_follow_up_rows_with_reason_and_anchor():
    errata = M.build_errata([FOLLOW_UP, row("Kerala")], [header(SHA_A)])
    fu = [e for e in errata if e["kind"] == "follow_up_excluded"]
    assert len(fu) == 1
    assert "FOLLOW UP" in fu[0]["reason"] and "excluded from filing_matrix" in fu[0]["reason"]
    assert fu[0]["page_anchor"] == f"{URL_A}#page=49" and fu[0]["uid_raw"] == "GJ/BKT/2024/29/1638"
    assert fu[0]["pdf_sha256"] == SHA_A


def test_errata_header_below_listed_and_missing_header():
    hdrs = [header(SHA_A, submitted=0, consistency="header_below_listed"),
            header(SHA_B, week=31, present=False, consistency="header_missing")]
    errata = M.build_errata([row("Kerala"), row("Assam", sha=SHA_B)], hdrs)
    kinds = {e["kind"]: e for e in errata}
    assert set(kinds) == {"header_below_listed", "header_missing"}
    assert kinds["header_below_listed"]["page_anchor"] == f"{URL_A}#page=1"
    assert "0" in kinds["header_below_listed"]["detail"] and "1" in kinds["header_below_listed"]["detail"]


def test_errata_state_unresolved_rows_cannot_be_placed():
    errata = M.build_errata([row(None, flags=["state_unresolved"], quality="flagged")], [header(SHA_A)])
    assert [e["kind"] for e in errata] == ["state_unresolved_excluded"]


def test_errata_wording_avoids_banned_phrases():
    hdrs = [header(SHA_A, submitted=0, consistency="header_below_listed"),
            header(SHA_B, week=31, present=False, consistency="header_missing")]
    errata = M.build_errata([FOLLOW_UP, row(None, flags=["state_unresolved"])], hdrs)
    text = " ".join(e["reason"] + " " + e["detail"] for e in errata).lower()
    for banned in ("did not report", "silent state", "failed to report", "detection delay", "weeks late"):
        assert banned not in text


def test_interval_outliers_include_both_flags_and_required_columns():
    kur = row("Andhra Pradesh", uid="AP/KUR/2025/38/1735", interval=203, flags=["interval_gt_60d"],
              quality="flagged", district="Kurnool", date_start="2025-02-27", date_reported="2025-09-18")
    neg = row("Kerala", uid="KL/MLP/2024/12/535", interval=-1, flags=["interval_negative"], quality="flagged")
    ok = row("Bihar", interval=2)
    out = M.build_outliers([kur, neg, ok])
    assert [o["uid"] for o in out] == ["AP/KUR/2025/38/1735", "KL/MLP/2024/12/535"]
    assert set(M.OUTLIER_FIELDS) >= {"page_anchor", "uid", "state", "district", "disease_raw", "date_start",
                                    "date_reported", "interval_days_proxy", "flags"}
    assert out[0]["page_anchor"] == f"{URL_A}#page=3" and out[0]["interval_days_proxy"] == 203
    assert out[0]["flags"] == ["interval_gt_60d"]
