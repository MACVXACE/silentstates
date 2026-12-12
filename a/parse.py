"""IDSP weekly-bulletin parser (spec: a/PARSE_SPEC.md).

A3: pure stages S0-S2 (classify, words, noise strip) and S4-S5 (UID anchoring, cell repair).
A4: S3 (column model), ruled row bands, S6-S9, page/PDF assembly and the CLI:
    python -m a.parse --raw data/raw --manifest data/manifest.csv --out outputs

Words are pdfplumber-style dicts: {"text", "x0", "x1", "top", "bottom", "upright"}.
"""
import argparse
import bisect
import csv
import hashlib
import json
import os
import re
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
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


INLINE_STAMP_RE = re.compile(r"^\d{6,8}/\d{4}/O/O$")


def strip_noise_words(words):
    """-> (kept, dropped), both in input order. Drops whole noise lines, plus an inline e-office stamp
    (`4746325/2026/O/O` + `IDSP-NCDC`) when it shares a line with table text."""
    drop = set()
    for line in group_lines(words):
        if is_noise_line(" ".join(x["text"] for x in line)):
            drop.update(id(x) for x in line)
            continue
        for a, b in zip(line, line[1:]):
            if INLINE_STAMP_RE.match(a["text"]) and b["text"] == "IDSP-NCDC":
                drop.update((id(a), id(b)))
    return [x for x in words if id(x) not in drop], [x for x in words if id(x) in drop]


def strip_noise(words):
    """-> (kept words in input order, office_line_stripped: bool)."""
    kept, dropped = strip_noise_words(words)
    return kept, bool(dropped)


# ---------------- S3 column model ----------------

HEADER_KEYWORDS = {"unique": "uid", "id": "uid", "district": "district", "illness": "disease",
                   "cases": "cases", "deaths": "deaths", "start": "start", "outbreak": "start",
                   "reporting": "reporting", "current": "status", "status": "status",
                   "action": "comments", "taken": "comments"}
HEADER_PREFIXES = (("state", "state"), ("disease", "disease"), ("comments", "comments"),
                   ("death", "deaths"))  # 2025 wk 21 wraps "Death" + "s"
HEADER_HALF_HEIGHT = 20.0   # pt; the header row's lines lie within this of the "Unique" token
HEADER_MIN_COLUMNS = 7
CASES_NUMERIC_MIN = 0.80
GAP_MIN_COLUMN_SHARE = 0.02


def _key(text):
    return re.sub(r"[^a-z]", "", text.lower())


def header_column(text):
    k = _key(text)
    for prefix, col in HEADER_PREFIXES:
        if k.startswith(prefix):
            return col
    return HEADER_KEYWORDS.get(k)


def find_header(words, uid_tops=()):
    """Table header row -> column model {columns, bounds, top, bottom}, or None.

    The header is the band of lines around a "Unique" token, cut above the first UID below that token (so a
    data row's "Cases ..." never joins it). It may sit mid-page (late-section table). Each column's
    x-extent is the union of its keyword tokens; a boundary is the midpoint of the gap between neighbouring
    extents (or of their centres if they overlap).
    """
    for u in sorted((x for x in words if _key(x["text"]) == "unique"), key=lambda x: x["top"]):
        limit = min((t for t in uid_tops if t > u["top"]), default=float("inf")) - 2
        band = [x for x in words if abs(x["top"] - u["top"]) <= HEADER_HALF_HEIGHT and x["top"] < limit]
        ext = {}
        for x in band:
            col = header_column(x["text"])
            if col:
                lo, hi = ext.get(col, (x["x0"], x["x1"]))
                ext[col] = (min(lo, x["x0"]), max(hi, x["x1"]))
        if len(ext) < HEADER_MIN_COLUMNS or not {"uid", "state", "cases"} <= ext.keys():
            continue
        cols = sorted(ext, key=lambda c: sum(ext[c]) / 2)
        bounds = []
        for a, b in zip(cols, cols[1:]):
            (alo, ahi), (blo, bhi) = ext[a], ext[b]
            bounds.append((ahi + blo) / 2 if ahi <= blo else ((alo + ahi) / 2 + (blo + bhi) / 2) / 2)
        return {"columns": cols, "bounds": bounds,
                "top": min(x["top"] for x in band), "bottom": max(x["bottom"] for x in band)}
    return None


V_RULE_MERGE = 3.0  # pt; vertical border rects this close in x are one border


def vertical_spans(rects, lines):
    """Vertical cell borders {x, top, bottom}: thin (<= 2 pt), taller-than-5-pt rects and vertical lines."""
    out = [{"x": (r["x0"] + r["x1"]) / 2, "top": r["top"], "bottom": r["bottom"]} for r in rects
           if r["x1"] - r["x0"] <= RULE_MAX_THICKNESS and r["bottom"] - r["top"] > 5]
    out += [{"x": ln["x0"], "top": ln["top"], "bottom": ln["bottom"]} for ln in lines
            if abs(ln["x1"] - ln["x0"]) <= RULE_MAX_THICKNESS and ln["bottom"] - ln["top"] > 5]
    return out


def vertical_rules(v_spans, y0, y1):
    """x of the vertical borders that overlap [y0, y1] (clustered; one x per border), sorted."""
    xs = sorted(v["x"] for v in v_spans if v["bottom"] > y0 and v["top"] < y1)
    clusters = []
    for x in xs:
        if clusters and x - clusters[-1][-1] <= V_RULE_MERGE:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    return [round(sum(c) / len(c), 1) for c in clusters]


def fit_model_to_rules(model, rule_xs):
    """Snap a header model to the table's vertical cell borders.

    Sane header (UID column leftmost) with as many columns as the borders delimit: boundaries become the
    interior borders. Otherwise, if the borders delimit 10 (or 9, the late table) columns, the header's labels
    are unreliable (2026 wk 33 prints a second "Unique ID." and no "Reporting"): columns are named by position
    and `repaired` is set; likewise when a sane header found fewer labels than the borders delimit.
    Otherwise the sane header is kept as is, and a garbled one is rejected (None).
    """
    sane = model["columns"][0] == "uid"
    n = len(rule_xs) - 1
    interior = list(rule_xs[1:-1])
    if sane and n == len(model["columns"]):
        return dict(model, bounds=interior)
    if n in (len(COLUMNS), len(COLUMNS) - 1):  # header garbled, or a label it lacks (e.g. wrapped "Death"+"s")
        cols = COLUMNS if n == len(COLUMNS) else [c for c in COLUMNS if c != "reporting"]
        return dict(model, columns=list(cols), bounds=interior, repaired=True)
    return model if sane else None


def gap_cluster_bounds(words, n_cols):
    """Fallback 1D x-gap clusterer (spec S3): cut at the n_cols-1 widest gaps between sorted x0.
    None if any column would get < 2 % of the words."""
    xs = sorted(x["x0"] for x in words)
    if len(xs) < n_cols:
        return None
    gaps = sorted(((xs[i + 1] - xs[i], i) for i in range(len(xs) - 1)), reverse=True)
    cuts = sorted(i for _, i in gaps[:n_cols - 1])
    bounds = [(xs[i] + xs[i + 1]) / 2 for i in cuts]
    counts = Counter(assign_columns(words, bounds))
    if any(counts.get(c, 0) < GAP_MIN_COLUMN_SHARE * len(words) for c in range(n_cols)):
        return None
    return bounds


def cases_numeric_fraction(cells_list):
    """Share of rows whose Cases cell parses as an integer (1.0 for no rows)."""
    if not cells_list:
        return 1.0
    return sum(parse_count(c.get("cases", [])) is not None for c in cells_list) / len(cells_list)


def column_probes(bounds):
    """One x inside each column, for rule detection."""
    return [bounds[0] - 15] + [(a + b) / 2 for a, b in zip(bounds, bounds[1:])] + [bounds[-1] + 15]


# ---------------- S4 UID anchoring ----------------

UID_RE = re.compile(r"^[A-Z]{2}/[A-Z]{2,4}/20\d{2}/(\d{1,2}/)?\d{1,5}$")
# Looser than UID_RE so malformed UIDs still anchor a (flagged) row instead of merging into the row above.
# Corpus typos: "0R/..." (zero-R, Wk 26 2025), "AP/PAP/2O26/...", "KL/K0T/2026/8/263", "MP/RAI2025/34/1569"
# (missing slash), "MH/NAS/20265/22/880" (5-digit year), "WB/ALI/205/40/1845". The "/" required after the
# year segment keeps dd/mm/yyyy dates out; prose ("TB/HIV/AIDS") has no year segment.
UID_PREFIX_RE = re.compile(r"^[A-Z0-9]{2}/[A-Z0-9]{2,4}/?2[0-9O]{2,4}/")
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


RULE_TOL = 1.5            # pt; edges this close in y are one rule
RULE_MIN_FRACTION = 0.8   # a row rule crosses at least this share of the columns
BAND_FALLBACK_LEAD = 2.0  # pt above a UID's top when no rule is found


RULE_MAX_THICKNESS = 2.0  # pt; borders are thin rects/lines, cell shading is a full line tall


def rule_spans(rects, lines):
    """Horizontal spans {top, x0, x1} of thin rects and horizontal lines (cell borders). Cell-shading rects
    (a text line tall) are excluded: in banded tables their edges line up across columns like a rule."""
    out = [{"top": r["top"], "x0": r["x0"], "x1": r["x1"]} for r in rects
           if r["bottom"] - r["top"] <= RULE_MAX_THICKNESS and r["x1"] - r["x0"] >= 3]
    out += [{"top": ln["top"], "x0": ln["x0"], "x1": ln["x1"]} for ln in lines
            if abs(ln["bottom"] - ln["top"]) <= RULE_MAX_THICKNESS]
    return out


def row_rules(h_edges, probe_xs):
    """y of horizontal table rules: clusters of edges that cross >= 80 % of the column probes.

    Cell borders run across every column; text-line boxes (a single column) are rejected.
    """
    edges = sorted(h_edges, key=lambda e: e["top"])
    tops = [e["top"] for e in edges]
    clusters = []
    for y in tops:
        if clusters and y - clusters[-1][-1] <= RULE_TOL:
            clusters[-1].append(y)
        else:
            clusters.append([y])
    rules = []
    for c in clusters:
        near = edges[bisect.bisect_left(tops, c[0] - RULE_TOL): bisect.bisect_right(tops, c[-1] + RULE_TOL)]
        hits = sum(1 for x in probe_xs if any(e["x0"] <= x <= e["x1"] for e in near))
        if hits >= RULE_MIN_FRACTION * len(probe_xs):
            rules.append(round(sum(c) / len(c), 2))
    return rules


def row_bands_ruled(anchors, rules, page_bottom, caps=()):
    """Row bands (start, end) from table rules, which handles top-aligned and vertically centred cells.

    A row starts at the last rule above its UID (below the previous UID) and ends at the first rule below
    it, the next row's start, a section heading (`caps`) or the page bottom. Without a rule, the row starts
    2 pt above its UID's top (the A3 UID-top band).
    """
    tops = [a["top"] for a in anchors]
    starts = []
    for k, t in enumerate(tops):
        floor = tops[k - 1] + 1 if k else float("-inf")
        above = [r for r in rules if floor < r <= t + 1]
        starts.append(max(above) if above else t - BAND_FALLBACK_LEAD)
    bands = []
    for k, t in enumerate(tops):
        below = [r for r in rules if r > t + 1]
        end = min(below) if below else page_bottom
        if k + 1 < len(tops):
            end = min(end, starts[k + 1])
        end = min([end] + [c for c in caps if c > t])
        bands.append((starts[k], end))
    return bands


def assign_columns(words, bounds):
    """Column index for each word by x-centre; `bounds` are the sorted column x-boundaries."""
    return [bisect.bisect_right(bounds, (x["x0"] + x["x1"]) / 2) for x in words]


# ---------------- S5 cell repair ----------------

DATE_RE = re.compile(r"^(\d{1,2})([-/.])(\d{1,2})([-/.])(\d{4}|\d{2})$")  # A4/A5: "03-01-24", "3/9/2026"
WINDOW_BEFORE, WINDOW_AFTER = timedelta(days=400), timedelta(days=14)
STATE_FUZZY_MIN = 90


def repair_date(tokens, week_start, week_end):
    """dd-mm-yyyy cell tokens -> (iso | None, raw, flags). Valid window [start-400d, end+14d]."""
    raw = " ".join(tokens)
    m = DATE_RE.match("".join(tokens))
    try:
        year = int(m.group(5)) + (2000 if len(m.group(5)) == 2 else 0) if m else 0
        d = date(year, int(m.group(3)), int(m.group(1))) if m else None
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


def _state_key(s):
    return re.sub(r"[^a-z]", "", s.lower().replace("&", "and"))


JURISDICTION_KEYS = {_state_key(j): j for j in JURISDICTIONS}
DNHDD = "Dadra and Nagar Haveli and Daman and Diu"
STATE_ALIASES = {_state_key(k): v for k, v in {
    "J&K": "Jammu and Kashmir",
    "A&N": "Andaman and Nicobar Islands", "A & N Islands": "Andaman and Nicobar Islands",
    "D&NH": DNHDD, "DNH & DD": DNHDD,
    # A5 corpus measurement: 2024-25 print "D&N Haveli"; the 2019-merged UT also appears under its old names
    "D&N Haveli": DNHDD, "Dadra & Nagar Haveli": DNHDD, "Daman & Diu": DNHDD,
    "Orissa": "Odisha",
}.items()}


def resolve_state(tokens):
    """State-column tokens -> (jurisdiction | None, flags). Never looks at the UID.

    Exact match ignoring case, spacing, punctuation and "&" vs "and" (a wrapped "Chhattisgar"+"h" is exact),
    then the alias map, then rapidfuzz ratio >= 90 (`state_fuzzy_matched`).
    """
    name = " ".join(" ".join(tokens).split())
    key = _state_key(name)
    if key.startswith("the") and key[3:] in JURISDICTION_KEYS:  # 2026: "The Dadra And Nagar Haveli ..."
        key = key[3:]
    if key in JURISDICTION_KEYS:
        return JURISDICTION_KEYS[key], []
    if key in STATE_ALIASES:
        return STATE_ALIASES[key], []
    if name:
        hit = process.extractOne(name, JURISDICTIONS, scorer=fuzz.ratio,
                                 processor=lambda s: s.lower(), score_cutoff=STATE_FUZZY_MIN)
        if hit:
            return hit[0], ["state_fuzzy_matched"]
    return None, ["state_unresolved"]


WRAP_COLUMNS = ("state", "district", "disease")
WRAP_FILL_TOL = 3.0  # pt


def join_wrapped(lines, extent):
    """Lines of one cell (lists of words) -> tokens, re-joining a word that Word broke mid-word because it is
    wider than the column ("Malappura" + "m"). Joined only when the line is one token that fills the column's
    extent on the page and the break falls between lowercase letters."""
    lo, hi = extent
    tokens, i = [], 0
    while i < len(lines):
        line = lines[i]
        nxt = lines[i + 1] if i + 1 < len(lines) else None
        tok = line[0]
        if (nxt and len(line) == 1 and tok["x0"] - lo <= WRAP_FILL_TOL and hi - tok["x1"] <= WRAP_FILL_TOL
                and tok["text"][-1:].islower() and nxt[0]["text"][:1].islower()):
            tokens.append(tok["text"] + nxt[0]["text"])
            tokens += [x["text"] for x in nxt[1:]]
            i += 2
            continue
        tokens += [x["text"] for x in line]
        i += 1
    return tokens


def repair_cells(cells, week_start, week_end):
    """cells: {column name: [tokens]} for one row band -> repaired fields + unique flags.

    Dates come from the `start` and `reporting` columns only, never from `comments`. The late-reported
    table has no Date of Reporting column: then date_reported is null with no flag (absent, not unparsed).
    """
    cell = lambda name: cells.get(name, [])  # noqa: E731
    flags = []
    state, f = resolve_state(cell("state"))
    flags += f
    cases, deaths = parse_count(cell("cases")), parse_count(cell("deaths"))
    if cases is None:
        flags.append("cases_unparsed")
    if deaths is None:
        flags.append("deaths_unparsed")
    date_start, start_raw, f = repair_date(cell("start"), week_start, week_end)
    flags += f
    if "reporting" in cells:
        date_reported, reported_raw, f = repair_date(cells["reporting"], week_start, week_end)
        flags += f
    else:
        date_reported, reported_raw = None, ""
    return {
        "state": state,
        "district": " ".join(cell("district")),
        "disease_raw": " ".join(cell("disease")),
        "cases": cases, "deaths": deaths,
        "date_start": date_start, "date_reported": date_reported,
        "date_start_raw": start_raw, "date_reported_raw": reported_raw,
        "status": " ".join(cell("status")),
        "action_text": " ".join(cell("comments")),
        "flags": list(dict.fromkeys(flags)),
    }


# ---------------- S6 section split ----------------

FOLLOW_UP_HEADING_RE = re.compile(r"follow\s*-?\s*up\b.*\bprevious\s+weeks?", re.I)
LATE_HEADING_RE = re.compile(r"previous\s+weeks?\b.*\blate\b|reported\s+late", re.I)
CURRENT_HEADING_RE = re.compile(r"reported\s+in\s+the\s+\d{1,2}\s*(?:st|nd|rd|th)?\s+week", re.I)
HEADING_MAX_WORDS = 12        # late / follow-up headings are matched by text alone (they span 40-59 % of the page)
WIDE_LINE_FRACTION = 0.5      # current-week headings must also span > 50 % ("reported in the 2nd week" occurs in comments)
CONTINUATION_RULE_GAP = 6.0  # pt; max gap between a page's top table border and its first continued line


def section_of_line(text):
    """Section heading text -> 'follow_up' | 'late_reported' | 'current_week' | None (case-insensitive).

    'follow_up' ("FOLLOW UP DISEASE OUTBREAKS OF PREVIOUS WEEKS", 2024) lists updates on earlier weeks'
    outbreaks; the schema has no such section, so emit_row writes those rows as late_reported + section_ambiguous.
    """
    if FOLLOW_UP_HEADING_RE.search(text):
        return "follow_up"
    if LATE_HEADING_RE.search(text):
        return "late_reported"
    if CURRENT_HEADING_RE.search(text):
        return "current_week"
    return None


def heading_section(line, width):
    """A line (list of words) -> its section if it is a section heading, else None."""
    sec = section_of_line(_line_text(line))
    if sec in ("follow_up", "late_reported"):
        return sec if len(line) <= HEADING_MAX_WORDS else None
    if sec == "current_week" and line[-1]["x1"] - line[0]["x0"] > WIDE_LINE_FRACTION * width:
        return sec
    return None


def assign_sections(events):
    """events: (page, top, 'heading', section) | (page, top, 'row', row_index), any order.
    -> {row_index: section of the most recent heading above it in reading order, or None}."""
    out, current = {}, None
    for _, _, kind, payload in sorted(events, key=lambda e: (e[0], e[1], e[2] != "heading")):
        if kind == "heading":
            current = payload
        else:
            out[payload] = current
    return out


# ---------------- S7 bulletin week ----------------

def resolve_week(manifest_row):
    """Manifest row -> bulletin week. The cover-page range (A2, `cover_range`) is authoritative; a page
    heading never changes it. Without a range, the ISO week of the index label is used."""
    year = int(manifest_row["bulletin_year"])
    first, last = int(manifest_row["epi_week_first"]), int(manifest_row["epi_week_last"])
    if manifest_row.get("cover_range"):
        start, end = (date.fromisoformat(s) for s in manifest_row["cover_range"].split("/"))
    else:
        start, end = date.fromisocalendar(year, first, 1), date.fromisocalendar(year, last, 7)
    return {"bulletin_year": year, "epi_week_first": first, "epi_week_last": last,
            "week_start": start, "week_end": end, "combined": first != last}


# ---------------- S8 page-1 header ----------------

SUBMITTED_RE = re.compile(r"States\s*([-/]?)\s*UT.?s\s+Submitted\s+outbreak\s+report\s*\(\s*including\s+NIL\s+report\s*\)\s*(\d+)", re.I)
NIL_RE = re.compile(r"Submitted\s*.NIL.\s*outbreak\s+report\s*(\d+)", re.I)
LABEL_VARIANTS = {"/": "States/UT's", "-": "States-UT's"}


def extract_header(text):
    """Page-1 text -> header fields of the week_header schema (counts as printed; never summed with rows)."""
    m, n = SUBMITTED_RE.search(text), NIL_RE.search(text)
    if not m:
        return {"header_present": False, "header_submitted_incl_nil": None, "header_nil": None,
                "header_label_variant": "absent"}
    return {"header_present": True, "header_submitted_incl_nil": int(m.group(2)),
            "header_nil": int(n.group(1)) if n else None,
            "header_label_variant": LABEL_VARIANTS.get(m.group(1), "other")}


# ---------------- S9 emit ----------------

BLOCKING = {"uid_unparsed", "date_unparsed", "state_unresolved", "cases_unparsed",
            "interval_negative", "interval_gt_60d", "section_ambiguous"}  # schema.json outbreak.quality
INTERVAL_MAX = 60
OUTBREAK_FIELDS = SCHEMA["$defs"]["outbreak"]["required"]
HEADER_FIELDS = SCHEMA["$defs"]["week_header"]["required"]


def emit_row(fields, uid, uid_raw, section, page, prov):
    """Repaired cells -> one schema `outbreak` row. `fields` is repair_cells output with all row flags merged.

    A row with no section heading above it is emitted as current_week + `section_ambiguous` (flagged); a row
    under a follow-up heading as late_reported + `section_ambiguous`.
    """
    flags = list(fields["flags"])
    if prov["epi_week_first"] != prov["epi_week_last"]:
        flags.append("combined_bulletin")
    interval = None
    if fields["date_start"] and fields["date_reported"]:
        interval = (date.fromisoformat(fields["date_reported"]) - date.fromisoformat(fields["date_start"])).days
        if interval < 0:
            flags.append("interval_negative")
        elif interval > INTERVAL_MAX:
            flags.append("interval_gt_60d")
    if section in (None, "follow_up"):
        flags.append("section_ambiguous")
    flags = list(dict.fromkeys(flags))
    provenance = {"pdf_sha256": prov["pdf_sha256"], "pdf_url": prov["pdf_url"], "page": page,
                  "page_anchor": f"{prov['pdf_url']}#page={page}", "bulletin_year": prov["bulletin_year"],
                  "epi_week_first": prov["epi_week_first"], "epi_week_last": prov["epi_week_last"]}
    row = {
        "row_id": hashlib.sha256(f"{prov['pdf_sha256']}{page}{uid_raw}".encode()).hexdigest()[:16],
        "uid": uid, "uid_raw": uid_raw,
        "section": {None: "current_week", "follow_up": "late_reported"}.get(section, section),
        "interval_days_proxy": interval, "interval_kind": "start_to_report_proxy", "detection_separable": False,
        "provenance": provenance, "flags": flags, "quality": "flagged" if BLOCKING & set(flags) else "clean",
    }
    row.update({k: fields[k] for k in ("state", "district", "disease_raw", "cases", "deaths", "date_start",
                                       "date_reported", "date_start_raw", "date_reported_raw", "status",
                                       "action_text")})
    return {k: row[k] for k in OUTBREAK_FIELDS}


def week_header_row(hdr, rows, prov):
    """One `week_header` row. Listed counts use every row with a resolved state (State column only)."""
    current = {r["state"] for r in rows if r["state"] and r["section"] == "current_week"}
    listed = {r["state"] for r in rows if r["state"]}
    if not hdr["header_present"]:
        consistency = "header_missing"
    elif hdr["header_submitted_incl_nil"] < len(current):
        consistency = "header_below_listed"
    else:
        consistency = "consistent"
    out = {"bulletin_year": prov["bulletin_year"], "epi_week_first": prov["epi_week_first"],
           "epi_week_last": prov["epi_week_last"], "pdf_sha256": prov["pdf_sha256"], **hdr,
           "n_jurisdictions_listed_current": len(current), "n_jurisdictions_listed_any": len(listed),
           "consistency": consistency}
    return {k: out[k] for k in HEADER_FIELDS}


# ---------------- page + PDF assembly ----------------

def _centre_y(x):
    return (x["top"] + x["bottom"]) / 2


def _line_text(line):
    return " ".join(x["text"] for x in line)


def column_extents(words, model):
    """{column: (min x0, max x1)} of the words in each column."""
    ext = {}
    for x, col in zip(words, assign_columns(words, model["bounds"])):
        name = model["columns"][col]
        lo, hi = ext.get(name, (x["x0"], x["x1"]))
        ext[name] = (min(lo, x["x0"]), max(hi, x["x1"]))
    return ext


def _cells(words, model, extents=None):
    """Words of one row band -> {column: tokens in reading order}; char-wrapped words re-joined (S5)."""
    by_col = {c: [] for c in model["columns"]}
    for x, col in zip(words, assign_columns(words, model["bounds"])):
        by_col[model["columns"][col]].append(x)
    cells = {}
    for name, ws in by_col.items():
        lines = group_lines(ws)
        if extents and name in WRAP_COLUMNS and name in extents:
            cells[name] = join_wrapped(lines, extents[name])
        else:
            cells[name] = [x["text"] for line in lines for x in line]
    return cells


def _page_rows(table, h_edges, bottom, model, caps):
    """Anchor rows in one table region (one column model) -> (rows, rules)."""
    col0 = [x for x, c in zip(table, assign_columns(table, model["bounds"])) if c == 0]
    anchors = anchor_uids(col0)
    rules = row_rules(h_edges, column_probes(model["bounds"])) if h_edges else []
    extents = column_extents(table, model)
    rows = []
    for a, (start, end) in zip(anchors, row_bands_ruled(anchors, rules, bottom, caps)):
        band = [x for x in table if start <= _centre_y(x) < end]
        rows.append({"anchor": a, "band": (start, end), "cells": _cells(band, model, extents)})
    return rows, rules


def _region_rows(table, h_edges, bottom, model, caps, stats):
    """_page_rows + the S3 sanity check: if < 80 % of rows have a numeric Cases cell, refit the column
    boundaries with the gap clusterer and keep the refit only if it raises that share."""
    rows, rules = _page_rows(table, h_edges, bottom, model, caps)
    frac = cases_numeric_fraction([r["cells"] for r in rows])
    if len(rows) >= 2 and frac < CASES_NUMERIC_MIN:
        bounds = gap_cluster_bounds(table, len(model["columns"]))
        alt = _page_rows(table, h_edges, bottom, {"columns": model["columns"], "bounds": bounds}, caps) \
            if bounds else None
        if alt and cases_numeric_fraction([r["cells"] for r in alt[0]]) > frac:
            rows, rules = alt
            stats["pages_refit"] += 1
        else:
            stats["pages_refit_rejected"] += 1
    return rows, rules


def layout_page(words, h_edges, width, height, model, v_spans=()):
    """One page's upright words -> rows, continuation of the previous page's last row, section headings.

    `model` is the column model carried from the previous page. A header row on this page starts a new model
    for the region below it; the region above it (rows of the previous table, e.g. before a mid-page
    late-section heading) keeps the carried model.
    Returns {model, rows, continuation, closed, headings, stats}. `continuation` holds the words above the
    page's first row (or first table rule / wide line / header), split by the carried model's columns.
    """
    stats = Counter()
    kept, dropped = strip_noise_words(words)
    headings, heading_ids, wide_tops = [], set(), []
    for ln in group_lines(kept):
        if ln[-1]["x1"] - ln[0]["x0"] > WIDE_LINE_FRACTION * width:
            wide_tops.append(ln[0]["top"])
        sec = heading_section(ln, width)
        if sec:
            headings.append((ln[0]["top"], sec))
            heading_ids.update(id(x) for x in ln)
    out = {"model": model, "rows": [], "continuation": None, "closed": False, "headings": headings, "stats": stats}
    uid_tops = [x["top"] for x in kept if UID_PREFIX_RE.match(x["text"])]
    header = find_header(kept, uid_tops)
    if header:
        found = header
        header = fit_model_to_rules(header, vertical_rules(v_spans, header["top"], height))
        stats["headers_rejected" if header is None else
              "headers_repaired_by_borders" if header.get("repaired") else "headers"] += 1
        if header is None:  # keep its words out of the table body
            heading_ids.update(id(x) for x in kept if found["top"] - 1 <= x["top"] <= found["bottom"])
    carried = model
    if header is None and carried is None:
        stats["pages_without_column_model"] += bool(uid_tops)
        return out
    out["model"] = header or carried
    body = [x for x in kept if id(x) not in heading_ids
            and not (header and header["top"] - 1 <= x["top"] <= header["bottom"])]
    caps = [t for t, _ in headings]
    split = header["top"] - 1 if header else height
    upper = [x for x in body if x["top"] < split]
    rows, rules = _region_rows(upper, h_edges, split, carried, caps, stats) if carried else ([], [])
    if carried is None and any(UID_PREFIX_RE.match(x["text"]) for x in upper):
        stats["pages_without_column_model"] += 1
    first_rows, first_rules = rows, rules
    if header:
        lower = [x for x in body if x["top"] > header["bottom"]]
        lrows, lrules = _region_rows(lower, h_edges, height, header, caps, stats)
        rows, rules = rows + lrows, rules or lrules
    stats["pages_ruled" if rules else "pages_unruled"] += bool(rows)
    for r in rows:
        start, end = r["band"]
        r["office"] = any(start <= _centre_y(x) < end for x in dropped)
    out["rows"] = rows
    # continuation zone: above the first row / first rule / heading / this page's header. A wide line stops it
    # only on unruled pages: on ruled pages a row split mid-row continues with a full-width line.
    stoppers = [height] + (wide_tops if not first_rules else []) + [t for t, _ in headings] + [split]
    if first_rows:
        stoppers.append(first_rows[0]["band"][0])
    elif upper:
        first = min(_centre_y(x) for x in upper)
        stoppers += [r for r in first_rules if r > first]
    zone_end = min(stoppers)
    zone = [x for x in upper if _centre_y(x) < zone_end]
    # a row split by a page break resumes right under the table's top border; text with no rule just above
    # it (e.g. a "COVID-19 STATUS" page after the table) is not a continuation. Unruled pages: accepted.
    if carried is not None and zone:
        top = min(x["top"] for x in zone)
        if not first_rules or any(top - CONTINUATION_RULE_GAP <= r <= top + 1 for r in first_rules):
            out["continuation"] = {"cells": _cells(zone, carried),
                                   "office": any(_centre_y(x) < zone_end for x in dropped)}
    # the last row (or the continued row) stays open into the next page unless text follows it on this page
    last_end = rows[-1]["band"][1] if rows else zone_end
    out["closed"] = any(x["top"] >= last_end for x in kept)
    return out


def parse_pdf(path, manifest_row):
    """One bulletin -> (outbreak rows, week_header row, stats)."""
    import pdfplumber

    wk = resolve_week(manifest_row)
    prov = {"pdf_sha256": manifest_row["sha256"], "pdf_url": manifest_row["url"], "bulletin_year": wk["bulletin_year"],
            "epi_week_first": wk["epi_week_first"], "epi_week_last": wk["epi_week_last"]}
    raw, events, stats = [], [], Counter()
    hdr, model, open_row = extract_header(""), None, False
    with pdfplumber.open(path) as pdf:
        for pn, page in enumerate(pdf.pages, start=1):
            words = page_words(page)
            text = "\n".join(_line_text(ln) for ln in group_lines(words))
            kind = classify(text, page.chars, pn)
            stats[f"pages_{kind}"] += 1
            if pn == 1:
                hdr = extract_header(text)
            if kind in ("header", "chart") or (kind == "other" and not open_row):
                lay = layout_page(words, [], page.width, page.height, None)
                events += [(pn, t, "heading", s) for t, s in lay["headings"]]
                continue
            h_edges = rule_spans(page.rects, page.lines)
            v_spans = vertical_spans(page.rects, page.lines)
            lay = layout_page(words, h_edges, page.width, page.height, model, v_spans)
            stats.update(lay["stats"])
            events += [(pn, t, "heading", s) for t, s in lay["headings"]]
            if lay["continuation"] and raw and open_row:
                for col, toks in lay["continuation"]["cells"].items():
                    raw[-1]["cells"].setdefault(col, []).extend(toks)
                raw[-1]["office"] |= lay["continuation"]["office"]
                stats["continuations"] += 1
            model = lay["model"]
            for r in lay["rows"]:
                events.append((pn, r["anchor"]["top"], "row", len(raw)))
                raw.append({"page": pn, **r})
            open_row = bool(raw) and not lay["closed"]
    sections = assign_sections(events)
    rows = []
    for i, r in enumerate(raw):
        fields = repair_cells(r["cells"], wk["week_start"], wk["week_end"])
        fields["flags"] = list(dict.fromkeys(r["anchor"]["flags"] + fields["flags"]
                                             + (["office_line_stripped"] if r["office"] else [])))
        rows.append(emit_row(fields, r["anchor"]["uid"], r["anchor"]["uid_raw"], sections[i], r["page"], prov))
        stats["rows_late_without_reporting_col"] += "reporting" not in r["cells"]
    stats["late_heading_found"] += any(e[2] == "heading" and e[3] == "late_reported" for e in events)
    return rows, week_header_row(hdr, rows, prov), stats


# ---------------- CLI ----------------

def _csv_value(v):
    if v is None:
        return ""
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    return str(v)


def write_csv(path, rows, fields):
    with open(path, "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=fields)
        wr.writeheader()
        for r in rows:
            wr.writerow({k: _csv_value(r[k]) for k in fields})


def _parse_one(args):
    path, mrow = args
    return parse_pdf(path, mrow)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Parse IDSP weekly outbreak PDFs -> outbreaks.csv + week_headers.csv")
    ap.add_argument("--raw", required=True)
    ap.add_argument("--manifest", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args(argv)

    with open(args.manifest, newline="") as f:
        manifest = list(csv.DictReader(f))
    jobs = [(str(Path(args.raw) / m["file"]), m) for m in manifest]
    missing = [p for p, _ in jobs if not Path(p).exists()]
    if missing:
        print(f"parse: {len(missing)} PDFs missing from {args.raw} (run 'make fetch')")
        return 2
    with ProcessPoolExecutor(max_workers=args.jobs) as ex:
        results = list(ex.map(_parse_one, jobs))  # manifest order

    rows = [r for res in results for r in res[0]]
    headers = [res[1] for res in results]
    stats = sum((res[2] for res in results), Counter())
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    write_csv(out / "outbreaks.csv", rows, OUTBREAK_FIELDS)
    write_csv(out / "week_headers.csv", headers, HEADER_FIELDS)

    n, clean = len(rows), sum(r["quality"] == "clean" for r in rows)
    flags = Counter(f for r in rows for f in r["flags"])
    print(f"parse: {len(manifest)} bulletins, {sum(v for k, v in stats.items() if k.startswith('pages_') and k[6:] in ('header', 'chart', 'table', 'other'))} pages "
          f"(table {stats['pages_table']}, chart {stats['pages_chart']}, other {stats['pages_other']}, header {stats['pages_header']})")
    print(f"rows_total={n} rows_clean={clean} rows_flagged={n - clean} pct_flagged={100 * (n - clean) / max(n, 1):.1f}%")
    print("sections: " + ", ".join(f"{k}={v}" for k, v in sorted(Counter(r['section'] for r in rows).items())))
    print("flags: " + ", ".join(f"{k}={v}" for k, v in flags.most_common()))
    hp = sum(h["header_present"] for h in headers)
    print(f"headers: present {hp}/{len(headers)} ({100 * hp / max(len(headers), 1):.1f}%); consistency "
          + ", ".join(f"{k}={v}" for k, v in sorted(Counter(h['consistency'] for h in headers).items())))
    print("layout: " + ", ".join(f"{k}={stats[k]}" for k in ("headers", "headers_repaired_by_borders",
                                                             "headers_rejected", "pages_ruled", "pages_unruled", "pages_refit",
                                                             "pages_refit_rejected", "pages_without_column_model",
                                                             "continuations", "late_heading_found",
                                                             "rows_late_without_reporting_col")))
    dup = n - len({r["row_id"] for r in rows})
    print(f"wrote {out / 'outbreaks.csv'} ({n} rows), {out / 'week_headers.csv'} ({len(headers)} rows); duplicate row_ids={dup}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
