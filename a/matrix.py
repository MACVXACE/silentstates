"""Filing matrix, errata and interval outliers from the parsed corpus (A6).

    python -m a.matrix --in outputs --out outputs

- filing_matrix.csv: one schema `filing_cell` per jurisdiction (36) x bulletin. A cell is `current_listed` if the
  bulletin lists >= 1 current-week outbreak for the jurisdiction, else `late_only` if it lists only late-reported
  ones, else `no_outbreak_listed` (exactly that: no outbreak listed in the public bulletin).
  Counted rows: every row with a resolved state (State column only), clean or flagged, EXCEPT rows flagged
  `section_ambiguous`: under the 2024 "FOLLOW UP ... PREVIOUS WEEKS" heading (locked A6 decision) or before any
  heading. Those, and rows with no resolved state, go to errata.csv instead.
- errata.csv: header_below_listed / header_missing / header_nil_exceeds_submitted bulletins, and every row left
  out of the matrix, with pdf_sha256 + page_anchor. No schema def (check-schema SKIPs it).
- interval_outliers.csv: every row flagged interval_gt_60d or interval_negative, with its page_anchor.
  No schema def (check-schema SKIPs it).
"""
import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

from a.parse import JURISDICTIONS, SCHEMA, write_csv

CELL_FIELDS = SCHEMA["$defs"]["filing_cell"]["required"]
ERRATA_FIELDS = ["kind", "reason", "bulletin_year", "epi_week_first", "epi_week_last", "pdf_sha256",
                 "page_anchor", "row_id", "uid_raw", "state", "detail"]
OUTLIER_FIELDS = ["row_id", "page_anchor", "uid", "uid_raw", "state", "district", "disease_raw", "date_start",
                  "date_reported", "interval_days_proxy", "flags", "quality", "section", "bulletin_year",
                  "epi_week_first", "epi_week_last", "pdf_sha256"]
INTERVAL_FLAGS = ("interval_gt_60d", "interval_negative")

REASONS = {
    "follow_up_excluded": "Row is under the 'FOLLOW UP DISEASE OUTBREAKS OF PREVIOUS WEEKS' heading: an update on an "
                          "earlier week's outbreak, neither a current-week nor a late-reported listing. Kept in "
                          "outbreaks.csv (late_reported + section_ambiguous); excluded from filing_matrix.",
    "section_unknown_excluded": "Row appears before any section heading, so its section is unknown. Kept in "
                                "outbreaks.csv (section_ambiguous); excluded from filing_matrix.",
    "state_unresolved_excluded": "State column did not resolve to one of the 36 jurisdictions. Kept in "
                                 "outbreaks.csv (state_unresolved); cannot be placed in filing_matrix.",
    "header_below_listed": "Page-1 header count of States/UTs that submitted (incl. NIL) is below the number of "
                           "jurisdictions with current-week rows in the same bulletin.",
    "header_missing": "Page-1 'Reporting Status of States/UTs' counts not found in the bulletin.",
    "header_nil_exceeds_submitted": "Page-1 NIL count exceeds the submitted (incl. NIL) count.",
}


def load_rows(path):
    """outbreaks.csv -> rows with provenance/flags decoded and integers parsed."""
    rows = []
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            r["provenance"] = json.loads(r["provenance"])
            r["flags"] = json.loads(r["flags"])
            r["state"] = r["state"] or None
            for k in ("cases", "deaths", "interval_days_proxy"):
                r[k] = int(r[k]) if r[k] != "" else None
            rows.append(r)
    return rows


def load_headers(path):
    with open(path, newline="") as f:
        hdrs = list(csv.DictReader(f))
    for h in hdrs:
        for k in ("bulletin_year", "epi_week_first", "epi_week_last", "n_jurisdictions_listed_current",
                  "n_jurisdictions_listed_any"):
            h[k] = int(h[k])
        for k in ("header_submitted_incl_nil", "header_nil"):
            h[k] = int(h[k]) if h[k] != "" else None
        h["header_present"] = h["header_present"] == "true"
    return hdrs


def exclusion(row):
    """Why a row is left out of the filing matrix, or None if it is counted."""
    if "section_ambiguous" in row["flags"]:
        return "follow_up_excluded" if row["section"] == "late_reported" else "section_unknown_excluded"
    if row["state"] is None:
        return "state_unresolved_excluded"
    return None


def _bulletin_order(headers):
    return sorted(headers, key=lambda h: (h["bulletin_year"], h["epi_week_first"], h["pdf_sha256"]))


def build_matrix(rows, headers):
    """-> filing cells, bulletin order x JURISDICTIONS order."""
    counts = Counter((r["provenance"]["pdf_sha256"], r["state"], r["section"]) for r in rows if exclusion(r) is None)
    cells = []
    for h in _bulletin_order(headers):
        for j in JURISDICTIONS:
            n_cur = counts[(h["pdf_sha256"], j, "current_week")]
            n_late = counts[(h["pdf_sha256"], j, "late_reported")]
            cell = "current_listed" if n_cur else "late_only" if n_late else "no_outbreak_listed"
            cells.append({"bulletin_year": h["bulletin_year"], "epi_week_first": h["epi_week_first"],
                          "epi_week_last": h["epi_week_last"], "jurisdiction": j, "cell": cell,
                          "n_current": n_cur, "n_late": n_late, "pdf_sha256": h["pdf_sha256"]})
    return cells


def build_errata(rows, headers):
    urls = {r["provenance"]["pdf_sha256"]: r["provenance"]["pdf_url"] for r in rows}
    out = []
    for h in _bulletin_order(headers):
        url = urls.get(h["pdf_sha256"])
        base = {"bulletin_year": h["bulletin_year"], "epi_week_first": h["epi_week_first"],
                "epi_week_last": h["epi_week_last"], "pdf_sha256": h["pdf_sha256"],
                "page_anchor": f"{url}#page=1" if url else "", "row_id": "", "uid_raw": "", "state": ""}
        kinds = []
        if h["consistency"] == "header_below_listed":
            kinds.append(("header_below_listed", f"header_submitted_incl_nil={h['header_submitted_incl_nil']}; "
                                                 f"n_jurisdictions_listed_current={h['n_jurisdictions_listed_current']}"))
        elif h["consistency"] == "header_missing":
            kinds.append(("header_missing", f"header_present={str(h['header_present']).lower()}"))
        if h["header_nil"] is not None and h["header_submitted_incl_nil"] is not None \
                and h["header_nil"] > h["header_submitted_incl_nil"]:
            kinds.append(("header_nil_exceeds_submitted", f"header_nil={h['header_nil']}; "
                                                          f"header_submitted_incl_nil={h['header_submitted_incl_nil']}"))
        out += [dict(base, kind=k, reason=REASONS[k], detail=d) for k, d in kinds]
    for r in rows:
        kind = exclusion(r)
        if kind:
            p = r["provenance"]
            out.append({"kind": kind, "reason": REASONS[kind], "bulletin_year": p["bulletin_year"],
                        "epi_week_first": p["epi_week_first"], "epi_week_last": p["epi_week_last"],
                        "pdf_sha256": p["pdf_sha256"], "page_anchor": p["page_anchor"], "row_id": r["row_id"],
                        "uid_raw": r["uid_raw"], "state": r["state"] or "",
                        "detail": f"section={r['section']}; flags={','.join(r['flags'])}"})
    return out


def build_outliers(rows):
    out = []
    for r in rows:
        if any(f in r["flags"] for f in INTERVAL_FLAGS):
            p = r["provenance"]
            out.append({**{k: r[k] for k in OUTLIER_FIELDS if k in r}, "page_anchor": p["page_anchor"],
                        "bulletin_year": p["bulletin_year"], "epi_week_first": p["epi_week_first"],
                        "epi_week_last": p["epi_week_last"], "pdf_sha256": p["pdf_sha256"]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="outbreaks.csv + week_headers.csv -> filing_matrix, errata, outliers")
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    rows = load_rows(Path(args.inp) / "outbreaks.csv")
    headers = load_headers(Path(args.inp) / "week_headers.csv")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    cells, errata, outliers = build_matrix(rows, headers), build_errata(rows, headers), build_outliers(rows)
    write_csv(out / "filing_matrix.csv", cells, CELL_FIELDS)
    write_csv(out / "errata.csv", errata, ERRATA_FIELDS)
    write_csv(out / "interval_outliers.csv", outliers, OUTLIER_FIELDS)

    cc = Counter(c["cell"] for c in cells)
    print(f"filing_matrix: {len(JURISDICTIONS)} jurisdictions x {len(headers)} bulletins = {len(cells)} cells "
          f"(current_listed={cc['current_listed']}, late_only={cc['late_only']}, "
          f"no_outbreak_listed={cc['no_outbreak_listed']})")
    print(f"errata: {len(errata)} entries (" + ", ".join(f"{k}={v}" for k, v in
                                                       sorted(Counter(e['kind'] for e in errata).items())) + ")")
    oc = Counter(f for o in outliers for f in o["flags"] if f in INTERVAL_FLAGS)
    print(f"interval_outliers: {len(outliers)} rows (interval_gt_60d={oc['interval_gt_60d']}, "
          f"interval_negative={oc['interval_negative']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
