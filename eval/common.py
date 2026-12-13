"""Shared Lane B evaluation primitives (eval/PREREG.md is the contract; nothing here may redefine it).

Standard library only. Every function is pure and unit-tested in eval/tests/.

- K1 fields and exact-match normalisation (PREREG §1 K1: dates -> ISO; strings casefold + whitespace collapse; no fuzzy credit).
- The 7 early-response action ids (schema.json form_717 enum; PREREG §1 K3).
- Wilson 95 % interval (same formula as a/numbers.py, re-implemented so Lane B does not import Lane A code).
- Cohen's kappa, binary F1, macro-F1.
- SPLIT.md parsing + hash verification (the draw list is the only authority for IRR/holdout coordinates).
"""
import csv
import hashlib
import math
import re
from datetime import date
from pathlib import Path

K1_FIELDS = ["uid", "state", "district", "disease_raw", "cases", "deaths", "date_start", "date_reported"]
ERA_IDS = [
    "ERA1_investigate_or_deploy",
    "ERA2_epi_analysis_risk_assessment",
    "ERA3_lab_confirmation",
    "ERA4_case_mgmt_ipc",
    "ERA5_community_countermeasures",
    "ERA6_risk_comm_engagement",
    "ERA7_coordination_mechanism",
]
COORD_COLS = ["pdf_sha256", "file", "page", "k", "n_human"]
# Column contract of ground_truth/varun_irr.csv (committed by Lane A in P3). Zainab's IRR file and the
# held-out K1 file reuse it so one checker and one scorer cover all three.
LABEL_COLUMNS = COORD_COLS + K1_FIELDS + ERA_IDS
DATE_FIELDS = {"date_start", "date_reported"}
INT_FIELDS = {"cases", "deaths"}
Z95 = 1.959963984540054

_WS = re.compile(r"\s+")
_DATE_PATTERNS = [
    # (regex, (day, month, year) group order, two-digit-year flag)
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"), ("y", "m", "d")),
    (re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})$"), ("d", "m", "y")),
    (re.compile(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2})$"), ("d", "m", "yy")),
]


def norm_str(v):
    """PREREG K1 string rule: casefold + whitespace collapse. None/blank -> '' (blank is a value, not a wildcard)."""
    if v is None:
        return ""
    return _WS.sub(" ", str(v)).strip().casefold()


def norm_uid(v):
    """UIDs: the string rule plus removal of all internal whitespace.

    A PDF text layer often splits a UID (`AS/LAK/2025/26/11 15`); the UID itself never contains whitespace,
    so removing it is not fuzzy credit. Applied identically to every arm and to the labels.
    """
    return _WS.sub("", norm_str(v))


def norm_date(v):
    """Generic, arm-neutral date normaliser -> ISO string, or the casefolded raw string when it does not parse.

    It understands ISO, d-m-yyyy and d-m-yy with -, / or . separators (the formats printed in the bulletins).
    All whitespace is removed first, so a date the PDF text layer split across lines (`05/12/2 025`) normalises
    for EVERY arm. This is deliberately generous to the baselines: a line break inside a cell is a text-layer
    artefact a human reader ignores, and crediting it only to our parser would inflate the K1 delta.
    Anything else (letters, transposed fields, impossible dates) is not repaired. Day-first is assumed (Indian usage).
    """
    s = _WS.sub("", norm_str(v))
    if not s:
        return ""
    for rx, order in _DATE_PATTERNS:
        m = rx.match(s)
        if not m:
            continue
        parts = dict(zip(order, (int(g) for g in m.groups())))
        year = parts.get("y", 2000 + parts.get("yy", 0))
        try:
            return date(year, parts["m"], parts["d"]).isoformat()
        except ValueError:
            return s
    return s


def norm_int(v):
    """Counts: an integer string -> canonical int string; anything else -> casefolded string ('' for blank)."""
    s = norm_str(v)
    if re.fullmatch(r"\d+", s):
        return str(int(s))
    return s


def norm_field(field, v):
    if field == "uid":
        return norm_uid(v)
    if field in DATE_FIELDS:
        return norm_date(v)
    if field in INT_FIELDS:
        return norm_int(v)
    return norm_str(v)


def field_match(field, gold, pred):
    """Exact match after the field's normaliser. A blank gold matches only a blank prediction."""
    return norm_field(field, gold) == norm_field(field, pred)


def wilson(x, n, z=Z95):
    """Wilson score interval [lo, hi] for x successes in n (4 dp); None if n == 0."""
    if n == 0:
        return None
    p = x / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def cohen_kappa(a, b):
    """Cohen's kappa for two equal-length label sequences. Returns None when undefined (n == 0).

    When expected agreement is 1 (both raters use a single identical category), kappa is undefined;
    we return None rather than 1.0 so a degenerate sample is never reported as perfect agreement.
    """
    if len(a) != len(b):
        raise ValueError("kappa: sequences differ in length")
    n = len(a)
    if n == 0:
        return None
    cats = sorted(set(a) | set(b))
    po = sum(x == y for x, y in zip(a, b)) / n
    pe = sum((a.count(c) / n) * (b.count(c) / n) for c in cats)
    if pe >= 1.0:
        return None
    return (po - pe) / (1 - pe)


def f1_binary(gold, pred, positive=1):
    """F1 for the positive class. None when the positive class is absent from both gold and pred (undefined)."""
    tp = sum(g == positive and p == positive for g, p in zip(gold, pred))
    fp = sum(g != positive and p == positive for g, p in zip(gold, pred))
    fn = sum(g == positive and p != positive for g, p in zip(gold, pred))
    if tp + fp + fn == 0:
        return None
    return 2 * tp / (2 * tp + fp + fn)


def macro_f1(gold_by_action, pred_by_action):
    """Unweighted mean of per-action positive-class F1 over the actions where F1 is defined.

    Returns (macro, per_action dict, n_defined). Undefined actions (no positives in gold or pred) are reported
    and excluded from the mean, never scored as 0 or 1.
    """
    per = {}
    for act in gold_by_action:
        per[act] = f1_binary(gold_by_action[act], pred_by_action[act])
    defined = [v for v in per.values() if v is not None]
    macro = sum(defined) / len(defined) if defined else None
    return macro, per, len(defined)


# --- SPLIT.md -----------------------------------------------------------------------------------------------

_DRAW_BLOCK = re.compile(r"```csv\n(set,pdf_sha256,bulletin_year,epi_week,page,k\n(?:[^\n]*\n)*?)```")
_HASH_LINE = re.compile(r"sha256\(draw list\) = `([0-9a-f]{64})`")
_LOOKUP_ROW = re.compile(r"^\| (irr|holdout) \| (\d{4}) wk(\d+) \| (\d+) \| (\d+) \| `([^`]+)` \|$", re.M)


class SplitError(Exception):
    pass


def load_split(path):
    """Parse ground_truth/SPLIT.md and verify the recorded sha256 of the canonical draw list.

    Returns a list of dicts: set, pdf_sha256, bulletin_year, epi_week, page, k, file.
    Raises SplitError when the block is missing, the hash differs, or the lookup table disagrees with the draw list.
    """
    text = Path(path).read_text()
    m = _DRAW_BLOCK.search(text)
    h = _HASH_LINE.search(text)
    if not m or not h:
        raise SplitError("SPLIT.md: draw list or recorded hash not found")
    block = m.group(1)
    digest = hashlib.sha256(block.encode()).hexdigest()
    if digest != h.group(1):
        raise SplitError(f"SPLIT.md: draw-list sha256 {digest} != recorded {h.group(1)}")
    rows = list(csv.DictReader(block.splitlines()))
    lookup = _LOOKUP_ROW.findall(text)
    if len(lookup) != len(rows):
        raise SplitError(f"SPLIT.md: lookup table has {len(lookup)} rows, draw list {len(rows)}")
    out = []
    for r, (st, yr, wk, page, k, fname) in zip(rows, lookup):
        if (r["set"], r["bulletin_year"], r["epi_week"], r["page"], r["k"]) != (st, yr, wk, page, k):
            raise SplitError(f"SPLIT.md: lookup row {fname} disagrees with draw list")
        out.append({
            "set": r["set"], "pdf_sha256": r["pdf_sha256"], "bulletin_year": int(yr), "epi_week": int(wk),
            "page": int(page), "k": int(k), "file": fname,
        })
    return out


def coord_key(row):
    """(pdf_sha256, page, k) as typed values; the identity of a labelled row."""
    return (row["pdf_sha256"].strip(), int(row["page"]), int(row["k"]))


def read_csv(path):
    with open(path, newline="", encoding="utf-8") as fh:
        rd = csv.DictReader(fh)
        return rd.fieldnames or [], list(rd)
