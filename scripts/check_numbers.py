"""Every number in README.md / demo/SCRIPT.md must come from outputs/numbers.json (CLAUDE.md, PREREG §0).

    python scripts/check_numbers.py --numbers outputs/numbers.json --docs README.md demo/SCRIPT.md [--allow-pending]

Checks, per document:
- `{{key}}` placeholders: the key must exist in numbers.json (else ERROR unknown_key). A key whose value is still null
  is `pending` (ERROR, or a notice with --allow-pending, for use before Lane B/freeze keys exist).
- A document that does not exist yet is reported and skipped (not an error).
- Literal numbers outside placeholders, code spans, URLs, timestamps, years and "7-1-7" are listed for human review when their value is not a
  value in numbers.json. They are NOT errors: sourced external facts (e.g. NCDC's IHIP completeness) are allowed when
  cited per PRIOR_ART_AUDIT.md, which this script cannot judge.
Exit 0 if no errors, 1 otherwise.
"""
import argparse
import json
import re
import sys
from pathlib import Path

PLACEHOLDER_RE = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
CODE_RE = re.compile(r"`[^`]*`")
URL_RE = re.compile(r"\bhttps?://\S+|\b\w+\.(?:md|csv|json|html|pdf|docx|py)\b|\bPMC\d+|\b\d{4}\.\d{4,5}\b")
# Not quantities: timestamps (0:30), "7-1-7", calendar years, markdown list markers, week/date ranges' year parts.
NOT_QUANTITY_RE = re.compile(r"\b\d{1,2}:\d{2}\b|\b7-1-7\b|\b(?:19[5-9]\d|20[0-3]\d)\b|^\s*\d+\.\s")
NUMBER_RE = re.compile(r"(?<![\w.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?%?(?![\w])")


def flat_values(obj):
    """Every number in numbers.json, nested lists/dicts included."""
    if isinstance(obj, bool) or obj is None:
        return set()
    if isinstance(obj, (int, float)):
        return {float(obj)}
    if isinstance(obj, dict):
        obj = list(obj.values())
    if isinstance(obj, list):
        return set().union(*(flat_values(v) for v in obj)) if obj else set()
    return set()


def literal_numbers(line):
    """Numbers written as literals (not placeholders, code, URLs or file names) in one line."""
    for rx in (PLACEHOLDER_RE, CODE_RE, URL_RE, NOT_QUANTITY_RE):
        line = rx.sub(" ", line)
    return [m.group(0) for m in NUMBER_RE.finditer(line)]


def _as_float(tok):
    try:
        return float(tok.rstrip("%").replace(",", ""))
    except ValueError:
        return None


def check_doc(path, numbers, known_values):
    """-> (errors, pending, unverified_literals); each a list of (line_no, text)."""
    errors, pending, literals = [], [], []
    for i, line in enumerate(Path(path).read_text().splitlines(), 1):
        for key in PLACEHOLDER_RE.findall(line):
            if key not in numbers:
                errors.append((i, f"unknown_key {{{{{key}}}}}: not in numbers.json"))
            elif numbers[key] is None:
                pending.append((i, f"{{{{{key}}}}} is null in numbers.json (not computed yet)"))
        for tok in literal_numbers(line):
            if _as_float(tok) not in known_values:
                literals.append((i, tok))
    return errors, pending, literals


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--numbers", required=True)
    ap.add_argument("--docs", nargs="+", required=True)
    ap.add_argument("--allow-pending", action="store_true", help="null keys are notices, not errors (pre-freeze)")
    args = ap.parse_args(argv)

    npath = Path(args.numbers)
    if not npath.exists():
        print(f"check-numbers: ERROR {npath} not found (run `python -m a.numbers --outputs outputs`)")
        return 1
    numbers = json.loads(npath.read_text())
    known = flat_values(numbers)

    n_err = n_pending = 0
    for doc in args.docs:
        if not Path(doc).exists():
            print(f"  SKIP {doc}: does not exist yet (nothing to check)")
            continue
        errors, pending, literals = check_doc(doc, numbers, known)
        n_err += len(errors)
        n_pending += len(pending)
        status = "FAIL" if errors or (pending and not args.allow_pending) else "OK  "
        print(f"  {status} {doc}: {len(errors)} errors, {len(pending)} pending placeholders, "
              f"{len(literals)} literal numbers not in numbers.json (review)")
        for i, msg in errors:
            print(f"    ERROR   {doc}:{i}: {msg}")
        for i, msg in pending:
            print(f"    PENDING {doc}:{i}: {msg}")
        if literals:
            print(f"    REVIEW  literals (must be sourced in PRIOR_ART_AUDIT.md/README or moved to numbers.json): "
                  + ", ".join(f"{tok}@{i}" for i, tok in literals))
    failed = n_err + (0 if args.allow_pending else n_pending)
    print(f"check-numbers: {n_err} errors, {n_pending} pending" + (" (allowed)" if args.allow_pending else "")
          + ("" if failed else " -> OK"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
