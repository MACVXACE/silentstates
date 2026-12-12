"""A4 golden regression suite: the 5 golden bulletins of a/PARSE_SPEC.md + the Kurnool Wk 38 2025 outlier.

Dev set only (excluded from the SPLIT.md draw). Each PDF is pinned by sha256; the suite skips if data/raw/
is absent (fresh clone without `make fetch`).
"""
import csv
import hashlib
import re
from functools import lru_cache
from pathlib import Path

import pytest
from jsonschema import Draft202012Validator

from a import parse as P

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
GOLDEN = {
    "wk49_2025": ("86962910081768972316.pdf", "6cb9a7821e4b390827871f481074e9cf638966143382e3d018732e223e1c23bd"),
    "wk7_2026": ("97147592791774331421.pdf", "ccc536b7bb23ce652fb238143deef17deee2028f4f3758bb73dd65a5ab58c48f"),
    "wk26_2025": ("34745966901755506823.pdf", "e9d7d77ec650a042de544c9c3974bd49b562cafc62e4b71017b24838e1cc980e"),
    "wk2_2026": ("84687716011771571627.pdf", "ba9325315ec272d4652d27844eb32ea1571b8cdb4ed465212c634b9a06f5a2d4"),
    "wk3_2026": ("24052485791772688905.pdf", "7706df3ded43b5971c3ccbb72ffb7f7e241c632c1547d27c9a6e4fd9f813f2eb"),
    "kurnool_wk38_2025": ("805895871763230500.pdf", "b1272ce1d2a49cdd9075c37dae116f822998b1523e497cadfece4466e10c2216"),
}

pytestmark = pytest.mark.skipif(not RAW.is_dir(), reason="data/raw absent (run make fetch)")


@lru_cache(maxsize=None)
def parsed(key):
    fname, sha = GOLDEN[key]
    path = RAW / fname
    assert hashlib.sha256(path.read_bytes()).hexdigest() == sha, f"{fname}: sha256 mismatch"
    with open(ROOT / "data" / "manifest.csv", newline="") as f:
        mrow = next(r for r in csv.DictReader(f) if r["file"] == fname)
    return P.parse_pdf(str(path), mrow)


def by_uid(rows, uid):
    hits = [r for r in rows if r["uid"] == uid]
    assert len(hits) == 1, f"{uid}: {len(hits)} rows"
    return hits[0]


def serial(uid_raw):
    return int(re.sub(r"\s", "", uid_raw).rsplit("/", 1)[1])


@pytest.mark.parametrize("key", sorted(GOLDEN))
def test_all_rows_and_header_validate_against_schema(key):
    rows, header, _ = parsed(key)
    defs = P.SCHEMA["$defs"]
    v_row = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/outbreak"})
    v_hdr = Draft202012Validator({"$defs": defs, "$ref": "#/$defs/week_header"})
    errors = [e.message for r in rows for e in v_row.iter_errors(r)] + [e.message for e in v_hdr.iter_errors(header)]
    assert errors == []
    assert len({r["row_id"] for r in rows}) == len(rows)


@pytest.mark.parametrize("key", sorted(GOLDEN))
def test_one_row_per_uid_token_in_the_text_layer_so_no_row_is_dropped(key):
    # Independent of the column model: count UID-prefixed tokens in pdfplumber's plain text. (Serials are not
    # always contiguous: Kurnool Wk 38 2025 prints KL/MAL/2025/38/1763 where 1764 is expected.)
    import pdfplumber
    rows, _, _ = parsed(key)
    with pdfplumber.open(RAW / GOLDEN[key][0]) as pdf:
        n = sum(1 for pg in pdf.pages for t in (pg.extract_text() or "").split() if P.UID_PREFIX_RE.match(t))
    assert len(rows) == n


@pytest.mark.parametrize("key", sorted(GOLDEN))
def test_no_office_stamp_or_footer_text_leaks_into_cells(key):
    rows, _, _ = parsed(key)
    leak = re.compile(r"IDSP-NCDC|File No\.|Computer No\.|\d+\s*\|\s*Pa\s?ge|COVID-19 STATUS")
    for r in rows:
        for field in ("district", "disease_raw", "status", "action_text", "date_start_raw", "date_reported_raw"):
            assert not leak.search(r[field]), (r["uid_raw"], field, r[field][:80])


# 1. Wk 49 2025: leftover "48th week" page-2 heading; Raichur split date
def test_wk49_2025_leftover_heading_is_not_a_combined_bulletin():
    rows, header, _ = parsed("wk49_2025")
    assert (header["epi_week_first"], header["epi_week_last"]) == (49, 49)
    assert all((r["provenance"]["epi_week_first"], r["provenance"]["epi_week_last"]) == (49, 49) for r in rows)
    assert not any("combined_bulletin" in r["flags"] for r in rows)


def test_wk49_2025_raichur_split_date():
    raichur = by_uid(parsed("wk49_2025")[0], "KN/RAI/2025/49/2169")
    assert raichur["state"] == "Karnataka" and raichur["district"] == "Raichur"
    assert raichur["date_start"] == "2025-12-05" and raichur["date_start_raw"] == "05/12/2 025"
    assert {"date_split_repaired", "date_format_slash"} <= set(raichur["flags"])
    assert (raichur["cases"], raichur["deaths"]) == (17, 1)


def test_wk49_2025_sections_and_header():
    rows, header, _ = parsed("wk49_2025")
    late = [r for r in rows if r["section"] == "late_reported"]
    assert len(rows) == 41 and len(late) == 7
    assert min(serial(r["uid_raw"]) for r in late) == 2195            # late table starts on page 21
    assert all(r["provenance"]["page"] >= 21 and r["date_reported"] is None for r in late)
    assert not any("section_ambiguous" in r["flags"] for r in rows)
    assert (header["header_submitted_incl_nil"], header["header_nil"], header["header_label_variant"]) == \
        (18, 0, "States-UT's")


def test_wk49_2025_char_wrapped_words_rejoined():
    rows, _, _ = parsed("wk49_2025")
    assert by_uid(rows, "KL/MAL/2025/49/2172")["district"] == "Malappuram"
    assert by_uid(rows, "KL/PAT/2025/49/2174")["district"] == "Pathanamthitta"
    assert by_uid(rows, "SK/SOR/2025/49/2199")["disease_raw"] == "Chickenpox"
    assert by_uid(rows, "MH/CHA/2025/49/2181")["state"] == "Maharashtra"


# 2. Wk 7 2026: single-week cover range; UID week segments
def test_wk7_2026_single_week_and_uid_week_segments():
    rows, header, _ = parsed("wk7_2026")
    assert (header["epi_week_first"], header["epi_week_last"]) == (7, 7)
    assert not any("combined_bulletin" in r["flags"] for r in rows)
    weeks = {r["uid"].split("/")[3] for r in rows if r["uid"] and "uid_missing_week_segment" not in r["flags"]}
    assert weeks == {"7"}


def test_wk7_2026_trailing_covid_page_not_appended_to_last_row():
    last = by_uid(parsed("wk7_2026")[0], "KL/PAL/2026/7/244")
    assert last["action_text"].endswith("hygiene and sanitation.")


# 3. Wk 26 2025: split UIDs, "0R/" typo kept, mid-page late-section header
def test_wk26_2025_uid_split_repair():
    rows, _, _ = parsed("wk26_2025")
    for uid, raw in (("AS/LAK/2025/26/1115", "AS/LAK/2025/26/11 15"), ("AP/CHI/2025/26/1109", "AP/CHI/2025/26/110 9")):
        r = by_uid(rows, uid)
        assert r["uid_raw"] == raw and "uid_split_repaired" in r["flags"]
    assert by_uid(rows, "AP/CHI/2025/26/1109")["state"] == "Andhra Pradesh"


def test_wk26_2025_zero_r_odisha_rows_kept_flagged():
    unparsed = [r for r in parsed("wk26_2025")[0] if "uid_unparsed" in r["flags"]]
    assert len(unparsed) == 6
    assert all(r["uid"] is None and r["uid_raw"].startswith("0R/") for r in unparsed)
    assert all(r["state"] == "Odisha" and r["quality"] == "flagged" for r in unparsed)


def test_wk26_2025_mid_page_late_header_and_comments_column():
    rows, _, _ = parsed("wk26_2025")
    late = [r for r in rows if r["section"] == "late_reported"]
    assert [r["uid"] for r in late] == ["AP/KAK/2025/26/1176", "AS/BON/2025/26/1177", "KL/KAN/2025/26/1178"]
    kak = late[0]
    assert (kak["cases"], kak["deaths"], kak["date_start"], kak["quality"]) == (45, 0, "2025-06-17", "clean")
    assert by_uid(rows, "WB/PUR/2025/26/1175")["section"] == "current_week"   # row above the late heading, p31
    assert all(r["action_text"] for r in rows)                                 # "Comments/ Action Taken" column


# 4. Wk 2 2026: e-office stamp lines on every page
def test_wk2_2026_office_stamp_stripped_and_rows_complete():
    rows, header, _ = parsed("wk2_2026")
    assert len(rows) == 26 and [serial(r["uid_raw"]) for r in rows] == list(range(30, 56))
    assert (header["header_submitted_incl_nil"], header["header_nil"]) == (15, 1)


# 5. Wk 3 2026: AP/ prefix trap, Nipah row, header counts
def test_wk3_2026_arunachal_ap_prefix_trap():
    r = by_uid(parsed("wk3_2026")[0], "AP/PAP/2026/3/56")
    assert r["state"] == "Arunachal Pradesh" and r["district"] == "Papum Pare"


def test_wk3_2026_nipah_row():
    r = by_uid(parsed("wk3_2026")[0], "WB/PAR/2026/3/76")
    assert r["state"] == "West Bengal" and "Nipah" in r["disease_raw"]
    assert (r["cases"], r["deaths"]) == (2, 1)
    assert (r["date_start"], r["date_reported"], r["interval_days_proxy"]) == ("2026-01-13", "2026-01-14", 1)
    assert r["section"] == "current_week" and r["quality"] == "clean"
    # its comments continue on page 14 (a page with no UID)
    assert r["action_text"].endswith("hygiene and sanitation measures.")
    assert "Nipah virus by RT-PCR" in r["action_text"]


def test_wk3_2026_header_and_kerala_missing_week_segment():
    rows, header, _ = parsed("wk3_2026")
    assert (header["header_present"], header["header_submitted_incl_nil"], header["header_nil"]) == (True, 13, 1)
    kerala = [r for r in rows if r["state"] == "Kerala" and r["section"] == "current_week"]
    assert kerala and all("uid_missing_week_segment" in r["flags"] for r in kerala)


# Outlier fixture: Kurnool Wk 38 2025, 203-day interval
def test_kurnool_wk38_2025_outlier_retained_and_flagged():
    rows, _, _ = parsed("kurnool_wk38_2025")
    r = by_uid(rows, "AP/KUR/2025/38/1735")
    assert r["state"] == "Andhra Pradesh" and r["district"] == "Kurnool"
    assert (r["date_start"], r["date_reported"], r["interval_days_proxy"]) == ("2025-02-27", "2025-09-18", 203)
    assert "interval_gt_60d" in r["flags"] and r["quality"] == "flagged"
    assert r["provenance"]["page"] == 3
    assert r["provenance"]["page_anchor"] == \
        "https://idsp.mohfw.gov.in/WriteReadData/l892s/805895871763230500.pdf#page=3"
