"""Lane B evaluation tests. Run: SILENTSTATES_OFFLINE=1 python -m pytest eval/tests -q"""
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import check_gt  # noqa: E402
import common as C  # noqa: E402
import eval as E  # noqa: E402
import fixtures as FX  # noqa: E402

ROOT = HERE.parents[1]


# --- normalisation -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("raw,iso", [
    ("2025-03-01", "2025-03-01"), ("01-03-2025", "2025-03-01"), ("1/3/2025", "2025-03-01"),
    ("01.03.25", "2025-03-01"), ("05/12/2 025", "2025-12-05"), ("", ""), (None, ""),
    ("31-02-2025", "31-02-2025"), ("01-03-2O25", "01-03-2o25"),
])
def test_norm_date(raw, iso):
    assert C.norm_date(raw) == iso


def test_strings_casefold_and_collapse_but_no_fuzzy_credit():
    assert C.field_match("district", "North  24 Parganas", "north 24 parganas")
    assert not C.field_match("district", "North 24 Parganas", "North 24 Pargana")
    assert C.field_match("uid", "AS/LAK/2025/26/1115", "AS/LAK/2025/26/11 15")
    assert C.field_match("cases", "012", "12")
    assert not C.field_match("deaths", "", "0")  # blank is not zero


# --- metrics -----------------------------------------------------------------------------------------------------
def test_wilson_known_values():
    assert C.wilson(0, 0) is None
    assert C.wilson(120, 120) == [0.969, 1.0]
    lo, hi = C.wilson(60, 120)
    assert lo == pytest.approx(0.4119, abs=1e-4) and hi == pytest.approx(0.5881, abs=1e-4)  # hand: 0.5 ± 1.96·sqrt(0.00215)/1.032


def test_kappa_textbook_example():
    # 2x2 table a=20 (yes,yes) b=5 c=10 d=15 -> po=0.70, pe=0.50 -> kappa 0.40
    a = [1] * 20 + [1] * 5 + [0] * 10 + [0] * 15
    b = [1] * 20 + [0] * 5 + [1] * 10 + [0] * 15
    assert C.cohen_kappa(a, b) == pytest.approx(0.4)
    assert C.cohen_kappa([0, 0], [0, 0]) is None  # degenerate: undefined, never reported as perfect


def test_macro_f1_excludes_undefined_actions():
    macro, per, n = C.macro_f1({"x": [1, 0], "y": [0, 0]}, {"x": [1, 1], "y": [0, 0]})
    assert per["y"] is None and n == 1 and macro == pytest.approx(2 / 3)


# --- SPLIT + ground truth ----------------------------------------------------------------------------------------
def test_real_split_hash_and_sets():
    s = C.load_split(ROOT / "ground_truth" / "SPLIT.md")
    assert len(s) == 25 and sum(r["set"] == "holdout" for r in s) == 15
    assert len({r["pdf_sha256"] for r in s}) == 25


def test_tampered_split_is_rejected(tmp_path):
    text = (ROOT / "ground_truth" / "SPLIT.md").read_text().replace("holdout,6eb6", "irr,6eb6", 1)
    (tmp_path / "SPLIT.md").write_text(text)
    with pytest.raises(C.SplitError):
        C.load_split(tmp_path / "SPLIT.md")


def test_check_gt_never_prints_label_values(tmp_path, capsys):
    d = FX.build(tmp_path)
    lines = []
    check_gt.run(d["gt"], d["gt"] / "SPLIT.md", d["root"] / "schema.json", d["root"] / "data" / "manifest.csv",
                 True, True, out=lines.append)
    assert not any(FX.SECRET in ln or "Thrissur" in ln for ln in lines)


def test_check_gt_flags_leakage_between_sets(tmp_path):
    d = FX.build(tmp_path)
    # Put a holdout coordinate into the IRR file.
    p = d["gt"] / "varun_irr.csv"
    txt = p.read_text().replace(FX.PDF_C + ",c.pdf,4,1", FX.PDF_A + ",a.pdf,3,1")
    p.write_text(txt)
    lines = []
    rc = check_gt.run(d["gt"], d["gt"] / "SPLIT.md", d["root"] / "schema.json", d["root"] / "data" / "manifest.csv",
                      False, True, out=lines.append)
    assert rc == 1 and any("leakage" in ln for ln in lines)


def test_check_gt_rejects_non_iso_dates_and_noncanonical_state(tmp_path):
    d = FX.build(tmp_path)
    p = d["gt"] / "k1_rows.csv"
    p.write_text(p.read_text().replace("2025-03-01", "01/03/2025").replace(",Kerala,", ",KERALA,"))
    lines = []
    rc = check_gt.run(d["gt"], d["gt"] / "SPLIT.md", d["root"] / "schema.json", d["root"] / "data" / "manifest.csv",
                      False, True, out=lines.append)
    assert rc == 1
    assert any("date_start date_not_iso" in ln for ln in lines) and any("state_not_canonical" in ln for ln in lines)


# --- scoring -----------------------------------------------------------------------------------------------------
def test_holdout_scoring_matches_hand_computed_fixture(tmp_path):
    d = FX.build(tmp_path)
    rec = E.score_holdout(d["root"], d["outputs"], d["gt"], True, True, "x", d["outputs"] / "records_717.csv",
                          d["outputs"] / "llm_717.csv", d["outputs"] / "ablation.json")
    a = rec["k1"]["arms"]
    assert a["ours"]["acc"] == FX.EXPECTED["k1_ours"] and a["ours"]["n"] == 16
    assert a["naive_default"]["acc"] == FX.EXPECTED["k1_naive_default"] and a["naive_default"]["unmatched"] == 1
    assert a["naive_tuned"]["acc"] == FX.EXPECTED["k1_naive_tuned"]
    assert rec["k3"]["arms"]["rules"]["acc"] == FX.EXPECTED["k3_rules_acc"]
    assert rec["k3"]["arms"]["llm"]["missing_rows"] == 1
    assert rec["k3"]["llm_cost_usd"] == 0.01
    up = E.numbers_from_first_record(rec)
    assert up["k1_baseline"] == 0.9375 and up["freeze_commit"] == "x"


def test_k1_verdict_rules():
    mk = lambda acc, lo, hi: {"acc": acc, "ci": [lo, hi]}
    assert E.k1_verdict(mk(0.97, 0.93, 0.99), {"a": mk(0.6, 0.5, 0.7), "b": mk(0.7, 0.6, 0.8)})[2].startswith("PASS")
    assert E.k1_verdict(mk(0.97, 0.93, 0.99), {"a": mk(0.9, 0.85, 0.94)})[2].startswith("DEMOTED: delta")
    assert E.k1_verdict(mk(0.85, 0.8, 0.9), {"a": mk(0.5, 0.4, 0.6)})[2].startswith("DEMOTED: ours < 0.90")


def test_run_all_is_holdout_safe_and_merges_only_lane_b_keys(tmp_path):
    d = FX.build(tmp_path)
    out = d["root"] / "eval" / "RESULTS.md"
    rc, updates, sec = E.run_all(d["root"], out, d["outputs"] / "numbers.json", d["outputs"], d["gt"])
    text = out.read_text()
    assert FX.SECRET not in text and "Thrissur" not in text
    assert not any(k.startswith("k1_") or k in ("k3_rules_f1", "k3_llm_f1") for k in updates)
    nums = json.loads((d["outputs"] / "numbers.json").read_text())
    assert nums["rows_total"] == 3 and nums["k1_ours"] is None
    assert "NOT STARTED" in text and "BLOCKED" in text


def test_merge_numbers_refuses_lane_a_keys(tmp_path):
    p = tmp_path / "n.json"
    p.write_text("{}")
    with pytest.raises(ValueError):
        E.merge_numbers(p, {"rows_total": 1})


def test_holdout_cli_refuses_without_freeze_tag(capsys):
    rc = E.main(["--holdout", "--k1", "--record-commit", "--numbers", "/nonexistent/n.json"])
    assert rc == 3 and "refusing" in capsys.readouterr().out


def test_selftest_passes():
    assert E.selftest() == 0


def test_uid_field_scores_printed_string_for_every_arm():
    assert E.pred_value({"uid": "", "uid_raw": "0R/KHO/2025/26/1164"}, "uid") == "0R/KHO/2025/26/1164"
    assert E.pred_value({"uid": "OR/KHO/2025/26/1164", "uid_raw": "x"}, "uid") == "OR/KHO/2025/26/1164"
    assert E.pred_value({"cases": None}, "cases") is None


def test_unmatched_row_scores_zero_on_all_eight_fields(tmp_path):
    lab = dict(FX.L1, uid="ZZ/NOPE/2025/1/1")
    s = E.score_k1([lab], E.load_ours(FX.build(tmp_path)["outputs"] / "outbreaks.csv"))
    assert s["correct"] == 0 and s["n"] == 8 and s["unmatched"] == 1


def test_check_gt_flags_k1_k3_uid_disagreement(tmp_path):
    d = FX.build(tmp_path)
    p = d["gt"] / "k3_actions.csv"
    p.write_text(p.read_text().replace("KL/TSR/2025/10/5", "KL/TSR/2025/10/99"))
    lines = []
    rc = check_gt.run(d["gt"], d["gt"] / "SPLIT.md", d["root"] / "schema.json", d["root"] / "data" / "manifest.csv",
                      True, True, out=lines.append)
    assert rc == 1 and any("uid differs from k1_rows.csv" in ln for ln in lines)
    assert not any("KL/TSR" in ln for ln in lines)  # the value itself is never printed


def test_irr_kappa_is_computed_only_from_complete_second_annotation(tmp_path):
    d = FX.build(tmp_path)
    # 10-row IRR split needed: rebuild SPLIT with 10 irr coordinates and two identical-but-for-one-decision files.
    draw = [("irr", f"{i + 10:02d}" * 32, 2025, 1, 4, 1, f"irr{i}.pdf") for i in range(1, 11)]
    draw = [(s, p[:64], y, w, pg, k, f) for s, p, y, w, pg, k, f in draw] + FX.DRAW[1:]
    (d["gt"] / "SPLIT.md").write_text(FX.split_md(draw))
    FX._write(d["root"] / "data" / "manifest.csv", ["sha256", "file"], [{"sha256": p, "file": f} for _, p, *_r, f in draw])
    base = dict(n_human="", uid="GJ/AMD/2025/1/1", state="Gujarat", district="A", disease_raw="B", cases="1",
                deaths="0", date_start="2025-01-01", date_reported="2025-01-02")
    a_rows, b_rows = [], []
    for i, (_, p, _y, _w, pg, k, f) in enumerate(draw[:10]):
        era_a = {a: ("1" if j <= i % 7 else "0") for j, a in enumerate(FX.ERA)}
        era_b = dict(era_a)
        if i == 0:
            era_b["ERA7_coordination_mechanism"] = "1"  # one disagreement in 70 decisions
        a_rows.append({"pdf_sha256": p, "file": f, "page": pg, "k": k, **base, **era_a})
        b_rows.append({"pdf_sha256": p, "file": f, "page": pg, "k": k, **base, **era_b})
    FX._write(d["gt"] / "varun_irr.csv", FX.K1_HDR + FX.ERA, a_rows)
    FX._write(d["gt"] / "zainab_irr.csv", FX.K1_HDR + FX.ERA, b_rows)
    _, updates, sec = E.run_all(d["root"], d["root"] / "eval" / "R.md", d["outputs"] / "numbers.json", d["outputs"], d["gt"])
    xa = [int(r[a]) for r in a_rows for a in FX.ERA]
    xb = [int(r[a]) for r in b_rows for a in FX.ERA]
    assert updates["k3_kappa"] == round(C.cohen_kappa(xa, xb), 4) and 0.9 < updates["k3_kappa"] < 1
    # Blank one cell in the second annotation -> kappa must not be computed.
    b_rows[3]["district"] = ""
    FX._write(d["gt"] / "zainab_irr.csv", FX.K1_HDR + FX.ERA, b_rows)
    _, updates, _ = E.run_all(d["root"], d["root"] / "eval" / "R.md", d["outputs"] / "numbers.json", d["outputs"], d["gt"])
    assert "k3_kappa" not in updates


def test_scored_inputs_dirty_detects_changes(tmp_path):
    import subprocess
    r = tmp_path
    subprocess.run(["git", "init", "-q", str(r)], check=True)
    (r / "a").mkdir()
    (r / "a" / "x.py").write_text("1\n")
    subprocess.run(["git", "-C", str(r), "add", "."], check=True)
    subprocess.run(["git", "-C", str(r), "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-qm", "x"], check=True)
    assert E.scored_inputs_dirty(r) == []
    (r / "a" / "x.py").write_text("2\n")
    assert len(E.scored_inputs_dirty(r)) == 1
