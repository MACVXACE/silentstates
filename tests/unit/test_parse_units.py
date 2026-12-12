"""A3: pure-function tests for a/parse.py stages S0-S2, S4-S5. No PDFs needed."""
from datetime import date

import pytest

from a import parse as P


def w(text, top=100.0, x0=10.0, x1=None, upright=True):
    return {"text": text, "x0": x0, "x1": x1 if x1 is not None else x0 + 5 * len(text),
            "top": top, "bottom": top + 8, "upright": upright}


def chars(n_upright, n_rotated):
    return [{"upright": True}] * n_upright + [{"upright": False}] * n_rotated


# ---------------- S0 page classification ----------------

def test_s0_header_page_both_label_variants():
    for sep in ("/", "-"):
        text = f"Reporting Status of States{sep}UT's\nNo. of States{sep}UT's Submitted ..."
        assert P.classify(text, chars(100, 0), page_number=1) == "header"


def test_s0_header_only_on_page_1():
    text = "Reporting Status of States/UT's"
    assert P.classify(text, chars(100, 0), page_number=2) == "other"


def test_s0_chart_when_over_30pct_rotated():
    assert P.classify("A cu te", chars(69, 31), page_number=5) == "chart"
    # exactly 30% is not "over 30%"
    assert P.classify("some prose", chars(70, 30), page_number=5) == "other"


def test_s0_table_by_header_tokens():
    text = ("Unique ID. Name of State/UT Name of District Disease/ Illness No. of Cases "
            "No. of Deaths Date of Start Date of Reporting Current Status Comments")
    assert P.classify(text, chars(100, 0), page_number=3) == "table"


def test_s0_table_by_uid_without_header_row():
    text = "KL/MLP/2026/14 Kerala Malappuram Hepatitis A 12 0"
    assert P.classify(text, chars(100, 0), page_number=4) == "table"


def test_s0_other():
    assert P.classify("Ministry of Health and Family Welfare.", chars(10, 0), page_number=17) == "other"
    assert P.classify("", [], page_number=9) == "other"


# ---------------- S1 words ----------------

def test_s1_drops_non_upright_words():
    words = [w("Acute"), w("A", upright=False), w("cu", upright=False)]
    assert [x["text"] for x in P.keep_upright(words)] == ["Acute"]


# ---------------- S2 noise strip ----------------

@pytest.mark.parametrize("line", [
    "4746325/2026/O/O IDSP-NCDC",
    "File No. T18015/27/22-23(PartIII) (Computer No. 8390157)",
    "1 | Page",
    "12 | Pa ge",
    "NATIONAL CENTRE FOR DISEASE CONTROL",
    "22 Sham Nath Marg, Civil Lines, Delhi-110054",
    "Tel No. 23913148, Fax No. 23922677; www.idsp.nic.in",
])
def test_s2_noise_lines_detected(line):
    assert P.is_noise_line(line)


@pytest.mark.parametrize("line", [
    "AP/CHI/2025/26/110 Andhra Chittoor Acute 64 0 22-06-2025 23-06-2025 Under Control",
    "the outbreak. Approximately, 1000",
    "INTEGRATED DISEASE SURVEILLANCE PROGRAMME",
    "Page",
])
def test_s2_table_lines_kept(line):
    assert not P.is_noise_line(line)


def test_s2_strip_noise_removes_whole_line_and_sets_flag():
    words = [
        w("4746325/2026/O/O", top=50, x0=10), w("IDSP-NCDC", top=50.8, x0=100),
        w("KL/MLP/2026/14", top=120, x0=10), w("Kerala", top=120, x0=100),
        w("3", top=800, x0=10), w("|", top=800, x0=20), w("Pa", top=800, x0=30), w("ge", top=800, x0=45),
    ]
    kept, stripped = P.strip_noise(words)
    assert [x["text"] for x in kept] == ["KL/MLP/2026/14", "Kerala"]
    assert stripped is True


def test_s2_strip_noise_no_flag_when_clean():
    words = [w("KL/MLP/2026/14", top=120), w("Kerala", top=120, x0=100)]
    kept, stripped = P.strip_noise(words)
    assert kept == words and stripped is False


# ---------------- S4 UID anchoring ----------------

@pytest.mark.parametrize("tok,uid,flags", [
    ("AP/PAP/2026/3/56", "AP/PAP/2026/3/56", []),
    ("AS/LAK/2025/26/1115", "AS/LAK/2025/26/1115", []),
    ("UP/BAL/2023/52/1234", "UP/BAL/2023/52/1234", []),          # 2023 late-reported
    ("KL/MLP/2026/14", "KL/MLP/2026/14", ["uid_missing_week_segment"]),  # Kerala
    ("DL/NDEL/2025/4/7", "DL/NDEL/2025/4/7", []),
])
def test_s4_parse_uid_valid(tok, uid, flags):
    assert P.parse_uid(tok) == (uid, flags)


@pytest.mark.parametrize("tok", ["Andhra", "AP/PAP/2026/3/56/1", "ap/pap/2026/3/56", "AP/P/2026/3/56", "AP/PAP/1999/3/56"])
def test_s4_parse_uid_invalid(tok):
    assert P.parse_uid(tok) == (None, [])


def test_s4_anchor_split_repair_two_corpus_cases():
    col0 = [w("AS/LAK/2025/26/11", top=100), w("15", top=110),
            w("AP/CHI/2025/26/110", top=200), w("9", top=210)]
    anchors = P.anchor_uids(col0)
    assert [(a["uid"], a["uid_raw"], a["flags"]) for a in anchors] == [
        ("AS/LAK/2025/26/1115", "AS/LAK/2025/26/11 15", ["uid_split_repaired"]),
        ("AP/CHI/2025/26/1109", "AP/CHI/2025/26/110 9", ["uid_split_repaired"]),
    ]
    assert [a["top"] for a in anchors] == [100, 200]


def test_s4_anchor_no_repair_when_next_token_is_another_uid():
    col0 = [w("AS/LAK/2025/26/11", top=100), w("AS/LAK/2025/26/12", top=150)]
    assert [a["uid"] for a in P.anchor_uids(col0)] == ["AS/LAK/2025/26/11", "AS/LAK/2025/26/12"]
    assert all(a["flags"] == [] for a in P.anchor_uids(col0))


def test_s4_anchor_kerala_missing_week_segment():
    anchors = P.anchor_uids([w("KL/MLP/2026/14", top=100)])
    assert anchors[0]["uid"] == "KL/MLP/2026/14"
    assert anchors[0]["flags"] == ["uid_missing_week_segment"]


def test_s4_mangled_uid_kept_as_unparsed_not_dropped():
    anchors = P.anchor_uids([w("AP/PAP/2O26/3/56", top=100)])
    assert anchors == [{"uid": None, "uid_raw": "AP/PAP/2O26/3/56", "top": 100, "flags": ["uid_unparsed"]}]


def test_s4_zero_for_letter_typo_kept_as_unparsed():
    # Wk 26 2025 prints Odisha UIDs as "0R/..." (zero-R), wrapped like other UIDs
    anchors = P.anchor_uids([w("0R/CUT/2025/26/116", top=100), w("5", top=110)])
    assert anchors == [{"uid": None, "uid_raw": "0R/CUT/2025/26/116 5", "top": 100, "flags": ["uid_unparsed"]}]


def test_s0_table_by_typo_uid():
    assert P.classify("0R/CUT/2025/26/116 Odisha Cuttack Acute 48 0", chars(100, 0), page_number=26) == "table"


def test_s4_non_uid_col0_words_are_not_anchors():
    assert P.anchor_uids([w("Unique", top=50), w("ID.", top=58), w("TB/HIV/AIDS", top=70), w("21/10/2025", top=80)]) == []


def test_s4_row_bands():
    anchors = [{"top": 100}, {"top": 180}, {"top": 300}]
    assert P.row_bands(anchors, page_bottom=842) == [(100, 180), (180, 300), (300, 842)]


def test_s4_assign_columns_by_x_centre():
    bounds = [50, 100]  # 3 columns: <50, 50-100, >=100
    words = [w("a", x0=10, x1=20), w("b", x0=60, x1=70), w("c", x0=45, x1=75), w("d", x0=120, x1=130)]
    assert P.assign_columns(words, bounds) == [0, 1, 1, 2]


# ---------------- S5 cell repair ----------------

WK_START, WK_END = date(2025, 12, 1), date(2025, 12, 7)


@pytest.mark.parametrize("tokens,iso,flags", [
    (["05/12/2", "025"], "2025-12-05", ["date_split_repaired", "date_format_slash"]),
    (["03-03-", "2025"], "2025-03-03", ["date_split_repaired"]),
    (["22-06-2025"], "2025-06-22", []),
    (["05/12/2025"], "2025-12-05", ["date_format_slash"]),
    (["01.12.2025"], "2025-12-01", []),
])
def test_s5_repair_date(tokens, iso, flags):
    assert P.repair_date(tokens, WK_START, WK_END) == (iso, " ".join(tokens), flags)


def test_s5_repair_date_split_2026_example():
    assert P.repair_date(["03-03-", "2026"], date(2026, 3, 2), date(2026, 3, 8)) == \
        ("2026-03-03", "03-03- 2026", ["date_split_repaired"])


@pytest.mark.parametrize("tokens", [
    ["22-12-2025"],   # > week_end + 14 d
    ["26-10-2024"],   # < week_start - 400 d
    ["31-02-2025"],   # not a calendar date
    ["21.10.23"],     # two-digit year outside the window (A4: 2-digit years parse, e.g. 2024 "03-01-24")
    ["Under", "Control"],
    [],
])
def test_s5_repair_date_unparsed_keeps_raw(tokens):
    assert P.repair_date(tokens, WK_START, WK_END) == (None, " ".join(tokens), ["date_unparsed"])


def test_s5_date_window_edges_inclusive():
    assert P.repair_date(["27-10-2024"], WK_START, WK_END)[0] == "2024-10-27"   # exactly start - 400 d
    assert P.repair_date(["21-12-2025"], WK_START, WK_END)[0] == "2025-12-21"   # exactly end + 14 d


@pytest.mark.parametrize("tokens,val", [(["00"], 0), (["0"], 0), (["64"], 64), (["1", "2"], 12)])
def test_s5_parse_count(tokens, val):
    assert P.parse_count(tokens) == val


@pytest.mark.parametrize("tokens", [[], ["NA"], ["1,234"], ["-"], ["12*"]])
def test_s5_parse_count_unparsed(tokens):
    assert P.parse_count(tokens) is None


@pytest.mark.parametrize("tokens,state,flags", [
    (["Andhra", "Pradesh"], "Andhra Pradesh", []),
    (["Arunachal", "Pradesh"], "Arunachal Pradesh", []),
    (["Arunachal", "Pradsh"], "Arunachal Pradesh", ["state_fuzzy_matched"]),
    (["Tamil", "Nadu"], "Tamil Nadu", []),
    (["Delhi"], "Delhi", []),
    (["Andhra"], None, ["state_unresolved"]),
    ([], None, ["state_unresolved"]),
])
def test_s5_resolve_state(tokens, state, flags):
    assert P.resolve_state(tokens) == (state, flags)


def test_s5_resolve_state_never_confuses_the_two_pradeshes():
    assert P.resolve_state(["Andhra", "Pradesh"])[0] != "Arunachal Pradesh"
    assert P.resolve_state(["Arunachal", "Pradesh"])[0] != "Andhra Pradesh"


def _cells(**over):
    base = {"uid": [], "state": [], "district": ["Chittoor"], "disease": ["Acute", "Diarrhoeal", "Disease"],
            "cases": ["64"], "deaths": ["00"], "start": ["22-06-2025"], "reporting": ["23-06-2025"],
            "status": ["Under", "Control"], "comments": ["Cases", "were", "reported."]}
    base.update(over)
    return base


def test_s5_repair_cells_ap_trap_state_from_state_column_only():
    ws, we = date(2026, 3, 2), date(2026, 3, 8)
    aru = P.repair_cells(_cells(uid=["AP/PAP/2026/3/56"], state=["Arunachal", "Pradesh"],
                                start=["01-03-2026"], reporting=["03-03-2026"]), ws, we)
    andh = P.repair_cells(_cells(uid=["AP/ANA/2026/9/303"], state=["Andhra", "Pradesh"],
                                 start=["01-03-2026"], reporting=["03-03-2026"]), ws, we)
    assert aru["state"] == "Arunachal Pradesh"
    assert andh["state"] == "Andhra Pradesh"
    # empty State column: never fall back to the UID prefix
    none = P.repair_cells(_cells(uid=["AP/PAP/2026/3/56"], state=[]), ws, we)
    assert none["state"] is None and "state_unresolved" in none["flags"]


def test_s5_repair_cells_never_reads_dates_from_comments():
    out = P.repair_cells(_cells(start=[], reporting=[], comments=["Lab", "sample", "on", "21.10.25", "and", "05-12-2025"]),
                         WK_START, WK_END)
    assert out["date_start"] is None and out["date_reported"] is None
    assert out["date_start_raw"] == "" and out["date_reported_raw"] == ""
    assert out["flags"].count("date_unparsed") == 1  # flags are unique
    assert out["action_text"] == "Lab sample on 21.10.25 and 05-12-2025"


def test_s5_repair_cells_full_row():
    out = P.repair_cells(_cells(state=["Andhra", "Pradesh"], start=["05/12/2", "025"], reporting=["06-12-2025"]),
                         WK_START, WK_END)
    assert out == {
        "state": "Andhra Pradesh", "district": "Chittoor", "disease_raw": "Acute Diarrhoeal Disease",
        "cases": 64, "deaths": 0,
        "date_start": "2025-12-05", "date_reported": "2025-12-06",
        "date_start_raw": "05/12/2 025", "date_reported_raw": "06-12-2025",
        "status": "Under Control", "action_text": "Cases were reported.",
        "flags": ["date_split_repaired", "date_format_slash"],
    }


def test_s5_repair_cells_unparsed_counts_flagged():
    out = P.repair_cells(_cells(state=["Kerala"], cases=["NA"], deaths=[]), WK_START, WK_END)
    assert out["cases"] is None and out["deaths"] is None
    assert "cases_unparsed" in out["flags"] and "deaths_unparsed" in out["flags"]
