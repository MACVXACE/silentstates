"""outputs/numbers.json: the Lane A corpus keys (A7).

    python -m a.numbers --outputs outputs

Computes the keys below from the committed outputs/ and merges them into numbers.json. Every other key is kept as
it is (Lane B's `make eval` merges K1/K3 keys; freeze fills freeze_commit). n_forms = number of rows in
records_717.csv, once `make forms` has written it. Every key PREREG §4 requires is present, as null until its owner
fills it.

Definitions (eval/PREREG.md):
- K2: % of bulletins with the page-1 header; % `consistent`; k2_errata_n = number of `header_below_listed` bulletins.
- K4: start->report interval proxy over rows with quality = clean, section = current_week and both dates present.
  Median, IQR = [Q1, Q3] (statistics.quantiles, method "inclusive"), share <= 7 days with a 95 % Wilson CI.
  k4_excluded counts excluded rows per reason. Sensitivity (PREREG K4): the same stats over current_week rows with both
  dates, clean or flagged -> k4_sensitivity_incl_flagged.
- K4b (locked before Shift 2): true late_reported rows / all rows = 766 / 7006. The 4 rows flagged section_ambiguous
  (the 2024 follow-up section) are left out of the numerator only; the denominator is every row (PREREG "all rows").
"""
import argparse
import csv
import json
import math
import statistics
import sys
from pathlib import Path

from a.matrix import load_headers, load_rows
from a.parse import JURISDICTIONS

REQUIRED_KEYS = ["rows_total", "rows_clean", "n_bulletins", "n_weeks_covered", "n_forms", "k1_ours", "k1_ours_ci",
                 "k1_naive_default", "k1_naive_tuned", "k1_baseline", "k2_header_present_pct", "k2_consistent_pct",
                 "k2_errata_n", "k3_rules_f1", "k3_llm_f1", "k3_llm_cost", "k3_kappa", "k4_median", "k4_iqr",
                 "k4_le7_share", "k4_le7_ci", "k4b_late_share", "wk3_2026_header_submitted", "freeze_commit"]
Z95 = 1.959963984540054
KURNOOL_UID = "AP/KUR/2025/38/1735"


def wilson(x, n, z=Z95):
    """95 % Wilson score interval for x successes in n, rounded to 4 places; None if n == 0."""
    if n == 0:
        return None
    p = x / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)]


def _num(x):
    return int(x) if float(x).is_integer() else round(x, 2)


def k4_stats(rows):
    excluded = {"flagged": 0, "late_reported": 0, "missing_date": 0}
    days = []
    for r in rows:
        if r["quality"] != "clean":
            excluded["flagged"] += 1
        elif r["section"] != "current_week":
            excluded["late_reported"] += 1
        elif r["interval_days_proxy"] is None:
            excluded["missing_date"] += 1
        else:
            days.append(r["interval_days_proxy"])
    out = {"k4_n": len(days), "k4_excluded": excluded, "k4_median": None, "k4_iqr": None,
           "k4_le7_share": None, "k4_le7_ci": None}
    if days:
        q1, _, q3 = statistics.quantiles(days, n=4, method="inclusive") if len(days) > 1 else (days[0],) * 3
        le7 = sum(d <= 7 for d in days)
        out.update(k4_median=_num(statistics.median(days)), k4_iqr=[_num(q1), _num(q3)],
                   k4_le7_share=round(le7 / len(days), 4), k4_le7_ci=wilson(le7, len(days)))
    return out


def compute(rows, headers):
    n_b = len(headers)
    weeks = {(h["bulletin_year"], w) for h in headers for w in range(h["epi_week_first"], h["epi_week_last"] + 1)}
    late = sum(r["section"] == "late_reported" and "section_ambiguous" not in r["flags"] for r in rows)
    wk3 = [h for h in headers if (h["bulletin_year"], h["epi_week_last"]) == (2026, 3)]
    kurnool = [r for r in rows if r["uid"] == KURNOOL_UID]
    out = {
        "rows_total": len(rows),
        "rows_clean": sum(r["quality"] == "clean" for r in rows),
        "n_bulletins": n_b,
        "n_weeks_covered": len(weeks),
        "n_jurisdictions": len(JURISDICTIONS),
        "n_filing_cells": len(JURISDICTIONS) * n_b,
        "k2_header_present_pct": round(100 * sum(h["header_present"] for h in headers) / n_b, 1) if n_b else None,
        "k2_consistent_pct": round(100 * sum(h["consistency"] == "consistent" for h in headers) / n_b, 1) if n_b else None,
        "k2_errata_n": sum(h["consistency"] == "header_below_listed" for h in headers),
        "k4b_late_share": round(late / len(rows), 4) if rows else None,
        "n_interval_outliers": sum(any(f in r["flags"] for f in ("interval_gt_60d", "interval_negative")) for r in rows),
        "wk3_2026_header_submitted": wk3[0]["header_submitted_incl_nil"] if len(wk3) == 1 else None,
        "kurnool_interval_days": kurnool[0]["interval_days_proxy"] if len(kurnool) == 1 else None,
    }
    out.update(k4_stats(rows))
    sens = k4_stats([dict(r, quality="clean") for r in rows])
    out["k4_sensitivity_incl_flagged"] = {k: sens[k] for k in ("k4_n", "k4_median", "k4_iqr", "k4_le7_share", "k4_le7_ci")}
    return out


def gdrive_bulletins(manifest):
    """Bulletins the official IDSP index links as Google Drive files (data/manifest.csv host == gdrive)."""
    if not Path(manifest).exists():
        return None
    with open(manifest, newline="") as f:
        return sum(r["host"] == "gdrive" for r in csv.DictReader(f))


def merge(existing, computed):
    """Computed keys overwrite; every other existing key is kept; missing required keys become null."""
    merged = {k: existing.get(k) for k in REQUIRED_KEYS}
    merged.update({k: v for k, v in existing.items() if k not in merged})
    merged.update(computed)
    return merged


def main(argv=None):
    ap = argparse.ArgumentParser(description="Lane A corpus keys -> outputs/numbers.json (merge)")
    ap.add_argument("--outputs", required=True)
    args = ap.parse_args(argv)
    out = Path(args.outputs)
    path = out / "numbers.json"
    existing = json.loads(path.read_text()) if path.exists() else {}
    computed = compute(load_rows(out / "outbreaks.csv"), load_headers(out / "week_headers.csv"))
    computed["n_bulletins_gdrive"] = gdrive_bulletins(Path(__file__).resolve().parents[1] / "data" / "manifest.csv")
    forms = out / "records_717.csv"
    if forms.exists():                          # A9: one record per 7-1-7 pre-fill (make forms)
        with open(forms, newline="") as f:
            computed["n_forms"] = sum(1 for _ in csv.DictReader(f))
    merged = merge(existing, computed)
    path.write_text(json.dumps(merged, indent=2) + "\n")
    nulls = [k for k in REQUIRED_KEYS if merged[k] is None]
    print(f"numbers: wrote {path} ({len(computed)} Lane A keys); required keys still null: {', '.join(nulls) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
