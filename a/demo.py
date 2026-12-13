"""Offline demo (A7): committed outputs/ only, no PDFs, no network, < 10 s.

    python -m a.demo --outputs outputs

Prints the headline table (from outputs/numbers.json, the same source as README), the West Bengal Nipah row and the
Kurnool interval outlier with their #page=N links, the Monday-Morning 7-1-7 Review Queue (A9: top 5 clean rows by
triage disease / fatal / start->report > 7 d or late-reported, with #page=N links and .docx paths), and the local
path of explorer/matrix.html. Before the v1.0-freeze tag the queue hides rows from the held-out bulletins listed in
ground_truth/SPLIT.md (blinding). Standard library plus the a.fill_717/a.matrix helpers (no PDF libraries).
"""
import argparse
import csv
import json
import sys
import time
from pathlib import Path

from a.fill_717 import docx_name, holdout_shas, review_queue, signals
from a.matrix import load_rows

ROOT = Path(__file__).resolve().parents[1]
NIPAH = ("West Bengal", "nipah", 2026, 3)          # state, disease substring, bulletin year, epi week
KURNOOL_UID = "AP/KUR/2025/38/1735"


def fmt(v):
    if v is None:
        return "pending"
    if isinstance(v, list):
        return "–".join(fmt(x) for x in v)
    if isinstance(v, float):
        return f"{v:g}"
    return f"{v:,}" if isinstance(v, int) else str(v)


def pct(v):
    return "pending" if v is None else f"{100 * v:.1f}%"


def headline(n):
    flagged = n["rows_total"] - n["rows_clean"]
    ci = n.get("k4_le7_ci")
    return [
        ("Bulletins parsed (IDSP weekly, 2024–26)", f"{fmt(n['n_bulletins'])} ({fmt(n['n_weeks_covered'])} epi weeks)"),
        ("Outbreak rows, each with a #page link", f"{fmt(n['rows_total'])}"),
        ("  clean (used for headline numbers)", f"{fmt(n['rows_clean'])}"),
        ("  flagged (kept, never dropped)", f"{fmt(flagged)} ({100 * flagged / n['rows_total']:.1f}%)"),
        ("Filing matrix", f"{fmt(n.get('n_jurisdictions'))} jurisdictions × {fmt(n['n_bulletins'])} bulletins"),
        ("K2 page-1 header found / consistent", f"{fmt(n['k2_header_present_pct'])}% / {fmt(n['k2_consistent_pct'])}%"),
        ("K2 header below listed (errata)", fmt(n["k2_errata_n"])),
        ("K4 start→report proxy, median (IQR) days", f"{fmt(n['k4_median'])} ({fmt(n['k4_iqr'])})"),
        ("K4 share ≤ 7 days (Wilson 95% CI)",
         f"{pct(n['k4_le7_share'])} ({pct(ci[0])}–{pct(ci[1])})" if ci else pct(n["k4_le7_share"])),
        ("K4b share of rows in the late-reported section", pct(n["k4b_late_share"])),
        ("Interval outliers (> 60 d or < 0 d), flagged", fmt(n.get("n_interval_outliers"))),
        ("K1 extraction, 15 held-out rows (ours / baseline)", f"{fmt(n['k1_ours'])} / {fmt(n['k1_baseline'])}"),
        ("7-1-7 pre-fills (human review required)", fmt(n["n_forms"])),
    ]


def find_rows(path):
    nipah = kurnool = None
    with open(path, newline="") as f:
        for r in csv.DictReader(f):
            prov = json.loads(r["provenance"])
            if r["uid"] == KURNOOL_UID:
                kurnool = (r, prov)
            elif (r["state"], prov["bulletin_year"], prov["epi_week_last"]) == (NIPAH[0], NIPAH[2], NIPAH[3]) \
                    and NIPAH[1] in r["disease_raw"].lower():
                nipah = (r, prov)
    return nipah, kurnool


def show_row(title, found, note):
    print(f"\n{title}")
    if found is None:
        print("  (row not found in outputs/outbreaks.csv)")
        return
    r, p = found
    print(f"  {r['uid']} | {r['state']} / {r['district']} | {r['disease_raw']} | cases {r['cases'] or '?'}, "
          f"deaths {r['deaths'] or '?'}")
    print(f"  start {r['date_start'] or '?'} → reported {r['date_reported'] or '?'} "
          f"(interval proxy {r['interval_days_proxy'] or '?'} d) | quality={r['quality']} "
          f"flags={','.join(json.loads(r['flags'])) or '-'}")
    print(f"  source: {p['page_anchor']}")
    print(f"  {note}")


def why(r):
    s = signals(r)
    out = ["triage disease"] * s["priority"] + [f"deaths {r['deaths']}"] * s["fatal"]
    if s["delayed"]:
        out.append("late-reported section" if r["section"] == "late_reported"
                   else f"start→report {r['interval_days_proxy']} d")
    return ", ".join(out)


def show_queue(out_dir, n=5):
    hidden = holdout_shas(ROOT / "ground_truth" / "SPLIT.md")
    q = review_queue(load_rows(out_dir / "outbreaks.csv"), n=n, exclude_shas=hidden)
    print(f"\nMonday-Morning 7-1-7 Review Queue (top {n} clean rows: triage disease / fatal / start→report > 7 d "
          "or late-reported)")
    for i, r in enumerate(q, 1):
        p = r["provenance"]
        path = out_dir / "records_717" / docx_name(r)
        print(f" {i}. {r['uid_raw']} | {r['state']} / {r['district']} | {r['disease_raw']} | "
              f"bulletin {p['bulletin_year']} Wk {p['epi_week_last']} | {why(r)}")
        print(f"    {p['page_anchor']}")
        print(f"    {path}" + ("" if path.exists() else "  (run make fetch && make forms)"))
    print(f"  Pre-fills only: detection/notification blank, human review required. Rows from the {len(hidden)} "
          "held-out bulletins are hidden until the v1.0-freeze tag.")


def main(argv=None):
    t0 = time.perf_counter()
    ap = argparse.ArgumentParser(description="SilentStates offline demo")
    ap.add_argument("--outputs", required=True)
    args = ap.parse_args(argv)
    out = Path(args.outputs)
    n = json.loads((out / "numbers.json").read_text())

    rows = headline(n)
    w = max(len(k) for k, _ in rows)
    print("SilentStates: India's IDSP weekly outbreak bulletins, parsed (offline, committed outputs only)\n")
    print(f"{'Metric':<{w}}  Value\n{'-' * w}  {'-' * 24}")
    for k, v in rows:
        print(f"{k:<{w}}  {v}")
    print("\nAn empty matrix cell means no outbreak listed in the public bulletin. The bulletin is not IHIP, "
          "and K4 is a start→report proxy, not a 7-1-7 detection interval.")

    nipah, kurnool = find_rows(out / "outbreaks.csv")
    show_row("West Bengal Nipah (bulletin Wk 3 2026)", nipah,
             "Detection and notification dates are not separable in the bulletin: human review required.")
    show_row("Interval outlier kept and flagged (excluded from headline numbers)", kurnool,
             "Listed in outputs/interval_outliers.csv.")
    show_queue(out)

    html = ROOT / "explorer" / "matrix.html"
    print(f"\nFiling matrix explorer: file://{html}" + ("" if html.exists() else "  (not built yet)"))
    print(f"demo: done in {time.perf_counter() - t0:.2f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
