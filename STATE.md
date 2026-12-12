# STATE.md — SilentStates relay state

**Schema version:** 1.2.1 (`schema.json`, frozen; additive optional fields only)

## Done
### A1 — Infrastructure & schema validator (2026-12-13)
- `a/__init__.py`
- `tools/offline_guard/sitecustomize.py`: when `SILENTSTATES_OFFLINE=1`, `socket.connect`/`connect_ex` raise `OfflineGuardError`. It first runs any `sitecustomize.py` it shadows (Homebrew Python ships one), so brewed interpreters keep their paths.
- `scripts/check_schema.py`: maps artifacts to schema defs by file stem (`outbreaks`→`outbreak`, `week_headers`→`week_header`, `filing_matrix`→`filing_cell`, `records_717`→`form_717`). Other artifacts are listed as SKIP. An empty or missing `outputs/` exits 0.
  - **CSV contract for A5/A6/A9:** an empty cell = null where the field allows null. Nested fields (`provenance`, `flags`, `early_response_actions`) are JSON-encoded cells. Integers and booleans are written as plain JSON literals (`12`, `false`).
- Tests: `tests/unit/test_offline_guard.py` (3), `tests/unit/test_check_schema.py` (5).

Pass command `make check-schema && make test-unit`, real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_schema.py --schema schema.json --outputs outputs
check-schema: schema v1.2.1 OK; outputs/ has no artifacts; 0 errors
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/unit -q
........                                                                 [100%]
8 passed in 1.20s
```

### A2 — Corpus fetcher & manifest (2026-12-13)
- `a/fetch.py`. If `data/manifest.csv` exists it is the **frozen corpus**: only the files it lists are fetched (cached files are skipped), and `--verify` fails on any sha256 mismatch without rewriting the manifest. If there is no manifest, or `--refresh` is given, it scrapes the IDSP index; existing rows are never changed. Politeness: 1.5 s between downloads, 3 retries with backoff, 60 s timeout. Downloads go to a `.part` file, then rename.
- The year comes from the index table's YEAR row, never from link titles (the 2026 "4th" link's title says "4th week of 2025").
- **Week metadata:** taken from the cover-page date range, e.g. `(1st December 2025 to 7th December 2025)`. IDSP weeks run Mon–Sun and match ISO weeks, so `epi_week_first`/`epi_week_last` are the ISO weeks of the range, and a two-week range would produce first < last. If no range parses, the week falls back to the index label and `week_source=index_label`.
- Manifest columns: `bulletin_year, epi_week_first, epi_week_last, week_source, index_year, index_week, cover_range, host (idsp|gdrive), url, file, sha256, bytes, pages`.
- Template: `717_assessment_tool_v2.docx` from `https://717alliance.org/wp-content/uploads/2024/03/717_Assessment-Tool.docx`. It is validated as a zip containing the "7-1-7 Assessment Tool" title and a footer `v.2 12/2024`. Any failure only prints a WARNING. sha256 `65a874478fbc17b026e4bdf157346436a36dda8d620a66a1e74d011f3ad7221d`. It is gitignored (licence unverified).
- Tests: `tests/unit/test_fetch.py` (6): index parsing, ordinal labels, cover range, single/combined/year-boundary weeks, Drive ids.

Corpus: 145 bulletins = 2024: 52 (1 IDSP-hosted + 51 Google Drive), 2025: 52 (39 IDSP + 13 Drive, wk1–13), 2026: 41 (IDSP, wk1–41). 139 weeks come from the cover range. 6 fall back to the index label because of typos in the source: 2024 wk16 "21sth April", wk32–35 "August July 2024", and 2026 wk22, whose range text is split across lines. In each case the index label matches the PDF's own "reported in the Nth week" heading. No cover/index disagreements. No duplicate content. **No combined bulletins found** (see risks).

First run `make fetch` (fresh download), real stdout:
```
python3 -m a.fetch --manifest data/manifest.csv --out data/raw --verify
index: 145 links for 2024-2026
  ... 25/145
  ... 50/145
  ... 75/145
  ... 100/145
  ... 125/145
pdfs: 145 ok (0 cached), 0 failed, 0 sha256 mismatches
template: data/raw/717_assessment_tool_v2.docx OK (v.2) sha256=65a874478fbc17b026e4bdf157346436a36dda8d620a66a1e74d011f3ad7221d bytes=101153
manifest: data/manifest.csv (145 rows)
```
Pass command `make fetch && [ $(wc -l < data/manifest.csv) -ge 140 ] && ls data/raw/717_assessment_tool_v2.docx && wc -l data/manifest.csv` (second run: manifest-pinned, sha-verified), real stdout:
```
python3 -m a.fetch --manifest data/manifest.csv --out data/raw --verify
  ... 25/145
  ... 50/145
  ... 75/145
  ... 100/145
  ... 125/145
pdfs: 145 ok (145 cached), 0 failed, 0 sha256 mismatches
template: data/raw/717_assessment_tool_v2.docx OK (v.2) sha256=65a874478fbc17b026e4bdf157346436a36dda8d620a66a1e74d011f3ad7221d bytes=101153
manifest: data/manifest.csv (145 rows)
data/raw/717_assessment_tool_v2.docx
     146 data/manifest.csv
```
`make test-unit`: `14 passed, 6 warnings in 1.21s` (the warnings are pymupdf/SWIG DeprecationWarnings).

### P3 — locked decisions (2026-12-13, applied before the split draw)
1. **Keep all 145 bulletins.** `schema.json` was amended before its first commit: `provenance.pdf_url` now matches `^https://(idsp\.mohfw\.gov\.in|drive\.google\.com)/` and `provenance.page_anchor` matches `^https://(idsp\.mohfw\.gov\.in/.+\.pdf|drive\.google\.com/.+)#page=\d+$`. These are the exact links on the official IDSP index. The version stays `1.2.1` because `scripts/check_schema.py` pins it, and the amendment is logged in `schema.json` `changelog`. The change only widens the two patterns. All 145 manifest URLs pass both patterns (checked), and a non-IDSP/Drive host is still rejected.
2. **Wk 49 2025 is not a combined bulletin.** `a/PARSE_SPEC.md` S7 + golden page 1 now describe it as a cover-vs-page-2 leftover-heading edge case. The cover range is authoritative, and `combined_bulletin` is set only for a multi-week cover range. Golden page 2 (Wk 7 2026) is relabelled as a single-week cover range, pending the A4 UID-week check. `epi_week_first`/`epi_week_last` stay in the schema.
   - **→ Lane B (Zainab):** update the `demo/SCRIPT.md` 0:12 line ("IDSP index → combined Wk 6–7 PDF" / "Two weeks glued into one file") and pre-open tab 3. No combined bulletin is confirmed in the corpus. Suggested: point at the Wk 49 2025 PDF's page-2 leftover "48th week" heading, or drop the "glued" clause. Lane A does not edit `demo/`.

### P3 — split + IRR template (2026-12-13; hand-labelling pending)
- Commits: `schema.json` (cb9591c), `eval/PREREG.md` (7f5653b), decisions + PARSE_SPEC (6eebbfe), split (6edd631), blank `ground_truth/varun_irr.csv`.
- `scripts/draw_split.py` (`SEED = 20261212`): it reads `data/manifest.csv`, checks each PDF's sha256, and counts UID-prefix matches per page with pymupdf. It never prints or saves extracted text. It excludes the 5 golden PDFs and Kurnool Wk 38 2025 (`805895871763230500.pdf`, whole bulletin, because its page is unverified). The draw is uniform over row positions, with 25 distinct bulletins so no held-out page shares a PDF with an IRR page. Re-running it never overwrites SPLIT.md: it reproduces the draw and compares. Tests: `tests/unit/test_draw_split.py` (3).
- `ground_truth/varun_irr.csv`: 10 IRR coordinates + local filenames. Columns are K1 (8) + K3 (7 ERA, `1` = evidenced_in_text, `0` = not_evidenced) + `n_human` (fill it only if the page has fewer than k UID rows; SPLIT.md wrap rule). Dates in ISO `YYYY-MM-DD`.

Draw run (`SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/draw_split.py`), real stdout:
```
frame: 139 bulletins, 2802 table pages, 6743 row positions; excluded 6
draw: 10 irr + 15 holdout, sha256=088a0a743a37f5a9a6900d83f5c0804a33b0e77fd5918c7c0ea87db9594090ac
wrote ground_truth/SPLIT.md
```
Re-run: `ground_truth/SPLIT.md exists; not overwritten; reproduced draw is IDENTICAL`.
`make check-schema`: `check-schema: schema v1.2.1 OK; outputs/ has no artifacts; 0 errors`. `make test-unit`: `17 passed, 6 warnings in 1.09s`.
`git log --oneline -- a/parse.py`: (empty); `a/parse.py` does not exist.

## Next
- **STOP: Varun hand-labels `ground_truth/varun_irr.csv`** (10 rows) directly from the PDFs, then commits it ("P3: Varun IRR labels"). The 15 `holdout` pages in SPLIT.md stay unopened by Lane A.
- Then A3. `a/parse.py` must not exist before the labelled `varun_irr.csv` is committed.
- Lane B: label the same 10 blind → `zainab_irr.csv` (same columns); 15 held-out → `k1_rows.csv`.

## Open risks
- `schema.json` and `eval/PREREG.md` are untracked and get committed in P3. Until then, `make check-schema` fails on a fresh clone because `schema.json` is missing.
- ~~P0, schema vs corpus (Drive-hosted bulletins)~~: resolved by P3 decision 1 (schema patterns widened before first commit; all 145 bulletins kept).
- Combined bulletins: Wk 49 2025 is resolved as a leftover-heading edge case (P3 decision 2). Wk 7 2026 is still unconfirmed: hand-check its UID week segments in A4. `demo/SCRIPT.md` 0:12 is pending Lane B.
- `errata.csv` and `interval_outliers.csv` have no schema def mapping yet, so check-schema SKIPs them. Decide in A6.
