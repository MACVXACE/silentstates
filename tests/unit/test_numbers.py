"""A7: a/numbers.py (Lane A corpus keys of outputs/numbers.json)."""
import json

import pytest

from a import numbers as N
from tests.unit.test_matrix import header, row

SHA_B = "b" * 64


def test_wilson_interval_known_values():
    assert N.wilson(5, 10) == [0.2366, 0.7634]
    assert N.wilson(10, 10) == [0.7225, 1.0]
    assert N.wilson(0, 0) is None


def test_k4_population_is_clean_current_week_rows_with_both_dates():
    rows = [row("Kerala", interval=0), row("Kerala", interval=3), row("Bihar", interval=7), row("Assam", interval=12),
            row("Goa", interval=203, flags=["interval_gt_60d"], quality="flagged"),     # flagged: excluded
            row("Goa", "late_reported", interval=None, date_reported=""),               # late: excluded
            row("Goa", interval=None, date_start="")]                                    # missing date: excluded
    k4 = N.k4_stats(rows)
    assert k4["k4_n"] == 4 and k4["k4_median"] == 5 and k4["k4_iqr"] == [2.25, 8.25]
    assert k4["k4_le7_share"] == 0.75 and k4["k4_le7_ci"] == N.wilson(3, 4)
    assert k4["k4_excluded"] == {"flagged": 1, "late_reported": 1, "missing_date": 1}
    sens = N.compute(rows, [header()])["k4_sensitivity_incl_flagged"]
    assert sens["k4_n"] == 5 and sens["k4_median"] == 7          # the flagged 203-day row is back in


def test_compute_corpus_keys():
    rows = [row("Kerala", interval=1), row("Kerala", "late_reported"),
            row("Gujarat", "late_reported", ["section_ambiguous"], quality="flagged"),
            row("West Bengal", sha=SHA_B, interval=1, flags=["interval_negative"], quality="flagged")]
    hdrs = [header(), dict(header(SHA_B, week=3, submitted=13), bulletin_year=2026)]
    out = N.compute(rows, hdrs)
    assert (out["rows_total"], out["rows_clean"], out["n_bulletins"], out["n_weeks_covered"]) == (4, 2, 2, 2)
    assert out["k2_header_present_pct"] == 100.0 and out["k2_consistent_pct"] == 100.0 and out["k2_errata_n"] == 0
    assert out["k4b_late_share"] == round(1 / 4, 4)   # locked: follow-up row out of the numerator, in the denominator
    assert out["wk3_2026_header_submitted"] == 13
    assert out["n_jurisdictions"] == 36


def test_merge_keeps_lane_b_values_and_stubs_every_required_key():
    merged = N.merge({"k1_ours": 0.97, "rows_total": 1, "extra": "x"}, {"rows_total": 7006})
    assert merged["k1_ours"] == 0.97 and merged["rows_total"] == 7006 and merged["extra"] == "x"
    assert all(k in merged for k in N.REQUIRED_KEYS)
    assert merged["n_forms"] is None and merged["freeze_commit"] is None


def test_required_keys_match_prereg():
    assert len(N.REQUIRED_KEYS) == 24 and "freeze_commit" in N.REQUIRED_KEYS


def test_main_writes_json(tmp_path):
    from a.matrix import CELL_FIELDS  # noqa: F401  (outputs written by a.parse.write_csv)
    from a.parse import HEADER_FIELDS, OUTBREAK_FIELDS, write_csv
    write_csv(tmp_path / "outbreaks.csv", [row("Kerala", interval=1)], OUTBREAK_FIELDS)
    write_csv(tmp_path / "week_headers.csv", [header()], HEADER_FIELDS)
    assert N.main(["--outputs", str(tmp_path)]) == 0
    data = json.loads((tmp_path / "numbers.json").read_text())
    assert data["rows_total"] == 1 and data["k1_ours"] is None


@pytest.mark.parametrize("key", ["n_forms", "k1_ours", "k3_kappa", "freeze_commit"])
def test_lane_b_and_shift2_keys_are_not_computed_here(key):
    assert key not in N.compute([row("Kerala", interval=1)], [header()])


def test_n_forms_counts_records_717_rows(tmp_path):
    from a.parse import HEADER_FIELDS, OUTBREAK_FIELDS, write_csv
    write_csv(tmp_path / "outbreaks.csv", [row("Kerala", interval=1)], OUTBREAK_FIELDS)
    write_csv(tmp_path / "week_headers.csv", [header()], HEADER_FIELDS)
    N.main(["--outputs", str(tmp_path)])
    assert json.loads((tmp_path / "numbers.json").read_text())["n_forms"] is None     # no records_717.csv yet
    (tmp_path / "records_717.csv").write_text("row_id,x\na,1\nb,2\n")
    N.main(["--outputs", str(tmp_path)])
    assert json.loads((tmp_path / "numbers.json").read_text())["n_forms"] == 2


def test_gdrive_bulletins_counted_from_manifest(tmp_path):
    m = tmp_path / "manifest.csv"
    m.write_text("bulletin_year,host,url\n2024,gdrive,u1\n2024,gdrive,u2\n2025,idsp,u3\n")
    assert N.gdrive_bulletins(m) == 2
    assert N.gdrive_bulletins(tmp_path / "missing.csv") is None
