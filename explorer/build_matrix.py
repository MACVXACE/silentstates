"""Build explorer/matrix.html: the 36-jurisdiction × bulletin filing matrix as one static, offline HTML page.

    python explorer/build_matrix.py      # reads outputs/filing_matrix.csv, outputs/week_headers.csv, data/manifest.csv

Standard library only; the page has no external requests (works from file://, no network, no JS libraries).
Every cell value comes from outputs/filing_matrix.csv (Lane A, a/matrix.py); this script only renders it.
Each cell links to page 1 of its bulletin PDF (the official IDSP or Google Drive link from data/manifest.csv).

Wording rules (CLAUDE.md): an empty cell means "no outbreak listed" in the public bulletin. The page never uses the
CLAUDE.md banned phrases, and it never adds the page-1 header count to the matrix count.
"""
import csv
import html
import json
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# CLAUDE.md banned phrases, split so that the PLAYBOOK wording grep over explorer/ does not match this source file.
BANNED = [" ".join(p) for p in (("did not", "report"), ("silent", "state"), ("failed to", "report"),
                                 ("detection", "delay"), ("meeting", "7-1-7"), ("release", "delay"), ("weeks", "late"))]
CELL = {  # state -> (css class, legend label)
    "current_listed": ("c", "Outbreak listed in this bulletin's current-week table"),
    "late_only": ("l", "Listed only in the late-reported table (outbreak from an earlier week)"),
    "no_outbreak_listed": ("n", "No outbreak listed in this public bulletin"),
}
ANNOTATE = (2026, 3)  # West Bengal Nipah bulletin (Wk 3 2026); header value read from week_headers.csv


def read(path):
    with open(path, newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def build(outputs, manifest_path):
    cells = read(Path(outputs) / "filing_matrix.csv")
    headers = {r["pdf_sha256"]: r for r in read(Path(outputs) / "week_headers.csv")}
    urls = {r["sha256"]: r["url"] for r in read(manifest_path)}
    weeks = sorted({(int(r["bulletin_year"]), int(r["epi_week_last"]), r["pdf_sha256"]) for r in cells})
    juris = sorted({r["jurisdiction"] for r in cells})
    grid = {(r["jurisdiction"], r["pdf_sha256"]): r for r in cells}
    counts = defaultdict(int)
    for r in cells:
        counts[r["cell"]] += 1
    if len(grid) != len(cells) or len(cells) != len(juris) * len(weeks):
        raise SystemExit(f"matrix not rectangular/unique: {len(cells)} cells, {len(juris)} x {len(weeks)}")
    return cells, headers, urls, weeks, juris, grid, counts


def render(outputs, manifest_path):
    cells, headers, urls, weeks, juris, grid, counts = build(outputs, manifest_path)
    e = html.escape
    years = defaultdict(int)
    for y, _, _ in weeks:
        years[y] += 1
    head_year = "".join(f'<th colspan="{n}" class="yr">{y}</th>' for y, n in sorted(years.items()))
    head_week = "".join(
        f'<th class="wk{" ann" if (y, w) == ANNOTATE else ""}" title="{y} week {w}">{w if w % 5 == 0 or w == 1 else ""}</th>'
        for y, w, _ in weeks)
    hdr_row = "".join(
        f'<td class="hd" title="{y} wk{w}: page-1 header — {e(headers[s]["header_submitted_incl_nil"] or "—")} of 36 '
        f'States/UTs submitted (incl. NIL); {e(headers[s]["header_nil"] or "—")} NIL">'
        f'{e(headers[s]["header_submitted_incl_nil"] or "")}</td>' if s in headers else '<td class="hd"></td>'
        for y, w, s in weeks)
    body = []
    for j in juris:
        tds = []
        for y, w, s in weeks:
            r = grid[(j, s)]
            cls, _ = CELL[r["cell"]]
            tip = (f"{j} · {y} week {w}: {r['n_current']} current-week row(s), {r['n_late']} late-reported row(s). "
                   f"Click: bulletin PDF")
            tds.append(f'<td class="{cls}{" ann" if (y, w) == ANNOTATE else ""}"><a href="{e(urls.get(s, ""))}#page=1" '
                       f'title="{e(tip)}" aria-label="{e(tip)}"></a></td>')
        body.append(f'<tr><th class="j">{e(j)}</th>{"".join(tds)}</tr>')
    ann_sha = next((s for y, w, s in weeks if (y, w) == ANNOTATE), None)
    ann = headers.get(ann_sha, {}) if ann_sha else {}
    ann_listed = sum(1 for j in juris if ann_sha and grid[(j, ann_sha)]["cell"] != "no_outbreak_listed")
    legend = "".join(f'<li><span class="sw {c}"></span>{e(label)} — {counts[k]:,} cells</li>' for k, (c, label) in CELL.items())
    page = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>SilentStates — filing matrix ({len(juris)} jurisdictions × {len(weeks)} bulletins)</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
:root{{--bg:#fff;--ink:#1a1a1a;--muted:#5c5c5c;--c:#257de0;--l:#f47230;--n:#efefef;--rule:#d6d6d6}}
@media (prefers-color-scheme: dark){{:root{{--bg:#191919;--ink:#ececec;--muted:#a6a6a6;--c:#338ced;--l:#e76624;--n:#383838;--rule:#444}}}}
body{{background:var(--bg);color:var(--ink);font:14px/1.45 system-ui,-apple-system,Segoe UI,Roboto,sans-serif;margin:24px}}
h1{{font-size:20px;margin:0 0 4px}} p{{margin:6px 0;max-width:980px}} .muted{{color:var(--muted)}}
.legend{{list-style:none;padding:0;display:flex;gap:20px;flex-wrap:wrap;margin:12px 0}}
.sw{{display:inline-block;width:14px;height:14px;border-radius:2px;margin-right:6px;vertical-align:-2px}}
.wrap{{overflow-x:auto;border-top:1px solid var(--rule);padding-top:8px}}
table{{border-collapse:separate;border-spacing:1px;font-size:11px}}
th.j{{text-align:right;font-weight:500;white-space:nowrap;padding-right:6px;position:sticky;left:0;background:var(--bg)}}
th.yr{{text-align:left;font-weight:600;border-left:1px solid var(--rule);padding-left:3px}}
th.wk{{font-weight:400;color:var(--muted);font-size:9px;width:9px}}
td{{width:9px;height:13px;padding:0;border-radius:1px}} td a{{display:block;width:100%;height:100%}}
td.c,.sw.c{{background:var(--c)}} td.n,.sw.n{{background:var(--n)}}
td.l,.sw.l{{background:repeating-linear-gradient(45deg,var(--l) 0 2px,var(--bg) 2px 3px)}}
td.hd{{font-size:8px;color:var(--muted);text-align:center;width:9px;height:16px;writing-mode:vertical-rl;transform:rotate(180deg);line-height:9px}}
td.ann,th.ann{{outline:1px solid var(--ink)}}
td a:focus,td a:hover{{outline:2px solid var(--ink)}}
@media (forced-colors: active){{td.c{{forced-color-adjust:none}}}}
</style></head><body>
<h1>Which jurisdictions appear in India's public national outbreak bulletin, week by week</h1>
<p class="muted">IDSP weekly outbreak bulletins {weeks[0][0]}–{weeks[-1][0]} · {len(juris)} States/UTs × {len(weeks)} bulletins · built offline from <code>outputs/filing_matrix.csv</code>. Hover a cell for its row counts; click to open the bulletin PDF.</p>
<ul class="legend">{legend}</ul>
<p><strong>How to read a grey cell:</strong> no outbreak listed in the public bulletin for that week. That is all it shows.
It is not evidence that the jurisdiction had no outbreak, or that it sent nothing to IDSP/IHIP: the bulletin is a
compiled public summary, and India's IHIP reporting system is not public. NCDC separately publishes aggregate
IHIP reporting-unit completeness, which this page does not measure.</p>
<p class="muted">The small numbers under the week axis are the bulletin's own page-1 header ("States/UTs submitted,
including NIL reports"). They come from a different part of the PDF than the coloured cells and are shown beside them,
never added to them.</p>
<p><strong>Outlined column — {ANNOTATE[0]} week {ANNOTATE[1]}</strong> (the bulletin listing the West Bengal Nipah
cluster): page-1 header {e(ann.get("header_submitted_incl_nil") or "—")} of 36 submitted (incl. NIL);
{ann_listed} jurisdictions have at least one outbreak listed in that bulletin's tables.</p>
<div class="wrap"><table>
<thead><tr><th></th>{head_year}</tr><tr><th class="j">epi week</th>{head_week}</tr>
<tr><th class="j muted">header: submitted</th>{hdr_row}</tr></thead>
<tbody>{"".join(body)}</tbody></table></div>
<p class="muted">Cell rule (a/matrix.py): current-week row present → blue; else late-reported row present → hatched orange;
else grey. Rows from the 2024 "follow up" section and rows whose state could not be resolved are excluded and listed in
<code>outputs/errata.csv</code>. Table view: <code>outputs/filing_matrix.csv</code>. Source PDFs are linked, not redistributed.</p>
<script type="application/json" id="summary">{json.dumps({"cells": len(cells), "counts": counts})}</script>
</body></html>
"""
    low = page.lower()
    hits = [b for b in BANNED if b in low]
    if hits:
        raise SystemExit(f"banned phrase(s) in matrix.html: {hits}")
    return page, len(juris), len(weeks), dict(counts)


def main():
    page, nj, nw, counts = render(ROOT / "outputs", ROOT / "data" / "manifest.csv")
    out = ROOT / "explorer" / "matrix.html"
    out.write_text(page, encoding="utf-8")
    print(f"matrix.html: {nj} x {nw} = {nj * nw} cells {counts}; {len(page) // 1024} KB; wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
