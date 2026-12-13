"""Read-only audit of Lane A's committed outputs against the schema contract and the manifest (Lane B, Phase 5).

    python eval/audit_outputs.py [--outputs outputs] [--json eval/audit_outputs.json]

Checks (each reports a count; a non-zero count in an INVARIANT check is a FAIL, in an OBSERVATION it is information):
- provenance: pdf_sha256 in manifest; pdf_url == manifest url; page_anchor == pdf_url#page=N; 1 <= page <= manifest
  pages; bulletin_year / epi_week match the manifest.
- duplicates: row_id unique; (pdf_sha256, page, normalised uid_raw) unique.
- raw vs normalised: a normalised date never exists without its raw string; a raw date that did not normalise carries
  `date_unparsed` (current-week start/reporting) -- i.e. no silent null; interval == reported - start.
- blank vs zero: counts of blank cases/deaths (they must stay blank, not 0) and whether each blank is flagged.
- quality: quality == flagged iff flags intersect the schema BLOCKING set; detection_separable is always false.
- matrix: filing_matrix.csv is recomputed from outbreaks.csv with the documented A6 rule and compared cell by cell.
- week_headers: exactly one row per manifest bulletin.
Holdout safety: only counts are printed. No row content is printed, so held-out bulletins are never exposed.
"""
import argparse
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
BLOCKING = {"uid_unparsed", "date_unparsed", "state_unresolved", "cases_unparsed", "interval_negative",
            "interval_gt_60d", "section_ambiguous"}  # schema.json outbreak.quality description (v1.2.1)


def audit(outputs, manifest_path):
    _, rows = C.read_csv(Path(outputs) / "outbreaks.csv")
    _, man = C.read_csv(manifest_path)
    _, cells = C.read_csv(Path(outputs) / "filing_matrix.csv")
    _, heads = C.read_csv(Path(outputs) / "week_headers.csv")
    mi = {m["sha256"]: m for m in man}
    inv = Counter({k: 0 for k in (
        "prov_sha_not_in_manifest", "prov_url_mismatch", "prov_anchor_mismatch", "prov_page_out_of_range",
        "prov_week_mismatch", "date_start_normalised_without_raw", "date_reported_normalised_without_raw",
        "date_start_raw_dropped_silently", "date_reported_raw_dropped_silently", "interval_mismatch",
        "interval_without_both_dates", "late_row_with_reporting_date", "quality_inconsistent",
        "detection_separable_not_false", "cases_not_integer", "deaths_not_integer")})
    obs = Counter({k: 0 for k in ("cases_blank", "deaths_blank", "cases_blank_flagged_cases_unparsed",
                                  "deaths_blank_flagged_deaths_unparsed", "clean_rows_with_deaths_unparsed")})
    ids, keys = Counter(), Counter()
    recount = defaultdict(lambda: [0, 0])
    for r in rows:
        p = json.loads(r["provenance"])
        flags = set(json.loads(r["flags"]))
        m = mi.get(p["pdf_sha256"])
        if m is None:
            inv["prov_sha_not_in_manifest"] += 1
            continue
        inv["prov_url_mismatch"] += p["pdf_url"] != m["url"]
        inv["prov_anchor_mismatch"] += p["page_anchor"] != f"{p['pdf_url']}#page={p['page']}"
        inv["prov_page_out_of_range"] += not (1 <= int(p["page"]) <= int(m["pages"]))
        inv["prov_week_mismatch"] += (str(p["bulletin_year"]), str(p["epi_week_first"]), str(p["epi_week_last"])) != (
            m["bulletin_year"], m["epi_week_first"], m["epi_week_last"])
        ids[r["row_id"]] += 1
        keys[(p["pdf_sha256"], p["page"], C.norm_uid(r["uid_raw"]))] += 1
        for f in ("date_start", "date_reported"):
            if r[f] and not r[f + "_raw"]:
                inv[f"{f}_normalised_without_raw"] += 1
            if r[f + "_raw"] and not r[f] and "date_unparsed" not in flags:
                inv[f"{f}_raw_dropped_silently"] += 1
        if r["date_start"] and r["date_reported"]:
            d = (date.fromisoformat(r["date_reported"]) - date.fromisoformat(r["date_start"])).days
            inv["interval_mismatch"] += str(d) != r["interval_days_proxy"]
        elif r["interval_days_proxy"]:
            inv["interval_without_both_dates"] += 1
        if r["section"] == "late_reported" and r["date_reported"]:
            inv["late_row_with_reporting_date"] += 1
        inv["quality_inconsistent"] += (r["quality"] == "flagged") != bool(flags & BLOCKING)
        inv["detection_separable_not_false"] += r["detection_separable"] != "false"
        for f in ("cases", "deaths"):
            if r[f] == "":
                obs[f"{f}_blank"] += 1
                obs[f"{f}_blank_flagged_{f}_unparsed"] += f"{f}_unparsed" in flags
            elif not re.fullmatch(r"\d+", r[f]):
                inv[f"{f}_not_integer"] += 1
        if "deaths_unparsed" in flags and r["quality"] == "clean":
            obs["clean_rows_with_deaths_unparsed"] += 1
        # A6 matrix rule: rows with a resolved state, excluding section_ambiguous.
        if r["state"] and "section_ambiguous" not in flags:
            recount[(p["pdf_sha256"], r["state"])][0 if r["section"] == "current_week" else 1] += 1
    inv["duplicate_row_id"] = sum(n - 1 for n in ids.values() if n > 1)
    obs["duplicate_pdf_page_uidraw"] = sum(n - 1 for n in keys.values() if n > 1)
    for c in cells:
        n_cur, n_late = recount.get((c["pdf_sha256"], c["jurisdiction"]), [0, 0])
        want = "current_listed" if n_cur else ("late_only" if n_late else "no_outbreak_listed")
        inv["matrix_cell_mismatch"] += (c["cell"], int(c["n_current"]), int(c["n_late"])) != (want, n_cur, n_late)
    inv["matrix_rows_for_unknown_cell"] = sum(1 for k in recount if k not in {(c["pdf_sha256"], c["jurisdiction"]) for c in cells})
    hc = Counter(h["pdf_sha256"] for h in heads)
    inv["week_header_missing_or_duplicate"] = sum(1 for s in mi if hc.get(s) != 1)
    # Same UID listed more than once (e.g. an outbreak re-listed in a later bulletin's late table). Not removed by
    # the parser, so it is counted once per listing in the matrix and in K4b. Reported, not "fixed".
    uc = Counter(C.norm_uid(r["uid"]) for r in rows if r["uid"])
    obs["uid_strings_listed_more_than_once"] = sum(1 for n in uc.values() if n > 1)
    obs["rows_beyond_first_listing_of_a_uid"] = sum(n - 1 for n in uc.values() if n > 1)
    obs["rows_total"] = len(rows)
    obs["matrix_cells"] = len(cells)
    return dict(inv), dict(obs)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--outputs", default=str(ROOT / "outputs"))
    ap.add_argument("--manifest", default=str(ROOT / "data" / "manifest.csv"))
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    inv, obs = audit(a.outputs, a.manifest)
    fails = {k: v for k, v in inv.items() if v}
    for k in sorted(inv):
        print(f"  {'FAIL' if inv[k] else 'OK  '} {k}: {inv[k]}")
    for k in sorted(obs):
        print(f"  INFO {k}: {obs[k]}")
    if a.json:
        Path(a.json).write_text(json.dumps({"invariants": inv, "observations": obs}, indent=2) + "\n")
    print(f"audit_outputs: {len(fails)} invariant(s) violated")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
