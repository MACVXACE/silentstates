"""exploratory/timeline.py: date formats, year inference, event typing, verbatim quotes, corpus invariants."""
import csv
import json
from datetime import date
from pathlib import Path

import pytest

from exploratory import timeline as T

ROOT = Path(__file__).resolve().parents[2]
WEEK_END = date(2026, 1, 18)  # 2026 ISO week 3


def row(text, year=2026, wk=3, start="2026-01-13", reported="2026-01-14"):
    prov = {"bulletin_year": year, "epi_week_first": wk, "epi_week_last": wk, "page_anchor": "https://x/y.pdf#page=3"}
    return {"row_id": "r1", "action_text": text, "provenance": json.dumps(prov), "date_start": start,
            "date_reported": reported}


@pytest.mark.parametrize("text,iso", [
    ("admitted on 04.01.2026.", "2026-01-04"),
    ("sent on 4/1/2026 to lab", "2026-01-04"),
    ("died on 12-01-26 at home", "2026-01-12"),
    ("on 29.12. 2025 at camp", "2025-12-29"),
    ("feast on 10th January 2026", "2026-01-10"),
    ("since January 9, 2026", "2026-01-09"),
    ("died on 18-08.2025 ok", "2025-08-18"),
])
def test_formats(text, iso):
    assert [f["date"].isoformat() for f in T.find_dates(text, WEEK_END)] == [iso]


@pytest.mark.parametrize("text", ["age group 1.1-14 years", "HI = 6.90-85.33", "density 0.08-3.50", "aged 2.5-36 years",
                                  "on 31.02.2026", "ratio 3/4/5"])
def test_non_dates_rejected(text):
    assert T.find_dates(text, WEEK_END) == []


def test_year_inference_picks_closest_not_after_window():
    f = T.find_dates("expired on 30th December", WEEK_END)[0]
    assert f["date"] == date(2025, 12, 30) and f["year_inferred"]


def test_nipah_style_note_gives_three_typed_events_with_verbatim_quotes():
    text = ("Both were admitted on 04.01.2026. Blood samples were collected and sent to AIIMS Kalyani on 11.01.2026, "
            "where they tested positive. The female patient died on 12.02.2026.")
    ms = T.extract_row(row(text, wk=3))
    assert [(m["date"], m["event_type"]) for m in ms] == [
        ("2026-01-04", "admission"), ("2026-01-11", "sample"), ("2026-02-12", "death")]
    for m in ms:
        assert text[m["quote_start"]:m["quote_end"]] == m["quote"] and m["date_text"] in m["quote"]
    assert [m["in_window"] for m in ms] == [True, True, False]  # 12 Feb is > 14 d after the week end: kept, flagged


def test_exposure_cue_after_date_in_same_sentence():
    ms = T.extract_row(row("District RRT investigated the outbreak. On 16.01.2026, cases consumed food at a ceremony."))
    assert ms[0]["event_type"] == "exposure" and ms[0]["quote"].startswith("On 16.01.2026")


def test_summary_counts_emergence_before_table_start():
    rows = [row("Cases fell ill after attending a wedding on 05.01.2026.", start="2026-01-13")]
    ms = [m for r in rows for m in T.extract_row(r)]
    s = T.summarise(rows, ms)
    assert s["tl_rows_emergence"] == 1 and s["tl_emergence_before_start_n"] == 1 and s["tl_emergence_before_start_gt7_n"] == 1


def test_committed_evidence_quotes_are_verbatim():
    ev = ROOT / "outputs" / "timeline_evidence.csv"
    if not ev.exists():
        pytest.skip("run python -m exploratory.timeline first")
    text = {r["row_id"]: r["action_text"] for r in csv.DictReader(open(ROOT / "outputs" / "outbreaks.csv", encoding="utf-8"))}
    n = 0
    for m in csv.DictReader(open(ev, encoding="utf-8")):
        t = text[m["row_id"]]
        assert t[int(m["quote_start"]):int(m["quote_end"])] == m["quote"]
        assert m["date_text"] in m["quote"] and m["event_type"] in {k for k, _ in T.EVENT_CUES} | {"other"}
        n += 1
    assert n > 0
