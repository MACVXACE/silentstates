"""A7: scripts/check_numbers.py."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import check_numbers as C  # noqa: E402


def setup(tmp_path, doc_text, numbers=None):
    n = tmp_path / "numbers.json"
    n.write_text(json.dumps(numbers if numbers is not None else {"rows_total": 7006, "k1_ours": None,
                                                                 "k4_iqr": [0, 2], "k2_header_present_pct": 100.0}))
    d = tmp_path / "README.md"
    d.write_text(doc_text)
    return str(n), str(d)


def test_resolved_placeholders_pass(tmp_path, capsys):
    n, d = setup(tmp_path, "We parse {{rows_total}} rows.\n")
    assert C.main(["--numbers", n, "--docs", d]) == 0
    assert "-> OK" in capsys.readouterr().out


def test_unknown_key_fails_even_with_allow_pending(tmp_path, capsys):
    n, d = setup(tmp_path, "{{rows_totl}}\n")
    assert C.main(["--numbers", n, "--docs", d, "--allow-pending"]) == 1
    assert "unknown_key {{rows_totl}}" in capsys.readouterr().out


def test_null_placeholder_is_pending(tmp_path, capsys):
    n, d = setup(tmp_path, "K1 {{k1_ours}}\n")
    assert C.main(["--numbers", n, "--docs", d]) == 1
    assert "PENDING" in capsys.readouterr().out and C.main(["--numbers", n, "--docs", d, "--allow-pending"]) == 0


def test_missing_doc_is_skipped_cleanly(tmp_path, capsys):
    n, _ = setup(tmp_path, "")
    assert C.main(["--numbers", n, "--docs", str(tmp_path / "nope.md")]) == 0
    assert "SKIP" in capsys.readouterr().out


def test_missing_numbers_json_fails(tmp_path):
    assert C.main(["--numbers", str(tmp_path / "x.json"), "--docs", "README.md"]) == 1


def test_literals_listed_for_review_but_not_errors(tmp_path, capsys):
    n, d = setup(tmp_path, "7006 rows, 100% headers, 774 dengue, see PMC13479492 and `make 2`, IQR 0–2.\n")
    assert C.main(["--numbers", n, "--docs", d]) == 0
    out = capsys.readouterr().out
    assert "774@1" in out and "7006@" not in out and "PMC" not in out and "100%@" not in out


def test_literal_numbers_skip_placeholders_code_and_urls():
    assert C.literal_numbers("{{rows_total}} `make 10` https://x.org/a/805895871763230500.pdf#page=3 eval/2.md") == []
    assert C.literal_numbers("6,948 outbreaks, 78.31% S, wk 41, 30, done") == ["6,948", "78.31%", "41", "30"]
    assert C.literal_numbers("| 0:30 | 7-1-7 since 2021, 2024–26") == ["26"]
    assert C.literal_numbers("1. **NCDC**") == []
