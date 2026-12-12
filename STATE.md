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

### P3 — IRR labels (2026-12-13)
- `ground_truth/varun_irr.csv` committed (081aa0c, 7b2230c, a9b6859). Checked before A3: tracked and clean, 10 rows, every field filled except `n_human` (blank by the SPLIT wrap rule). Values were not printed.

### A3 — parse.py pure stages S0–S2, S4–S5 (2026-12-13)
- `a/parse.py` (no CLI yet; A4):
  - S0 `classify(text, chars, page_number)` → header/chart/table/other. Header = page 1 + `Reporting Status of States[-/]UT`. Chart = >30% non-upright chars. Table = all 7 header tokens, or ≥1 UID-prefixed token.
  - S1 `keep_upright`, `page_words`.
  - S2 `is_noise_line`, `group_lines` (3 pt top tolerance), `strip_noise` → (words, `office_line_stripped`). Strips the e-office stamp, File No./Computer No., `N | Page` + `N | Pa ge` footers, and the NCDC address block (3 lines, verified on golden PDFs).
  - S4 `parse_uid`, `anchor_uids` (split repair; `uid_raw` keeps the fragments space-separated, e.g. `AS/LAK/2025/26/11 15`), `row_bands`, `assign_columns` (bisect on x-centre).
  - S5 `repair_date`, `parse_count`, `resolve_state` (exact, then rapidfuzz `ratio` ≥ 90 on the 36-name enum from schema.json), `repair_cells` (dates from `start`/`reporting` only, never `comments`; flags de-duplicated).
- **Spec amendments (`a/PARSE_SPEC.md` S4):**
  - The UID regex year is `20\d{2}` (2023 late-reported UIDs).
  - Malformed UID-prefixed tokens are anchored as `uid=null` + `uid_unparsed` (kept, never dropped). Found by smoke-testing: golden Wk 26 2025 prints Odisha as `0R/…` (zero-R) on 6 rows, UIDs 1164–1169. Without this those rows were silently dropped and pages 26–27 classified `other`.
- Golden smoke test (dev PDFs only; col-0 approximated as x0 < 140 until S3): Wk 26 2025 gives 70 anchors, 61 `uid_split_repaired` (incl. `AS/LAK/2025/26/1115`, `AP/CHI/2025/26/1109`), 6 `uid_unparsed`. Wk 3 2026 gives 27 anchors, 6 `uid_missing_week_segment`. Wk 49 2025 / Wk 7 2026 / Wk 2 2026 give 41 / 42 / 26 anchors with no flags. Office lines were stripped on every page of all 5.
- Tests: `tests/unit/test_parse_units.py` (73).

Pass command `make test-unit`, real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/unit -q
........................................................................ [ 80%]
..................                                                       [100%]
=============================== warnings summary ===============================
<frozen importlib._bootstrap>:491
<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type SwigPyPacked has no __module__ attribute

<frozen importlib._bootstrap>:491
<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type SwigPyObject has no __module__ attribute

<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type swigvarlink has no __module__ attribute

.venv/lib/python3.15/site-packages/pymupdf/__init__.py:470
  /Users/macvxace/silentstates/.venv/lib/python3.15/site-packages/pymupdf/__init__.py:470: DeprecationWarning: 'typing.ByteString' and 'collections.abc.ByteString' are deprecated and slated for removal in Python 3.17
    ByteString = typing.ByteString

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
90 passed, 6 warnings in 1.24s
<sys>:0: DeprecationWarning: builtin type swigvarlink has no __module__ attribute
```

### A4 — parse.py S3, S6–S9 + CLI + golden suite (2026-12-13)
- `a/parse.py` (CLI `python -m a.parse --raw --manifest --out`, one process per PDF):
  - **S2:** an inline `\d{6,8}/\d{4}/O/O` + `IDSP-NCDC` token pair is stripped even when it shares a line with table text. A row gets `office_line_stripped` only when a stripped word lies inside its band; header/footer lines above the table do not count.
  - **S3:** `find_header` builds keyword-token extents around `Unique`, cut above the first UID below it. A mid-page header (late table under a current-week row) applies only below itself. `fit_model_to_rules` snaps the boundaries to the vertical cell borders. A garbled header (2026 wk33: a second "Unique ID.", no "Reporting") is renamed by position when the borders delimit 10 or 9 columns. Fallback: the spec's 1D gap clusterer, used when < 80 % of rows have a numeric Cases cell, and kept only if it raises that share.
  - **S4, ruled row bands:** 2024 and some 2026 tables centre cell text vertically, so text sits above the UID. Bands use thin (≤ 2 pt) horizontal rules crossing ≥ 80 % of the column centres. Cell-shading rects are a line tall and excluded: in banded tables their edges line up like a rule (found on Wk 49 2025 p12). Without rules, bands fall back to UID top − 2 pt.
  - **S4, page breaks:** a row's text that continues on the next page is appended to it, including `other`-classified pages such as Wk 3 2026 p14 (Nipah comments). It is accepted only if the continued text starts within 6 pt under a table rule, so a trailing "COVID-19 STATUS" page is not appended.
  - **S5:**
    - `J&K`/`A&N`/`A & N Islands`/`D&NH`/`DNH & DD`/`Orissa` alias map. Exact matching is insensitive to case, spacing and `&`.
    - **2-digit years** (`03-01-24`): 2024 Date of Reporting uses them. The A3 test case `21.10.25` (expected unparsed) became `21.10.23` (outside the window). The Comments column is still never read.
    - Char-wrapped words are re-joined (`Malappura`+`m`).
    - The late table has no Reporting column, so `date_reported` is null with no flag.
  - **S6:**
    - The late heading is matched by text (≤ 12 words). The 2024–25 wording `OUTBREAKS OF PREVIOUS WEEKS REPORTED LATE` spans only 40–59 % of the page, so the spec's > 50 % width rule missed it. The current-week heading keeps the width rule.
    - `FOLLOW UP DISEASE OUTBREAKS OF PREVIOUS WEEKS` (2024) rows are emitted as `late_reported` + `section_ambiguous` (flagged, kept).
    - A row before any heading becomes `current_week` + `section_ambiguous`.
  - **S7:** `resolve_week`: the manifest cover range is authoritative (ISO week of the index label as fallback). `combined_bulletin` iff first ≠ last.
  - **S8:** `extract_header`, variants `States/UT's`, `States-UT's`, `other`, `absent`.
  - **S9:**
    - `emit_row`: interval, `interval_negative`/`interval_gt_60d`, `quality` from the schema BLOCKING set, `page_anchor`, `row_id = sha256(pdf_sha256+page+uid_raw)[:16]`.
    - `week_header_row`: listed counts use every row with a resolved state.
- `tests/unit/test_parse_a4.py` (59 new), `tests/golden/test_golden_pages.py` (32), `tests/golden/README.md`. Spec amendments are logged inline in `a/PARSE_SPEC.md` (marked "A4").
- Golden checks:
  - **All 6 PDFs:** schema-valid; rows = UID-prefixed tokens in the PDF text layer; no stamp/footer/COVID text in cells.
  - **Wk 49 2025:** wk 49/49, not combined; Raichur `05/12/2 025` → 2025-12-05.
  - **Wk 7 2026:** every UID week segment is `7`, so it is not combined (the A3 open risk is closed).
  - **Wk 26 2025:** `…/11 15` and `…/110 9` are repaired; the 6 `0R/` rows are kept and flagged; the mid-page late header is detected.
  - **Wk 2 2026:** serials 30–55 complete.
  - **Wk 3 2026:** `AP/PAP` → Arunachal Pradesh. Nipah: 2/1, 2026-01-13 → 2026-01-14, comments complete from p14. Header 13/1.
  - **Kurnool:** `AP/KUR/2025/38/1735` p3, 203 d, `interval_gt_60d`, flagged.
- Source quirks found (kept as printed): Kurnool Wk 38 2025 prints serial 1763 twice (1764 absent). Wk 2 2026 `KL/KOZ/2026/2/43` Cases = `1 (Clade I)` → `cases_unparsed`.

Pass command `make test-golden && make test-unit`, real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/golden -q
................................                                         [100%]
32 passed in 21.94s
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/unit -q
........................................................................ [ 48%]
........................................................................ [ 96%]
.....                                                                    [100%]
=============================== warnings summary ===============================
<frozen importlib._bootstrap>:491
<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type SwigPyPacked has no __module__ attribute

<frozen importlib._bootstrap>:491
<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type SwigPyObject has no __module__ attribute

<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type swigvarlink has no __module__ attribute

.venv/lib/python3.15/site-packages/pymupdf/__init__.py:470
  /Users/macvxace/silentstates/.venv/lib/python3.15/site-packages/pymupdf/__init__.py:470: DeprecationWarning: 'typing.ByteString' and 'collections.abc.ByteString' are deprecated and slated for removal in Python 3.17
    ByteString = typing.ByteString

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
149 passed, 6 warnings in 1.27s
<sys>:0: DeprecationWarning: builtin type swigvarlink has no __module__ attribute
```

## Next
- **A4** (60m): `a/parse.py` S3 (column model), S6–S9 + CLI, `tests/golden/` → `make test-golden` 5/5 + Kurnool flagged. First, `/clear`.
- Lane B: label the same 10 IRR pages blind → `zainab_irr.csv` (same columns); 15 held-out → `k1_rows.csv`.

## Open risks
- ~~`schema.json` / `eval/PREREG.md` untracked~~: resolved, both committed in P3.
- ~~P0, schema vs corpus (Drive-hosted bulletins)~~: resolved by P3 decision 1 (schema patterns widened before first commit; all 145 bulletins kept).
- Combined bulletins: Wk 49 2025 is resolved as a leftover-heading edge case (P3 decision 2). Wk 7 2026 is still unconfirmed: hand-check its UID week segments in A4. `demo/SCRIPT.md` 0:12 is pending Lane B.
- `errata.csv` and `interval_outliers.csv` have no schema def mapping yet, so check-schema SKIPs them. Decide in A6.
- `0R/…` UID typo (Wk 26 2025, 6 Odisha rows) is currently `uid_unparsed` → `flagged`, so those rows are out of headline numbers. Auto-repairing `0R`→`OR` would need a new flag value (schema enum change). That decision needs both lanes. State still comes from the State column, so the matrix can count them if A6 uses all rows.
- S2 strips whole lines only. If an e-office stamp shares a y-band with table cells, the line won't match. Check golden Wk 2 2026 in A4.
- `resolve_state` has only exact + ratio ≥ 90. Variants like `Jammu & Kashmir`, `J&K`, `Dadra…` may come out `state_unresolved`. Measure the rate in A5 before adding aliases.
- S0 `table` needs all 7 header tokens or a UID-prefixed token. A header-only continuation page is fine (it has UIDs). Confirm there are no false `other` pages in A4.
