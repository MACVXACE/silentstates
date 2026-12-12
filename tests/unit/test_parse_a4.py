"""A4: pure-function tests for a/parse.py S2 (inline stamp), S3, S4 (ruled bands), S5 (aliases, 2-digit years),
S6-S9. No PDFs needed."""
from datetime import date

import pytest

from a import parse as P


def w(text, top=100.0, x0=10.0, x1=None, upright=True):
    return {"text": text, "x0": x0, "x1": x1 if x1 is not None else x0 + 5 * len(text),
            "top": top, "bottom": top + 8, "upright": upright}


# ---------------- S2 inline e-office stamp ----------------

def test_s2_inline_stamp_tokens_stripped_when_sharing_a_line_with_table_text():
    words = [w("4746325/2026/O/O", top=200, x0=10), w("IDSP-NCDC", top=200.5, x0=90),
             w("Cases", top=200, x0=640), w("were", top=200, x0=670), w("reported", top=200, x0=700)]
    kept, dropped = P.strip_noise_words(words)
    assert [x["text"] for x in kept] == ["Cases", "were", "reported"]
    assert [x["text"] for x in dropped] == ["4746325/2026/O/O", "IDSP-NCDC"]
    assert P.strip_noise(words)[1] is True


def test_s2_stamp_like_number_without_idsp_suffix_is_kept():
    words = [w("4746325/2026/O/O", top=200, x0=10), w("Cases", top=200, x0=640)]
    kept, dropped = P.strip_noise_words(words)
    assert len(kept) == 2 and dropped == []


# ---------------- S3 column model ----------------

# Wk 49 2025 page 3 header (x0 from the PDF; widths approximated)
HEADER_WK49 = [
    w("Date", 50.5, 492, 510), w("of", 50.5, 514, 522),
    w("Name", 56.3, 203, 226), w("of", 56.3, 230, 238), w("Name", 56.3, 275, 298), w("of", 56.3, 302, 310),
    w("No.", 56.3, 411, 424), w("of", 56.3, 428, 436), w("No.", 56.3, 447, 460), w("of", 56.3, 464, 472),
    w("Date", 56.3, 539, 557), w("of", 56.3, 562, 570),
    w("Unique", 62.1, 84, 114), w("ID.", 62.1, 118, 131), w("Disease-", 62.1, 335, 370), w("Illness", 62.1, 372, 400),
    w("Start", 62.1, 491, 511), w("of", 62.1, 515, 523), w("Current", 62.1, 583, 616), w("Status", 62.1, 620, 648),
    w("Comments-", 62.1, 659, 706), w("Action", 62.1, 710, 738), w("Taken", 62.1, 741, 767),
    w("State-UT", 67.8, 201, 240), w("District", 67.8, 277, 310), w("Cases", 67.8, 411, 436),
    w("Deaths", 67.8, 445, 475), w("Reporting", 67.8, 533, 575),
    w("Outbreak", 73.6, 486, 525),
]


def test_s3_find_header_ten_columns_in_x_order():
    model = P.find_header(HEADER_WK49, uid_tops=[88.4])
    assert model["columns"] == P.COLUMNS
    assert len(model["bounds"]) == 9
    assert model["bounds"] == sorted(model["bounds"])
    assert model["top"] == 50.5 and model["bottom"] == 73.6 + 8


def test_s3_find_header_assigns_corpus_row_tokens():
    model = P.find_header(HEADER_WK49, uid_tops=[88.4])
    row = [w("AP/YSR/2025/49/2161", 88.4, 54, 148), w("Andhra", 88.4, 202, 228), w("Y.S.R.", 88.4, 278, 300),
           w("Food", 88.4, 355, 372), w("11", 88.4, 418, 426), w("0", 88.4, 459, 464),
           w("29/11/2", 88.4, 490, 518), w("01/12/", 88.4, 540, 563), w("Under", 88.4, 600, 622),
           w("Cases", 88.4, 659, 683)]
    names = [model["columns"][i] for i in P.assign_columns(row, model["bounds"])]
    assert names == P.COLUMNS


def test_s3_late_table_without_reporting_column():
    hdr = [x for x in HEADER_WK49 if x["text"] != "Reporting"]
    model = P.find_header(hdr, uid_tops=[88.4])
    assert "reporting" not in model["columns"] and len(model["columns"]) == 9


def test_s3_header_tokens_below_first_uid_are_ignored():
    # "Cases" in a data row's comments must not stretch the Cases cluster
    assert P.find_header(HEADER_WK49[:5], uid_tops=[88.4]) is None
    row = [w("Cases", 88.4, 659, 683), w("Deaths", 92.0, 700, 730)]
    assert P.find_header(HEADER_WK49 + row, uid_tops=[88.4]) == P.find_header(HEADER_WK49, uid_tops=[88.4])


def test_s3_mid_page_header_below_a_previous_row():
    # Wk 26 2025 p31: a current-week row at the top, then the late-section header mid-page
    shifted = [dict(x, top=x["top"] + 257, bottom=x["bottom"] + 257) for x in HEADER_WK49]
    model = P.find_header(shifted, uid_tops=[50.4, 359.7])
    assert model is not None and model["top"] == 50.5 + 257


def test_s3_gap_cluster_bounds_three_columns():
    words = [w("a", x0=x, x1=x + 5) for x in (10, 12, 14, 100, 102, 104, 300, 302)]
    bounds = P.gap_cluster_bounds(words, 3)
    assert len(bounds) == 2 and 14 < bounds[0] < 100 and 104 < bounds[1] < 300


def test_s3_gap_cluster_rejects_sparse_column():
    words = [w("a", x0=10 + i * 0.1, x1=15) for i in range(99)] + [w("b", x0=500, x1=505)]
    assert P.gap_cluster_bounds(words, 2) is None  # the second column would get 1 % < 2 %


def test_s3_cases_numeric_fraction():
    assert P.cases_numeric_fraction([{"cases": ["12"]}, {"cases": ["x"]}]) == 0.5
    assert P.cases_numeric_fraction([]) == 1.0


# ---------------- S4 ruled row bands ----------------

def edge(top, x0=20, x1=800):
    return {"top": top, "x0": x0, "x1": x1}


def test_s4_row_rules_keep_only_full_width_rules():
    probes = [60, 300, 700]
    edges = [edge(223.1), edge(223.6), edge(224.7),            # row border (all columns)
             edge(144.0, 20, 130), edge(142.6, 620, 800),       # text-line boxes in single columns
             edge(397.2), edge(398.7)]
    rules = P.row_rules(edges, probes)
    assert len(rules) == 2
    assert 223 < rules[0] < 225 and 397 < rules[1] < 399


def test_s4_row_bands_ruled_vertically_centred_layout():
    # 2024 layout: UID centred in a row that runs 96..223 and 223..398
    anchors = [{"top": 155.5}, {"top": 306.7}]
    bands = P.row_bands_ruled(anchors, rules=[96.0, 223.8, 398.0], page_bottom=595)
    assert bands == [(96.0, 223.8), (223.8, 398.0)]


def test_s4_row_bands_ruled_top_aligned_layout():
    anchors = [{"top": 88.4}, {"top": 278.7}, {"top": 481.6}]
    bands = P.row_bands_ruled(anchors, rules=[86.6, 276.9, 479.8, 543.6], page_bottom=595)
    assert bands == [(86.6, 276.9), (276.9, 479.8), (479.8, 543.6)]


def test_s4_row_bands_ruled_falls_back_to_uid_tops_without_rules():
    anchors = [{"top": 100.0}, {"top": 180.0}]
    assert P.row_bands_ruled(anchors, rules=[], page_bottom=595) == [(98.0, 178.0), (178.0, 595)]


def test_page_break_continuation_with_full_width_line_on_ruled_page():
    # A row split mid-row: its second line (state tail, both date years, status) opens the next page
    model = {"columns": ["uid", "state", "start", "comments"], "bounds": [140, 300, 600], "top": 0, "bottom": 0}
    words = [w("arh", 49.5, 168, 185), w("2026", 49.5, 462, 485), w("Sub-District", 49.5, 647, 700),
             w("Surguja.", 62.0, 647, 690), w("AS/KOK/2026/36/1", 300.0, 20, 110)]
    edges = [edge(47.5), edge(288.4)]
    lay = P.layout_page(words, edges, width=842, height=595, model=model)
    assert lay["continuation"]["cells"]["state"] == ["arh"]
    assert lay["continuation"]["cells"]["comments"] == ["Sub-District", "Surguja."]


def test_s4_row_bands_capped_at_section_heading():
    anchors = [{"top": 100.0}]
    assert P.row_bands_ruled(anchors, rules=[], page_bottom=595, caps=[300.0, 50.0]) == [(98.0, 300.0)]


# ---------------- S5 aliases + 2-digit years ----------------

@pytest.mark.parametrize("tokens,state", [
    (["J&K"], "Jammu and Kashmir"),
    (["Jammu", "&", "Kashmir"], "Jammu and Kashmir"),
    (["A&N"], "Andaman and Nicobar Islands"),
    (["A", "&", "N", "Islands"], "Andaman and Nicobar Islands"),
    (["D&NH"], "Dadra and Nagar Haveli and Daman and Diu"),
    (["DNH", "&", "DD"], "Dadra and Nagar Haveli and Daman and Diu"),
    (["Orissa"], "Odisha"),
    (["Chhattisgar", "h"], "Chhattisgarh"),  # wrapped cell: spacing-insensitive exact match
    (["D&N", "Haveli"], "Dadra and Nagar Haveli and Daman and Diu"),                  # 2024-25
    (["The", "Dadra", "And", "Nagar", "Haveli", "And", "Daman", "And", "Diu"],
     "Dadra and Nagar Haveli and Daman and Diu"),                                      # 2026
])
def test_s5_alias_map_before_fuzzy(tokens, state):
    assert P.resolve_state(tokens) == (state, [])


@pytest.mark.parametrize("tokens,iso,flags", [
    (["03-01-24"], "2024-01-03", []),
    (["02/01/24"], "2024-01-02", ["date_format_slash"]),
])
def test_s5_two_digit_year(tokens, iso, flags):
    assert P.repair_date(tokens, date(2024, 1, 1), date(2024, 1, 7)) == (iso, " ".join(tokens), flags)


@pytest.mark.parametrize("tokens,iso", [(["3/9/2026"], "2026-09-03"), (["31-8-2026"], "2026-08-31")])
def test_s5_single_digit_day_or_month(tokens, iso):
    # 2026 wk 33/36 write Date of Start / Reporting as d/m/yyyy
    assert P.repair_date(tokens, date(2026, 8, 31), date(2026, 9, 6))[0] == iso


def test_s5_two_digit_year_outside_window_unparsed():
    assert P.repair_date(["21.10.23"], date(2025, 12, 1), date(2025, 12, 7))[2] == ["date_unparsed"]


def test_s5_absent_reporting_column_is_not_a_parse_failure():
    cells = {"uid": [], "state": ["Kerala"], "district": ["Ernakulam"], "disease": ["Mumps"], "cases": ["14"],
             "deaths": ["0"], "start": ["03/11/2025"], "status": ["Under", "Surveillance"], "comments": []}
    out = P.repair_cells(cells, date(2025, 12, 1), date(2025, 12, 7))
    assert out["date_reported"] is None and out["date_reported_raw"] == ""
    assert "date_unparsed" not in out["flags"]


# ---------------- S6 section headings ----------------

@pytest.mark.parametrize("text,section", [
    ("DISEASE OUTBREAKS OF PREVIOUS WEEKS REPORTED LATE", "late_reported"),
    ("District wise disease alerts/outbreaks reported in the 49 th week 2025", "current_week"),
    ("49 23 th week District wise disease alerts-outbreaks reported in the 48th week 2025", "current_week"),
    ("Cases of fever were reported from Village", None),
    ("OUTBREAKS OF PREVIOUS WEEKS REPORTED LATE", "late_reported"),                 # 2024-25 wording
    ("DISEASE OUTBREAKS OF PREVIOUS WEEKS reported from LATE", "late_reported"),     # 2026 wk 12
    ("FOLLOW UP DISEASE OUTBREAKS OF PREVIOUS WEEKS", "follow_up"),                  # 2024
])
def test_s6_section_of_line(text, section):
    assert P.section_of_line(text) == section


def test_s6_late_heading_needs_no_width_but_current_heading_does():
    late = [w(t, 56, x0, x0 + 40) for x0, t in zip(range(226, 600, 50), "OUTBREAKS OF PREVIOUS WEEKS REPORTED LATE".split())]
    assert P.heading_section(late, width=842) == "late_reported"                    # spans 43 % of the page
    prose = [w(t, 300, x0, x0 + 30) for x0, t in zip(range(600, 800, 33), "were reported in the 2nd week".split())]
    assert P.heading_section(prose, width=842) is None                              # comments column, narrow
    long = [w("x", 300, 600 + i, 605 + i) for i in range(14)] + late
    assert P.heading_section(long, width=842) is None                               # > 12 words: not a heading


def test_s6_assign_sections_across_pages():
    events = [(1, 80.0, "heading", "current_week"), (3, 88.0, "row", 0), (4, 50.0, "row", 1),
              (21, 56.0, "heading", "late_reported"), (21, 130.0, "row", 2)]
    assert P.assign_sections(events) == {0: "current_week", 1: "current_week", 2: "late_reported"}


def test_s6_row_before_any_heading_is_ambiguous():
    assert P.assign_sections([(3, 88.0, "row", 0)]) == {0: None}


# ---------------- S7 bulletin week ----------------

def test_s7_cover_range_is_authoritative():
    row = {"bulletin_year": "2025", "epi_week_first": "49", "epi_week_last": "49", "cover_range": "2025-12-01/2025-12-07"}
    wk = P.resolve_week(row)
    assert (wk["bulletin_year"], wk["epi_week_first"], wk["epi_week_last"]) == (2025, 49, 49)
    assert (wk["week_start"], wk["week_end"], wk["combined"]) == (date(2025, 12, 1), date(2025, 12, 7), False)


def test_s7_index_label_fallback_uses_iso_week():
    row = {"bulletin_year": "2024", "epi_week_first": "16", "epi_week_last": "16", "cover_range": ""}
    wk = P.resolve_week(row)
    assert (wk["week_start"], wk["week_end"]) == (date(2024, 4, 15), date(2024, 4, 21))


def test_s7_multi_week_cover_range_is_combined():
    row = {"bulletin_year": "2026", "epi_week_first": "6", "epi_week_last": "7", "cover_range": "2026-02-02/2026-02-15"}
    assert P.resolve_week(row)["combined"] is True


# ---------------- S8 page-1 header ----------------

def test_s8_header_hyphen_variant():
    text = ("Reporting Status of States-UT’s\n"
            "No. of States-UT’s Submitted outbreak report (including NIL report) 18\n"
            "No. of States-UT’s Submitted ‘NIL’ outbreak report 0")
    assert P.extract_header(text) == {"header_present": True, "header_submitted_incl_nil": 18,
                                      "header_nil": 0, "header_label_variant": "States-UT's"}


def test_s8_header_slash_variant_with_spaced_paren():
    text = ("No. of States/UT’s Submitted outbreak report ( including NIL report) 27\n"
            "No. of States/UT’s Submitted ‘NIL’ outbreak report 16")
    out = P.extract_header(text)
    assert (out["header_submitted_incl_nil"], out["header_nil"], out["header_label_variant"]) == (27, 16, "States/UT's")


def test_s8_header_absent():
    assert P.extract_header("WEEKLY OUTBREAK REPORT") == {"header_present": False, "header_submitted_incl_nil": None,
                                                          "header_nil": None, "header_label_variant": "absent"}


# ---------------- S9 emit ----------------

PROV = {"pdf_sha256": "a" * 64, "pdf_url": "https://idsp.mohfw.gov.in/WriteReadData/l892s/x.pdf",
        "bulletin_year": 2025, "epi_week_first": 38, "epi_week_last": 38}


def _fields(**over):
    base = {"state": "Andhra Pradesh", "district": "Kurnool", "disease_raw": "Food Poisoning", "cases": 16, "deaths": 0,
            "date_start": "2025-02-27", "date_reported": "2025-09-18", "date_start_raw": "27-02- 2025",
            "date_reported_raw": "18-09- 2025", "status": "Under Control", "action_text": "Cases were reported",
            "flags": ["date_split_repaired"]}
    base.update(over)
    return base


def test_s9_interval_gt_60d_kept_and_flagged():
    row = P.emit_row(_fields(), uid="AP/KUR/2025/38/1735", uid_raw="AP/KUR/2025/38/1735",
                     section="current_week", page=3, prov=PROV)
    assert row["interval_days_proxy"] == 203
    assert "interval_gt_60d" in row["flags"] and row["quality"] == "flagged"
    assert row["provenance"]["page_anchor"] == PROV["pdf_url"] + "#page=3"
    assert row["detection_separable"] is False and row["interval_kind"] == "start_to_report_proxy"
    assert len(row["row_id"]) == 16


def test_s9_negative_interval_flagged():
    row = P.emit_row(_fields(date_start="2025-09-20"), uid="U", uid_raw="U", section="current_week", page=3, prov=PROV)
    assert row["interval_days_proxy"] == -2 and "interval_negative" in row["flags"] and row["quality"] == "flagged"


def test_s9_clean_row_and_non_blocking_flags():
    row = P.emit_row(_fields(date_start="2025-09-15"), uid="U", uid_raw="U", section="current_week", page=3, prov=PROV)
    assert row["interval_days_proxy"] == 3 and row["quality"] == "clean"


def test_s9_missing_date_gives_null_interval():
    row = P.emit_row(_fields(date_reported=None), uid="U", uid_raw="U", section="late_reported", page=3, prov=PROV)
    assert row["interval_days_proxy"] is None and row["quality"] == "clean"


def test_s9_ambiguous_section_is_flagged_and_still_emitted():
    row = P.emit_row(_fields(date_start="2025-09-15"), uid="U", uid_raw="U", section=None, page=3, prov=PROV)
    assert row["section"] == "current_week" and "section_ambiguous" in row["flags"] and row["quality"] == "flagged"


def test_s9_follow_up_row_is_late_reported_and_flagged():
    row = P.emit_row(_fields(date_start="2025-09-15"), uid="U", uid_raw="U", section="follow_up", page=3, prov=PROV)
    assert row["section"] == "late_reported" and "section_ambiguous" in row["flags"] and row["quality"] == "flagged"


def test_s9_combined_bulletin_flag():
    prov = dict(PROV, epi_week_first=37)
    row = P.emit_row(_fields(date_start="2025-09-15"), uid="U", uid_raw="U", section="current_week", page=3, prov=prov)
    assert "combined_bulletin" in row["flags"]


def test_s9_week_header_consistency():
    hdr = {"header_present": True, "header_submitted_incl_nil": 3, "header_nil": 0, "header_label_variant": "States/UT's"}
    rows = [{"state": s, "section": sec} for s, sec in
            [("Kerala", "current_week"), ("Bihar", "current_week"), ("Assam", "current_week"),
             ("Goa", "current_week"), ("Delhi", "late_reported"), (None, "current_week")]]
    out = P.week_header_row(hdr, rows, PROV)
    assert (out["n_jurisdictions_listed_current"], out["n_jurisdictions_listed_any"]) == (4, 5)
    assert out["consistency"] == "header_below_listed"
    missing = P.week_header_row(P.extract_header(""), rows, PROV)
    assert missing["consistency"] == "header_missing"


def test_s4_rule_spans_keep_only_thin_rects_and_lines():
    rects = [{"top": 466.06, "bottom": 466.54, "x0": 27, "x1": 185},     # border (0.5 pt)
             {"top": 466.54, "bottom": 481.06, "x0": 191, "x1": 251}]    # cell shading (14.5 pt)
    lines = [{"top": 300.0, "bottom": 300.0, "x0": 20, "x1": 800}]
    assert P.rule_spans(rects, lines) == [{"top": 466.06, "x0": 27, "x1": 185}, {"top": 300.0, "x0": 20, "x1": 800}]


# ---------------- S5 char-wrapped words in narrow cells ----------------

def test_s5_join_char_wrapped_word_that_fills_the_cell():
    lines = [[w("Malappura", 442.8, 266, 319)], [w("m", 457.3, 288, 297)]]
    assert P.join_wrapped(lines, (266, 320)) == ["Malappuram"]  # extent = observed words on the page


def test_s5_no_join_for_word_wrap_or_capitalised_next_line():
    assert P.join_wrapped([[w("Fever", 0, 354, 381)], [w("with", 10, 355, 375), w("rash", 10, 377, 395)]],
                          (343, 400)) == ["Fever", "with", "rash"]          # does not fill the cell
    assert P.join_wrapped([[w("Suspected", 0, 343, 391)], [w("Food", 10, 355, 379)]],
                          (343, 391)) == ["Suspected", "Food"]             # next line capitalised
    assert P.join_wrapped([[w("Madhya", 0, 201, 240)], [w("Pradesh", 10, 202, 240)]],
                          (201, 240)) == ["Madhya", "Pradesh"]


# ---------------- S3 column model snapped to vertical cell borders ----------------

def test_s3_vertical_rules_cluster_thin_rects_in_region():
    rects = [{"x0": 26.0, "x1": 26.4, "top": 50, "bottom": 300}, {"x0": 27.0, "x1": 27.4, "top": 50, "bottom": 300},
             {"x0": 184.4, "x1": 184.8, "top": 50, "bottom": 300},
             {"x0": 400, "x1": 500, "top": 50, "bottom": 60},          # shading, not a border
             {"x0": 600, "x1": 600.5, "top": 400, "bottom": 500}]      # outside the region
    spans = P.vertical_spans(rects, [])
    assert P.vertical_rules(spans, 40, 350) == [26.7, 184.6]


def test_s3_fit_model_snaps_sane_header_to_borders():
    model = {"columns": ["uid", "state", "cases"], "bounds": [160, 300], "top": 50, "bottom": 80}
    fitted = P.fit_model_to_rules(model, [20, 150, 310, 400])
    assert fitted["columns"] == model["columns"] and fitted["bounds"] == [150, 310]


def test_s3_fit_model_repairs_garbled_header_by_position():
    # 2026 wk 33: second "Unique ID." over the Comments column pushes uid out of first place; no Reporting label
    garbled = {"columns": ["state", "district", "disease", "uid", "cases", "deaths", "start", "status", "comments"],
               "bounds": [214, 294, 377, 421, 446, 497, 560, 611], "top": 55, "bottom": 89}
    rules = [13.2, 135.3, 208.3, 296.7, 377.7, 440.7, 499.3, 560.0, 611.7, 684.6, 832.4]
    fitted = P.fit_model_to_rules(garbled, rules)
    assert fitted["columns"] == P.COLUMNS and fitted["bounds"] == rules[1:-1] and fitted["repaired"]


def test_s3_fit_model_keeps_sane_header_when_borders_disagree():
    model = {"columns": ["uid", "state", "cases"], "bounds": [160, 300], "top": 50, "bottom": 80}
    assert P.fit_model_to_rules(model, [20, 150, 200, 310, 400]) == model


def test_s3_fit_model_borders_supply_a_label_the_header_lacks():
    # 2025 wk 21: "Death"+"s" wrapped, so the header has 9 labels but the borders delimit 10 columns
    nine = {"columns": [c for c in P.COLUMNS if c != "deaths"], "bounds": list(range(100, 900, 100)), "top": 0, "bottom": 9}
    rules = [39.5, 147.3, 211.0, 281.9, 345.6, 381.1, 409.5, 473.2, 537.1, 613.6, 802.3]
    fitted = P.fit_model_to_rules(nine, rules)
    assert fitted["columns"] == P.COLUMNS and fitted["bounds"] == rules[1:-1]


def test_s3_wrapped_deaths_label():
    assert P.header_column("Death") == "deaths"


def test_s3_fit_model_rejects_garbled_header_without_borders():
    garbled = {"columns": ["state", "uid", "cases"], "bounds": [160, 300], "top": 50, "bottom": 80}
    assert P.fit_model_to_rules(garbled, []) is None


@pytest.mark.parametrize("tok", ["KL/K0T/2026/8/263", "MP/RAI2025/34/1569", "0R/BHA/2025/26/1164", "WB/ALI/205/40/1845", "MH/NAS/20265/22/880"])
def test_s4_malformed_uid_shapes_anchor_as_unparsed(tok):
    anchors = P.anchor_uids([w(tok, 100)])
    assert len(anchors) == 1 and anchors[0]["uid"] is None and anchors[0]["flags"] == ["uid_unparsed"]


@pytest.mark.parametrize("tok", ["12/05/2025", "TB/HIV/AIDS", "2445120252000013-O", "1/2"])
def test_s4_non_uid_tokens_never_anchor(tok):
    assert P.anchor_uids([w(tok, 100)]) == []
