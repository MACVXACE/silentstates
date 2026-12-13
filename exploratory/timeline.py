"""Quote-backed dated evidence from the bulletin's free-text notes (EXPLORATORY; not part of the frozen PREREG).

The bulletin table gives two dates per outbreak: "date of start" and "date of reporting". The "Comments / Action
taken" notes often mention other dated events: the shared meal people ate, the day a patient was admitted, the day
samples were sent, the day someone died. For a 7-1-7 review these are different milestones, and the table's
"date of start" is not necessarily emergence (K5: for the West Bengal Nipah row it equals WHO's lab-confirmation
date, not symptom onset).

This module finds every explicit date in a row's notes and returns, for each one:
  - the ISO date (year inferred from the bulletin week when the note omits it, flagged `year_inferred`)
  - an event type from a fixed cue list (exposure, onset, admission, sample, result, death, response, other)
  - the exact sentence it came from (`quote`), with character offsets into `action_text`

It is deterministic (no model), never edits `outputs/outbreaks.csv`, and never decides a 7-1-7 milestone: the
dates are evidence for a human reviewer. Event typing is a cue heuristic and is reported as such.

    python -m exploratory.timeline --in outputs/outbreaks.csv --out outputs/timeline_evidence.csv \
        --numbers outputs/numbers.json
"""
import argparse
import csv
import json
import re
import statistics
import sys
from datetime import date, timedelta
from pathlib import Path

MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8, "sep": 9, "oct": 10,
          "nov": 11, "dec": 12}
_MON = r"(jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sep(?:t(?:ember)?)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
_ORD = r"(?:st|nd|rd|th)?"
DATE_RES = [
    # 16.02.25 · 07-06-2024 · 8/4/2024 (Indian day-first)
    ("num", re.compile(r"(?<![\d.\-/])(\d{1,2})([./-])\s?(\d{1,2})\2\s?(\d{4}|\d{2})(?![\d\-/]|\.\d)")),
    # Source typos with mixed separators, accepted only with a 4-digit year: 18-08.2025 · 08.09-2025
    ("mixed", re.compile(r"(?<![\d.\-/])(\d{1,2})[./-](\d{1,2})[./-](\d{4})(?![\d\-/]|\.\d)")),
    # 14th April 2024 · 14 April · 14th of April, 2024
    ("dmy", re.compile(r"(?<!\d)(\d{1,2})" + _ORD + r"\s+(?:of\s+)?" + _MON + r"\.?,?(?:\s+(\d{4}))?(?![a-z])", re.I)),
    # April 14, 2024 · April 14
    ("mdy", re.compile(r"(?<![a-z])" + _MON + r"\.?\s+(\d{1,2})" + _ORD + r"(?:,?\s+(\d{4}))?(?![\d])", re.I)),
]

# Cue lists. Order matters only for ties at equal distance (earlier = preferred).
EVENT_CUES = [
    ("death", r"died|death|deaths|expired|succumbed|deceased|passed away|fatal"),
    ("admission", r"admitted|admission|hospitali[sz]ed|hospitali[sz]ation"),
    ("result", r"tested positive|found positive|positive for|was positive|were positive|confirmed|result|reports? (?:came|received)"),
    ("sample", r"samples?|swabs?|collected|sent to|sent for"),
    ("exposure", r"after (?:consum\w*|eating|having|taking|drinking|attending)|consum\w+|ate|attended|feast|function|wedding|"
                 r"marriage|party|ceremony|mid[- ]day meal|prasad|festival|gathering|meal|funeral|held on|following|exposure"),
    ("onset", r"onset|developed|fell ill|first case|started|began|complain\w*|presented on|symptoms? (?:appeared|began|started)|"
              r"ill(?:ness)? since|in the period from|since"),
    ("response", r"RRT|visited|survey|camp|vaccinat\w*|immuni[sz]\w*|chlorinat\w*|fogging|investigat\w*|deployed|"
                 r"health education|awareness|treated"),
]
EVENT_RES = [(k, re.compile(r"\b(?:" + v + r")\b", re.I)) for k, v in EVENT_CUES]
EMERGENCE_TYPES = {"exposure", "onset"}
# Sentence boundary: "." or ";" followed by whitespace and a capital, digit or "(". Dots inside dates (16.03.2026)
# and abbreviations followed by lower case ("Dept. of") are not boundaries.
BOUNDARY_RE = re.compile(r"(?<=[.;])\s+(?=[A-Z0-9(])")


def week_bounds(year, week_first, week_last):
    """IDSP weeks are ISO weeks (STATE.md A2) -> (monday of first week, sunday of last week)."""
    return date.fromisocalendar(int(year), int(week_first), 1), date.fromisocalendar(int(year), int(week_last), 7)


def _mk(y, m, d):
    try:
        return date(y, m, d)
    except ValueError:
        return None


def _resolve(day, month, year, week_end):
    """-> (date, year_inferred) or (None, False). Year-less dates take the year that puts them closest to (and not
    more than 14 days after) the bulletin week end."""
    if year is not None:
        y = int(year)
        if y < 100:
            y += 2000
        return _mk(y, month, day), False
    best = None
    for y in (week_end.year - 1, week_end.year, week_end.year + 1):
        c = _mk(y, month, day)
        if c is None or c > week_end + timedelta(days=14):
            continue
        if best is None or abs((week_end - c).days) < abs((week_end - best).days):
            best = c
    return best, True


def find_dates(text, week_end):
    """Every explicit date in `text` -> list of dicts (sorted by position; overlapping matches dropped)."""
    found = []
    for kind, rx in DATE_RES:
        for m in rx.finditer(text):
            g = m.groups()
            if kind == "num":
                d, mo, y = int(g[0]), int(g[2]), g[3]
            elif kind == "mixed":
                d, mo, y = int(g[0]), int(g[1]), g[2]
            elif kind == "dmy":
                d, mo, y = int(g[0]), MONTHS[g[1][:3].lower()], g[2]
            else:
                mo, d, y = MONTHS[g[0][:3].lower()], int(g[1]), g[2]
            if not (1 <= mo <= 12 and 1 <= d <= 31):
                continue
            dt, inferred = _resolve(d, mo, y, week_end)
            if dt is None:
                continue
            found.append({"start": m.start(), "end": m.end(), "text": m.group(0), "date": dt, "year_inferred": inferred})
    found.sort(key=lambda f: (f["start"], -(f["end"] - f["start"])))
    out, last_end = [], -1
    for f in found:
        if f["start"] >= last_end:
            out.append(f)
            last_end = f["end"]
    return out


def sentence_span(text, pos, protected=()):
    """Sentence around `pos`. A boundary that falls inside a protected span (a matched date such as
    "29.12. 2025") is ignored."""
    s = 0
    for m in BOUNDARY_RE.finditer(text):
        if any(a <= m.start() < b for a, b in protected):
            continue
        if m.start() > pos:
            return s, m.start()
        s = m.end()
    return s, len(text)


def classify(text, s, e, d_start, d_end):
    """Event type of the date at [d_start, d_end) inside sentence [s, e): the nearest cue in the same sentence,
    preferring cues BEFORE the date. -> (type, cue_text)."""
    best = None
    for k, rx in EVENT_RES:
        for m in rx.finditer(text, s, e):
            if d_start <= m.start() < d_end:
                continue
            if m.end() <= d_start:
                dist = d_start - m.end()
            else:
                dist = (m.start() - d_end) + 25  # a cue after the date counts, but less
            if best is None or dist < best[0]:
                best = (dist, k, m.group(0))
    return (best[1], best[2]) if best else ("other", "")


def extract_row(row):
    prov = json.loads(row["provenance"]) if isinstance(row["provenance"], str) else row["provenance"]
    wk_start, wk_end = week_bounds(prov["bulletin_year"], prov["epi_week_first"], prov["epi_week_last"])
    text = row["action_text"] or ""
    out = []
    dates = find_dates(text, wk_end)
    protected = [(f["start"], f["end"]) for f in dates]
    for f in dates:
        s, e = sentence_span(text, f["start"], protected)
        etype, cue = classify(text, s, e, f["start"], f["end"])
        in_window = wk_start - timedelta(days=400) <= f["date"] <= wk_end + timedelta(days=14)
        quote = text[s:e].strip()
        qs = text.index(quote, s)
        out.append({"row_id": row["row_id"], "date": f["date"].isoformat(), "date_text": f["text"],
                    "event_type": etype, "cue": cue, "year_inferred": f["year_inferred"], "in_window": in_window,
                    "quote": quote, "quote_start": qs, "quote_end": qs + len(quote),
                    "date_start_table": row.get("date_start") or "", "date_reported_table": row.get("date_reported") or "",
                    "page_anchor": prov.get("page_anchor", "")})
    return out


def summarise(rows, mentions):
    by_row = {}
    for m in mentions:
        if m["in_window"]:
            by_row.setdefault(m["row_id"], []).append(m)
    n = len(rows)
    emerg_delta = []
    for r in rows:
        ms = [m for m in by_row.get(r["row_id"], []) if m["event_type"] in EMERGENCE_TYPES]
        if ms and r.get("date_start"):
            earliest = min(date.fromisoformat(m["date"]) for m in ms)
            emerg_delta.append((date.fromisoformat(r["date_start"]) - earliest).days)
    types = {}
    for m in mentions:
        if m["in_window"]:
            types[m["event_type"]] = types.get(m["event_type"], 0) + 1
    return {
        "tl_rows": n,
        "tl_rows_with_date": len(by_row),
        "tl_rows_with_date_pct": round(100 * len(by_row) / n, 1) if n else None,
        "tl_mentions": sum(len(v) for v in by_row.values()),
        "tl_mentions_out_of_window": sum(1 for m in mentions if not m["in_window"]),
        "tl_mentions_year_inferred": sum(1 for m in mentions if m["in_window"] and m["year_inferred"]),
        "tl_by_type": dict(sorted(types.items(), key=lambda kv: -kv[1])),
        "tl_rows_emergence": len(emerg_delta),
        "tl_emergence_before_start_n": sum(1 for d in emerg_delta if d > 0),
        "tl_emergence_before_start_gt7_n": sum(1 for d in emerg_delta if d > 7),
        "tl_emergence_after_start_n": sum(1 for d in emerg_delta if d < 0),
        "tl_emergence_delta_median": statistics.median(emerg_delta) if emerg_delta else None,
        "tl_status": "exploratory: event types are cue heuristics; precision pending the human spot check "
                     "in eval/ADDENDUM_TIMELINE.md",
    }


COLS = ["row_id", "date", "date_text", "event_type", "cue", "year_inferred", "in_window", "quote", "quote_start",
        "quote_end", "date_start_table", "date_reported_table", "page_anchor"]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--in", dest="inp", default="outputs/outbreaks.csv")
    ap.add_argument("--out", default="outputs/timeline_evidence.csv")
    ap.add_argument("--numbers", default="outputs/numbers.json")
    a = ap.parse_args(argv)
    with open(a.inp, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    mentions = [m for r in rows for m in extract_row(r)]
    text_by_id = {r["row_id"]: r["action_text"] for r in rows}
    for m in mentions:  # provenance invariant: every quote is verbatim at its offsets
        assert text_by_id[m["row_id"]][m["quote_start"]:m["quote_end"]] == m["quote"], m["row_id"]
        assert m["date_text"] in m["quote"], m["row_id"]
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")
        w.writeheader()
        for m in mentions:
            w.writerow({k: (json.dumps(v) if isinstance(v, bool) else v) for k, v in m.items()})
    summary = summarise(rows, mentions)
    if a.numbers:
        p = Path(a.numbers)
        nums = json.loads(p.read_text()) if p.exists() else {}
        nums.update(summary)
        p.write_text(json.dumps(nums, indent=2, ensure_ascii=False) + "\n")
    print(f"timeline: {len(rows)} rows, {summary['tl_rows_with_date']} with >=1 in-window date "
          f"({summary['tl_rows_with_date_pct']}%), {summary['tl_mentions']} mentions "
          f"({summary['tl_mentions_out_of_window']} out of window); emergence-typed rows {summary['tl_rows_emergence']}: "
          f"{summary['tl_emergence_before_start_n']} put emergence before the table's date of start "
          f"({summary['tl_emergence_before_start_gt7_n']} by >7 d); median delta {summary['tl_emergence_delta_median']} d")
    print(f"wrote {a.out}" + (f"; merged tl_* keys into {a.numbers}" if a.numbers else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())
