"""IDSP weekly-bulletin parser (spec: a/PARSE_SPEC.md).

A3: pure stages S0-S2 (classify, words, noise strip) and S4-S5 (UID anchoring, cell repair).
A4 adds S3 (column model), S6-S9 and the CLI.

Words are pdfplumber-style dicts: {"text", "x0", "x1", "top", "bottom", "upright"}.
"""
import bisect
import json
import re
from datetime import date, timedelta
from pathlib import Path

from rapidfuzz import fuzz, process

SCHEMA = json.loads((Path(__file__).resolve().parent.parent / "schema.json").read_text())
JURISDICTIONS = SCHEMA["$defs"]["jurisdiction"]["enum"]  # 36 names

COLUMNS = ["uid", "state", "district", "disease", "cases", "deaths", "start", "reporting", "status", "comments"]

# ---------------- S0 page classification ----------------

HEADER_RE = re.compile(r"Reporting Status of States[-/]UT")
TABLE_HEADER_TOKENS = {"unique", "district", "disease", "cases", "deaths", "reporting", "status"}
CHART_ROTATED_FRACTION = 0.30


def classify(text, chars, page_number):
    """-> 'header' | 'chart' | 'table' | 'other'. `chars` need only an 'upright' key."""
    if page_number == 1 and HEADER_RE.search(text):
        return "header"
    if chars and sum(1 for c in chars if not c["upright"]) / len(chars) > CHART_ROTATED_FRACTION:
        return "chart"
    tokens = {t.lower() for t in re.findall(r"[A-Za-z]+", text)}
    if TABLE_HEADER_TOKENS <= tokens or any(UID_PREFIX_RE.match(t) for t in text.split()):
        return "table"
    return "other"


# ---------------- S1 words ----------------

def keep_upright(words):
    return [w for w in words if w["upright"]]


def page_words(page):
    """pdfplumber page -> upright words (S1)."""
    return keep_upright(page.extract_words(keep_blank_chars=False, use_text_flow=False,
                                           extra_attrs=["upright", "size"]))


# ---------------- S2 noise strip ----------------

NOISE_RES = [re.compile(p) for p in (
    r"^\d{6,8}/\d{4}/O/O IDSP-NCDC$",                      # e-office stamp
    r"^File No\. T\d+/.*Computer No\. \d+\)?$",
    r"^\d+\s*\|\s*P\s?a\s?g\s?e$",                          # page footer ("3 | Page", "3 | Pa ge")
    r"^Tel No\. 23913148",                                  # NCDC address block
    r"^NATIONAL CENTRE FOR DISEASE CONTROL$",
    r"Sham Nath Marg.*Delhi-110054$",
)]
LINE_TOLERANCE = 3.0  # pt; words whose tops differ by less are on one line


def is_noise_line(text):
    text = text.strip()
    return any(r.search(text) for r in NOISE_RES)


def group_lines(words):
    """Words -> lines (lists of words, left to right), clustered by `top`."""
    lines = []
    for wd in sorted(words, key=lambda x: (x["top"], x["x0"])):
        if lines and wd["top"] - lines[-1][0]["top"] < LINE_TOLERANCE:
            lines[-1].append(wd)
        else:
            lines.append([wd])
    return [sorted(line, key=lambda x: x["x0"]) for line in lines]


def strip_noise(words):
    """-> (kept words in input order, office_line_stripped: bool)."""
    drop = set()
    for line in group_lines(words):
        if is_noise_line(" ".join(x["text"] for x in line)):
            drop.update(id(x) for x in line)
    return [x for x in words if id(x) not in drop], bool(drop)


# ---------------- S4 UID anchoring ----------------

UID_RE = re.compile(r"^[A-Z]{2}/[A-Z]{2,4}/20\d{2}/(\d{1,2}/)?\d{1,5}$")
# Looser than UID_RE so malformed UIDs still anchor a (flagged) row, e.g. Wk 26 2025 prints
# Odisha as "0R/..." (zero-R). Letters in segment 2 + a year segment starting "2" keep dates
# and prose ("TB/HIV/AIDS") out.
UID_PREFIX_RE = re.compile(r"^[A-Z0-9]{2}/[A-Z]{2,4}/2")
UID_SPLIT_TAIL_RE = re.compile(r"^\d{1,3}$")


def parse_uid(token):
    """-> (uid, flags) or (None, []) when the token is not a UID."""
    m = UID_RE.match(token)
    if not m:
        return None, []
    return token, ([] if m.group(1) else ["uid_missing_week_segment"])


def anchor_uids(col0_words):
    """Column-0 words in reading order -> one anchor per row: {uid, uid_raw, top, flags}.

    A UID wrapped onto a second line (`AS/LAK/2025/26/11` + `15`) is joined and flagged
    `uid_split_repaired`; uid_raw keeps the fragments space-separated. A UID-prefixed token
    that still fails UID_RE is kept as an anchor with uid=None + `uid_unparsed` (never dropped).
    """
    words = sorted(col0_words, key=lambda x: x["top"])
    anchors, i = [], 0
    while i < len(words):
        tok = words[i]["text"]
        if not UID_PREFIX_RE.match(tok):
            i += 1
            continue
        nxt = words[i + 1]["text"] if i + 1 < len(words) else None
        if nxt is not None and UID_SPLIT_TAIL_RE.match(nxt) and tok[-1].isdigit():
            uid, flags = parse_uid(tok + nxt)
            uid_raw, flags, step = f"{tok} {nxt}", flags + ["uid_split_repaired"], 2
        else:
            uid, flags = parse_uid(tok)
            uid_raw, step = tok, 1
        if uid is None:
            flags = ["uid_unparsed"]
        anchors.append({"uid": uid, "uid_raw": uid_raw, "top": words[i]["top"], "flags": flags})
        i += step
    return anchors


def row_bands(anchors, page_bottom):
    """Each row spans from its UID's top to the next UID's top (or the page bottom)."""
    tops = [a["top"] for a in anchors] + [page_bottom]
    return list(zip(tops[:-1], tops[1:]))


def assign_columns(words, bounds):
    """Column index for each word by x-centre; `bounds` are the sorted column x-boundaries."""
    return [bisect.bisect_right(bounds, (x["x0"] + x["x1"]) / 2) for x in words]


# ---------------- S5 cell repair ----------------

DATE_RE = re.compile(r"^(\d{2})([-/.])(\d{2})([-/.])(\d{4})$")
WINDOW_BEFORE, WINDOW_AFTER = timedelta(days=400), timedelta(days=14)
STATE_FUZZY_MIN = 90


def repair_date(tokens, week_start, week_end):
    """dd-mm-yyyy cell tokens -> (iso | None, raw, flags). Valid window [start-400d, end+14d]."""
    raw = " ".join(tokens)
    m = DATE_RE.match("".join(tokens))
    try:
        d = date(int(m.group(5)), int(m.group(3)), int(m.group(1))) if m else None
    except ValueError:
        d = None
    if d is None or not (week_start - WINDOW_BEFORE <= d <= week_end + WINDOW_AFTER):
        return None, raw, ["date_unparsed"]
    flags = []
    if len(tokens) > 1:
        flags.append("date_split_repaired")
    if "/" in (m.group(2), m.group(4)):
        flags.append("date_format_slash")
    return d.isoformat(), raw, flags


def parse_count(tokens):
    s = "".join(tokens)
    return int(s) if re.fullmatch(r"\d+", s) else None


def resolve_state(tokens):
    """State-column tokens -> (jurisdiction | None, flags). Never looks at the UID."""
    name = " ".join(" ".join(tokens).split())
    if name in JURISDICTIONS:
        return name, []
    if name:
        hit = process.extractOne(name, JURISDICTIONS, scorer=fuzz.ratio,
                                 processor=lambda s: s.lower(), score_cutoff=STATE_FUZZY_MIN)
        if hit:
            return hit[0], ["state_fuzzy_matched"]
    return None, ["state_unresolved"]


def repair_cells(cells, week_start, week_end):
    """cells: {column name: [tokens]} for one row band -> repaired fields + unique flags.

    Dates come from the `start` and `reporting` columns only, never from `comments`.
    """
    flags = []
    state, f = resolve_state(cells["state"])
    flags += f
    cases, deaths = parse_count(cells["cases"]), parse_count(cells["deaths"])
    if cases is None:
        flags.append("cases_unparsed")
    if deaths is None:
        flags.append("deaths_unparsed")
    date_start, start_raw, f = repair_date(cells["start"], week_start, week_end)
    flags += f
    date_reported, reported_raw, f = repair_date(cells["reporting"], week_start, week_end)
    flags += f
    return {
        "state": state,
        "district": " ".join(cells["district"]),
        "disease_raw": " ".join(cells["disease"]),
        "cases": cases, "deaths": deaths,
        "date_start": date_start, "date_reported": date_reported,
        "date_start_raw": start_raw, "date_reported_raw": reported_raw,
        "status": " ".join(cells["status"]),
        "action_text": " ".join(cells["comments"]),
        "flags": list(dict.fromkeys(flags)),
    }
