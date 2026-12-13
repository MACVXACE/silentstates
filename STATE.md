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

### A5 — full 145-bulletin parse + schema validation (2026-12-13)
- Outputs committed: `outputs/outbreaks.csv` (7006 rows, 7.9 MB) and `outputs/week_headers.csv` (145 rows). `make verify-offline` needs them on a fresh clone. They contain rows from held-out PDFs (pipeline output). Lane A never printed those rows: every row-level inspection in A5 excluded the 15 holdout bulletins (whole PDFs), and only counts were looked at.
- **Headline numbers:** rows_total **7006**, rows_clean **6902**, flagged **104 (1.5 %)**, current_week 6236 / late_reported 770, headers extracted **145/145 (100 %)**, all `consistent`. Runtime about 2 min on 4+ cores.
- **No-drop check** (scratch script, not committed): per bulletin, parsed rows = UID-prefixed tokens in pdfplumber's text layer. Result: **7006 = 7006, 0 of 145 bulletins mismatched**.
- **Aggregate cell checks:** 0 empty district/disease/status/action_text/date_start_raw. 0 districts containing digits. 0 late rows with a date_reported. 0 current rows missing date_reported without `date_unparsed`. 34 of 36 jurisdictions appear.
- **Corpus-driven fixes found in A5** (all with unit tests):
  - Late heading. The 2024–25 wording `OUTBREAKS OF PREVIOUS WEEKS REPORTED LATE` spans < 50 % of the page and was missed in 58 bulletins. late_reported went from 437 to 770, and the late section is now found in 140/145 bulletins. The other 5 have no late heading in their text.
  - 2026 wk33's garbled header is repaired from the cell borders (`headers_repaired_by_borders=1`).
  - 2025 wk21's wrapped `Death`+`s` label: the borders supply the missing column (`deaths_unparsed` went from 37 to 0).
  - `D&N Haveli` and `The Dadra And … Diu` aliases.
  - d/m/yyyy dates (2026 wk33/36).
  - A row split mid-row by a page break now continues even when its first line is full-width.
  - Malformed UIDs (`KL/K0T/…`, `MP/RAI2025/…`, `MH/NAS/20265/…`) now anchor as `uid_unparsed` instead of merging into the row above.
- **Remaining flags:**
  - `date_unparsed` 37: **35 are in one held-out bulletin (2026 wk41), not inspected by rule.** 1 is in another holdout bulletin, and 1 is the merged row below.
  - `interval_negative` 25 and `interval_gt_60d` 15: spot-checked non-holdout rows. They are source values, e.g. 1-day start-after-report and dd/mm transpositions such as `23-01-2024` → `24-11-2024`. Kept and flagged.
  - `uid_unparsed` 19: source typos.
  - `cases_unparsed` 3: Mpox `1 (Clade I)` in the Cases column.
  - `section_ambiguous` 4: follow-up rows, 2024.
  - `state_unresolved` 2: one is the merged row below; one is in a holdout bulletin, not inspected.

Pass command `make parse && make check-schema`, real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m a.parse --raw data/raw --manifest data/manifest.csv --out outputs
parse: 145 bulletins, 3314 pages (table 2957, chart 0, other 212, header 145)
rows_total=7006 rows_clean=6902 rows_flagged=104 pct_flagged=1.5%
sections: current_week=6236, late_reported=770
flags: date_split_repaired=2107, office_line_stripped=707, date_format_slash=236, uid_split_repaired=234, date_unparsed=37, interval_negative=25, uid_unparsed=19, interval_gt_60d=15, uid_missing_week_segment=10, section_ambiguous=4, cases_unparsed=3, state_unresolved=2
headers: present 145/145 (100.0%); consistency consistent=145
layout: headers=288, headers_repaired_by_borders=1, headers_rejected=0, pages_ruled=2956, pages_unruled=0, pages_refit=0, pages_refit_rejected=3, pages_without_column_model=0, continuations=721, late_heading_found=140, rows_late_without_reporting_col=770
wrote outputs/outbreaks.csv (7006 rows), outputs/week_headers.csv (145 rows); duplicate row_ids=0
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_schema.py --schema schema.json --outputs outputs
  OK   outbreaks.csv: 7006 rows vs #/$defs/outbreak, 0 errors
  OK   week_headers.csv: 145 rows vs #/$defs/week_header, 0 errors
check-schema: 0 errors
```

### A6 — filing matrix, errata, interval outliers (2026-12-13)
- `a/matrix.py` (`make matrix`; the target depends on `parse`, and the re-parse left `outputs/outbreaks.csv` byte-identical).
  - **filing_matrix.csv:** 36 × 145 = 5220 cells. Cell logic: `current_listed` if ≥ 1 current-week row, else `late_only` if ≥ 1 late row, else `no_outbreak_listed`.
    - Counted rows: every row with a resolved state, clean or flagged. A date/interval flag doesn't change which jurisdiction the bulletin lists.
    - Excluded: rows flagged `section_ambiguous`. That is the 4 rows from the 2024 "FOLLOW UP … PREVIOUS WEEKS" section (locked decision); a row before any heading would also be excluded, and there are none. Also excluded: the 2 `state_unresolved` rows.
    - Reconciles: Σn_current 6234 + Σn_late 766 + 4 follow-up + 2 unresolved = 7006 rows.
  - **errata.csv** has columns `kind, reason, bulletin_year, epi_week_*, pdf_sha256, page_anchor, row_id, uid_raw, state, detail`. Kinds: `header_below_listed`, `header_missing`, `header_nil_exceeds_submitted` (page_anchor `#page=1`) and `follow_up_excluded`, `section_unknown_excluded`, `state_unresolved_excluded` (row page_anchor). Current content: 4 follow-up + 2 state-unresolved; 0 header kinds, since all 145 headers are consistent.
  - **interval_outliers.csv:** 40 rows (15 `interval_gt_60d`, 25 `interval_negative`), including Kurnool `AP/KUR/2025/38/1735`.
  - **Schema decision:** errata/interval_outliers stay unmapped in `scripts/check_schema.py` (SKIP), so schema.json stays untouched.
- `tests/unit/test_matrix.py` (9): 36 × bulletins + schema-valid cells, cell logic, follow-up exclusion, flagged rows still counted, errata (follow-up reason + anchor, header kinds, unresolved state, banned-phrase check), outliers.

Pass command `make matrix && make check-schema && test -s outputs/interval_outliers.csv && make test-unit`, real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m a.parse --raw data/raw --manifest data/manifest.csv --out outputs
parse: 145 bulletins, 3314 pages (table 2957, chart 0, other 212, header 145)
rows_total=7006 rows_clean=6902 rows_flagged=104 pct_flagged=1.5%
sections: current_week=6236, late_reported=770
flags: date_split_repaired=2107, office_line_stripped=707, date_format_slash=236, uid_split_repaired=234, date_unparsed=37, interval_negative=25, uid_unparsed=19, interval_gt_60d=15, uid_missing_week_segment=10, section_ambiguous=4, cases_unparsed=3, state_unresolved=2
headers: present 145/145 (100.0%); consistency consistent=145
layout: headers=288, headers_repaired_by_borders=1, headers_rejected=0, pages_ruled=2956, pages_unruled=0, pages_refit=0, pages_refit_rejected=3, pages_without_column_model=0, continuations=721, late_heading_found=140, rows_late_without_reporting_col=770
wrote outputs/outbreaks.csv (7006 rows), outputs/week_headers.csv (145 rows); duplicate row_ids=0
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m a.matrix --in outputs --out outputs
filing_matrix: 36 jurisdictions x 145 bulletins = 5220 cells (current_listed=2228, late_only=155, no_outbreak_listed=2837)
errata: 6 entries (follow_up_excluded=4, state_unresolved_excluded=2)
interval_outliers: 40 rows (interval_gt_60d=15, interval_negative=25)
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_schema.py --schema schema.json --outputs outputs
  SKIP errata.csv: no schema definition mapped
  OK   filing_matrix.csv: 5220 rows vs #/$defs/filing_cell, 0 errors
  SKIP interval_outliers.csv: no schema definition mapped
  OK   outbreaks.csv: 7006 rows vs #/$defs/outbreak, 0 errors
  OK   week_headers.csv: 145 rows vs #/$defs/week_header, 0 errors
check-schema: 0 errors
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/unit -q
........................................................................ [ 41%]
........................................................................ [ 82%]
..............................                                           [100%]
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
174 passed, 6 warnings in 1.29s
<sys>:0: DeprecationWarning: builtin type swigvarlink has no __module__ attribute
```

### A7 — offline demo, check_numbers, corpus numbers.json (2026-12-13)
- `a/numbers.py` (`make numbers`, a new Makefile target that also runs in `all`) computes the Lane A keys from the committed `outputs/` and **merges** them into `outputs/numbers.json`. Other keys are kept, so Lane B's `make eval` merge is safe. The required PREREG §4 keys not computed yet are stubbed `null`: n_forms, k1_*, k3_*, freeze_commit.
  - **Values:** rows_total 7006, rows_clean 6902, n_bulletins 145, n_weeks_covered 145 (no combined bulletins), k2_header_present_pct 100.0, k2_consistent_pct 100.0, k2_errata_n 0.
  - **K4** (clean ∩ current_week ∩ both dates, n = 6138; excluded: flagged 104, late 764, missing date 0): median 1, IQR [0, 2], ≤ 7 d share 0.9814, Wilson CI [0.9777, 0.9845].
  - **Sensitivity incl. flagged** (n = 6199): ≤ 7 d share 0.9792.
  - k4b_late_share 0.1094, wk3_2026_header_submitted 13.
  - **Extra keys:** n_jurisdictions 36, n_filing_cells 5220, n_interval_outliers 40, kurnool_interval_days 203, k4_n, k4_excluded, k4_sensitivity_incl_flagged.
  - **Decision (K4b):** the 4 follow-up rows are left out of numerator and denominator, consistent with the locked A6 matrix decision: 766/7002 = 0.1094. The literal PREREG "all rows" reading is 770/7006 = 0.1099. Both round to 10.9 %.
- `scripts/check_numbers.py` (`make check-numbers`):
  - A `{{key}}` not in numbers.json is an ERROR. A null key is PENDING, which is an error unless `--allow-pending`.
  - A missing doc gets a SKIP line, exit 0.
  - Literal numbers outside placeholders, code spans, URLs, timestamps, years and "7-1-7" that are not a numbers.json value are listed as REVIEW, not as errors. Sourced external facts (774, 78.31 %, …) are Lane B's to cite.
- `a/demo.py` (`make demo-offline`): standard library only, reads numbers.json + outbreaks.csv. It prints the headline table (K1/forms show "pending"), the WB Nipah row `WB/PAR/2026/3/76` (#page=13) and Kurnool `AP/KUR/2025/38/1735` (#page=3, 203 d, flagged), and the `explorer/matrix.html` path ("not built yet"). Runs in 0.27 s.
- Tests: `test_numbers.py` (9), `test_check_numbers.py` (7), `test_demo.py` (2). The A6 fixture `row()` is now a complete schema row. Unit total: 193.

Pass command `time make demo-offline && make check-schema`, real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=10, check=True)' python3 -m a.demo --outputs outputs
SilentStates: India's IDSP weekly outbreak bulletins, parsed (offline, committed outputs only)

Metric                                             Value
-------------------------------------------------  ------------------------
Bulletins parsed (IDSP weekly, 2024–26)            145 (145 epi weeks)
Outbreak rows, each with a #page link              7,006
  clean (used for headline numbers)                6,902
  flagged (kept, never dropped)                    104 (1.5%)
Filing matrix                                      36 jurisdictions × 145 bulletins
K2 page-1 header found / consistent                100% / 100%
K2 header below listed (errata)                    0
K4 start→report proxy, median (IQR) days           1 (0–2)
K4 share ≤ 7 days (Wilson 95% CI)                  98.1% (97.8%–98.5%)
K4b share of rows in the late-reported section     10.9%
Interval outliers (> 60 d or < 0 d), flagged       40
K1 extraction, 15 held-out rows (ours / baseline)  pending / pending
7-1-7 pre-fills (human review required)            pending

An empty matrix cell means no outbreak listed in the public bulletin. The bulletin is not IHIP, and K4 is a start→report proxy, not a 7-1-7 detection interval.

West Bengal Nipah (bulletin Wk 3 2026)
  WB/PAR/2026/3/76 | West Bengal / 24 Paraganas North | Nipah Virus | cases 2, deaths 1
  start 2026-01-13 → reported 2026-01-14 (interval proxy 1 d) | quality=clean flags=date_split_repaired,office_line_stripped
  source: https://idsp.mohfw.gov.in/WriteReadData/l892s/24052485791772688905.pdf#page=13
  Detection and notification dates are not separable in the bulletin: human review required.

Interval outlier kept and flagged (excluded from headline numbers)
  AP/KUR/2025/38/1735 | Andhra Pradesh / Kurnool | Food Poisoning | cases 16, deaths 0
  start 2025-02-27 → reported 2025-09-18 (interval proxy 203 d) | quality=flagged flags=date_split_repaired,interval_gt_60d
  source: https://idsp.mohfw.gov.in/WriteReadData/l892s/805895871763230500.pdf#page=3
  Listed in outputs/interval_outliers.csv.

Filing matrix explorer: file:///Users/macvxace/silentstates/explorer/matrix.html  (not built yet)
demo: done in 0.13 s
make demo-offline  0.20s user 0.04s system 89% cpu 0.271 total
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_schema.py --schema schema.json --outputs outputs
  SKIP errata.csv: no schema definition mapped
  OK   filing_matrix.csv: 5220 rows vs #/$defs/filing_cell, 0 errors
  SKIP interval_outliers.csv: no schema definition mapped
  SKIP numbers.json: no schema definition mapped
  OK   outbreaks.csv: 7006 rows vs #/$defs/outbreak, 0 errors
  OK   week_headers.csv: 145 rows vs #/$defs/week_header, 0 errors
check-schema: 0 errors
```

`make check-numbers` (expected to fail until Lane B fills K1/K3; README.md not created yet), real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_numbers.py --numbers outputs/numbers.json --docs README.md demo/SCRIPT.md
  SKIP README.md: does not exist yet (nothing to check)
  FAIL demo/SCRIPT.md: 0 errors, 5 pending placeholders, 7 literal numbers not in numbers.json (review)
    PENDING demo/SCRIPT.md:19: {{k1_baseline}} is null in numbers.json (not computed yet)
    PENDING demo/SCRIPT.md:19: {{k1_ours}} is null in numbers.json (not computed yet)
    PENDING demo/SCRIPT.md:22: {{k3_rules_f1}} is null in numbers.json (not computed yet)
    PENDING demo/SCRIPT.md:22: {{k3_llm_f1}} is null in numbers.json (not computed yet)
    PENDING demo/SCRIPT.md:22: {{k3_llm_cost}} is null in numbers.json (not computed yet)
    REVIEW  literals (must be sourced in PRIOR_ART_AUDIT.md/README or moved to numbers.json): 6@6, 7@6, 6@15, 7@15, 774@16, 15@19, 3@20
check-numbers: 0 errors, 5 pending
make: *** [check-numbers] Error 1
```

### A8 — Gate 2: fresh-clone offline verification (2026-12-13)
- `git clone` of HEAD 111ed51 into `/tmp/silentstates-gate2`. It has no `data/raw/`, 0 tracked .pdf/.docx, and `.git` is 2.1 MB. It uses the repo `.venv` (Python 3.15.2) with `SILENTSTATES_OFFLINE=1`. `eval/` was not touched.
- **Gate 2 green:** check-schema 0 errors (outbreaks 7006, week_headers 145, filing_matrix 5220); unit 193 passed; demo-offline exit 0 in 0.13 s.
- Not yet runnable on a fresh clone: full `make verify-offline`. It also needs `ablation` (A10–A11), `eval` (Lane B `eval/eval.py`) and `check-numbers` (K1/K3 keys pending, README.md not created).

Real stdout:
```
$ git clone /Users/macvxace/silentstates /tmp/silentstates-gate2
$ git log --oneline -1
111ed51 A: implement offline demo, check_numbers validator, and corpus numbers.json (A7)
$ ls data/raw
ls: data/raw: No such file or directory
$ ls outputs
errata.csv
filing_matrix.csv
interval_outliers.csv
numbers.json
outbreaks.csv
week_headers.csv
$ export PATH=<repo>/.venv/bin:$PATH SILENTSTATES_OFFLINE=1; python3 --version
Python 3.15.2
$ make check-schema && make test-unit && make demo-offline
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_schema.py --schema schema.json --outputs outputs
  SKIP errata.csv: no schema definition mapped
  OK   filing_matrix.csv: 5220 rows vs #/$defs/filing_cell, 0 errors
  SKIP interval_outliers.csv: no schema definition mapped
  SKIP numbers.json: no schema definition mapped
  OK   outbreaks.csv: 7006 rows vs #/$defs/outbreak, 0 errors
  OK   week_headers.csv: 145 rows vs #/$defs/week_header, 0 errors
check-schema: 0 errors
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/unit -q
........................................................................ [ 37%]
........................................................................ [ 74%]
.................................................                        [100%]
=============================== warnings summary ===============================
<frozen importlib._bootstrap>:491
<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type SwigPyPacked has no __module__ attribute

<frozen importlib._bootstrap>:491
<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type SwigPyObject has no __module__ attribute

<frozen importlib._bootstrap>:491
  <frozen importlib._bootstrap>:491: DeprecationWarning: builtin type swigvarlink has no __module__ attribute

../../../Users/macvxace/silentstates/.venv/lib/python3.15/site-packages/pymupdf/__init__.py:470
  /Users/macvxace/silentstates/.venv/lib/python3.15/site-packages/pymupdf/__init__.py:470: DeprecationWarning: 'typing.ByteString' and 'collections.abc.ByteString' are deprecated and slated for removal in Python 3.17
    ByteString = typing.ByteString

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
193 passed, 6 warnings in 1.55s
<sys>:0: DeprecationWarning: builtin type swigvarlink has no __module__ attribute
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -c 'import subprocess,sys; subprocess.run(sys.argv[1:], timeout=10, check=True)' python3 -m a.demo --outputs outputs
SilentStates: India's IDSP weekly outbreak bulletins, parsed (offline, committed outputs only)

Metric                                             Value
-------------------------------------------------  ------------------------
Bulletins parsed (IDSP weekly, 2024–26)            145 (145 epi weeks)
Outbreak rows, each with a #page link              7,006
  clean (used for headline numbers)                6,902
  flagged (kept, never dropped)                    104 (1.5%)
Filing matrix                                      36 jurisdictions × 145 bulletins
K2 page-1 header found / consistent                100% / 100%
K2 header below listed (errata)                    0
K4 start→report proxy, median (IQR) days           1 (0–2)
K4 share ≤ 7 days (Wilson 95% CI)                  98.1% (97.8%–98.5%)
K4b share of rows in the late-reported section     10.9%
Interval outliers (> 60 d or < 0 d), flagged       40
K1 extraction, 15 held-out rows (ours / baseline)  pending / pending
7-1-7 pre-fills (human review required)            pending

An empty matrix cell means no outbreak listed in the public bulletin. The bulletin is not IHIP, and K4 is a start→report proxy, not a 7-1-7 detection interval.

West Bengal Nipah (bulletin Wk 3 2026)
  WB/PAR/2026/3/76 | West Bengal / 24 Paraganas North | Nipah Virus | cases 2, deaths 1
  start 2026-01-13 → reported 2026-01-14 (interval proxy 1 d) | quality=clean flags=date_split_repaired,office_line_stripped
  source: https://idsp.mohfw.gov.in/WriteReadData/l892s/24052485791772688905.pdf#page=13
  Detection and notification dates are not separable in the bulletin: human review required.

Interval outlier kept and flagged (excluded from headline numbers)
  AP/KUR/2025/38/1735 | Andhra Pradesh / Kurnool | Food Poisoning | cases 16, deaths 0
  start 2025-02-27 → reported 2025-09-18 (interval proxy 203 d) | quality=flagged flags=date_split_repaired,interval_gt_60d
  source: https://idsp.mohfw.gov.in/WriteReadData/l892s/805895871763230500.pdf#page=3
  Listed in outputs/interval_outliers.csv.

Filing matrix explorer: file:///private/tmp/silentstates-gate2/explorer/matrix.html  (not built yet)
demo: done in 0.13 s
exit=0
```

### Locked updates before Shift 2 (2026-12-13)
- **K4b denominator** (ebfe5dd): `k4b_late_share` = true late_reported rows (excluding the 4 follow-up rows) / **all rows** = 766 / 7006 = **0.1093 (10.9 %)**. The A7 value 766/7002 = 0.1094 is superseded.
- **Monday-Morning 7-1-7 Review Queue** in `a/demo.py`: the top 5 clean rows by signal count (triage disease, deaths ≥ 1, start→report > 7 d or late-reported section), then the most recent bulletin, then the most deaths. Each entry shows its `#page=N` link and `.docx` path. **Blinding:** the queue hides rows from the 15 held-out bulletins in `ground_truth/SPLIT.md` until `v1.0-freeze`. Lift that after the freeze.
- `numbers.json` new key **`n_bulletins_gdrive` = 64** (from `data/manifest.csv` host = gdrive), so SCRIPT can cite 64/145.
- **→ Lane B (Zainab), `demo/SCRIPT.md` 0:12:** replace the old "Two weeks glued into one file" beat with the verified finding: 64/145 bulletins are linked from the official index as Google Drive files (`{{n_bulletins_gdrive}}` / `{{n_bulletins}}`), the Wk 49 2025 PDF has a leftover "48th week" heading on page 2, and dates and UIDs are split across lines (`date_split_repaired` / `uid_split_repaired`; add to numbers.json first if narrated). The current line already has the Wk 49 heading and split dates; add the Drive count and split UIDs.

### A9 — 7-1-7 Assessment Tool pre-fills (2026-12-13)
- `a/era_rules.py`: the `rules` arm, shared by A9 and A10. 7 ERA regexes, deterministic, $0. `evidence_span` is a verbatim slice of action_text, ≤ 200 chars. Keywords were written from the tool v.2 action names, the golden WB Nipah row and a seeded sample of **non-holdout** rows. Health education "on vector control" does not count as ERA5.
- `a/fill_717.py` (`make forms`):
  - **Selection:** quality = clean AND (deaths ≥ 1 OR disease on `TRIAGE_DISEASES`). `TRIAGE_DISEASES` is a SilentStates list (Nipah, anthrax, mpox, CCHF, KFD, diphtheria, Zika, Chandipura, West Nile, JE, meningococcal, …), labelled in code as *not* an official priority list. **780 forms** (fatal 668, triage 210, both 98). `records_717.csv` maps 1:1 to the `.docx` files.
  - **Template:** the official v.2 template from `data/raw`, after a structure check (Event name/location lines, milestone table, the 7 ERA names verbatim). It falls back to a replica labelled `SilentStates replica of 7-1-7 Assessment Tool v.2 — not the official file`. This run used the official template.
  - **Page 1:** stamped `SilentStates machine pre-fill — human review required` (bold red). It also carries the UID, row_id, `page_anchor`, `pdf_sha256` and the bulletin's reporting date. `pdf_sha256` is only in the .docx: schema `form_717` is frozen and has no such field.
  - **Emergence:** the bulletin's date of start (DD/MM/YY), labelled a proxy.
  - **Detection / notification:** date blank; narrative "Not separable from the IDSP bulletin; left blank: human review required."
  - **ERA rows:** date blank (dates are never read from the Comments column). The narrative quotes the verbatim span, or says "Not mentioned in bulletin action text".
- **`.docx` not committed:** `outputs/records_717/` is gitignored (70 MB, and each file embeds the official template, whose licence is unverified). `records_717.csv` is committed and schema-checked. On a fresh clone, `make fetch && make forms` regenerates the forms, and the demo queue prints "(run make fetch && make forms)".
- `numbers.json`: `n_forms` = rows of `records_717.csv` = **780** (computed in `a.numbers.main`).
- WB Nipah form checked by hand: `outputs/records_717/WB-PAR-2026-3-76_e42c3d855a49172d.docx`. Page 1 has the stamp, the sha256 `7706df3d…` and `…24052485791772688905.pdf#page=13`. Emergence 13/01/26. Detection and notification are blank. ERA3 quotes the RT-PCR / NIV Pune sentence, ERA5 the quarantine sentence. ERA1 and ERA7 are not mentioned.
- Tests: `tests/unit/test_fill_717.py` (9), plus `test_numbers.py` (+3) and `test_demo.py` (queue assertions).
- **Process note:** merge commit b3443fc ("Merge Lane B tooling…") was made outside this agent session while A9 was uncommitted. It swept the A9 code, tests and `.gitignore` in with an intermediate `records_717.csv`. The A9 commit after it carries the final `records_717.csv`/`numbers.json` and this entry.

Pass command `make forms && make check-schema && make test-unit`, real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m a.fill_717 --in outputs/outbreaks.csv --template data/raw/717_assessment_tool_v2.docx --out outputs
forms: 780 records (method=rules) -> outputs/records_717.csv; 780 .docx -> outputs/records_717/ (official v.2 template)
selection: clean rows with deaths>=1 or triage disease: fatal=668, triage=210, both=98
rules evidenced per action: ERA1=752, ERA2=170, ERA3=453, ERA4=381, ERA5=188, ERA6=757, ERA7=44
forms: done in 55.1 s
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_schema.py --schema schema.json --outputs outputs
  SKIP errata.csv: no schema definition mapped
  OK   filing_matrix.csv: 5220 rows vs #/$defs/filing_cell, 0 errors
  SKIP interval_outliers.csv: no schema definition mapped
  SKIP naive_default.csv: no schema definition mapped
  SKIP naive_tuned.csv: no schema definition mapped
  SKIP numbers.json: no schema definition mapped
  OK   outbreaks.csv: 7006 rows vs #/$defs/outbreak, 0 errors
  OK   records_717.csv: 780 rows vs #/$defs/form_717, 0 errors
  OK   week_headers.csv: 145 rows vs #/$defs/week_header, 0 errors
check-schema: 0 errors
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/unit -q
........................................................................ [ 35%]
........................................................................ [ 70%]
............................................................             [100%]
204 passed, 6 warnings in 2.37s
```

### A10 — K3 ablation arm `a/llm_arm.py` (2026-12-13; live run pending, Varun runs it)
- **Rules aligned with the label spec:** `a/era_rules.py` now implements `ground_truth/ANNOTATION_GUIDE.md` "Evidence that counts", the same definitions the annotator and the LLM prompt use. Changes:
  - ERA1 gains house-to-house, active case search and contact tracing.
  - ERA2 is analysis only (line list, epi curve, risk assessment, source identified).
  - ERA3 counts samples collected/sent/tested.
  - ERA4 gains isolation; ERA6 gains community meetings; ERA7 = committee or joint team (bare "meeting" dropped).
  - The A9 forms were regenerated: still 780 forms; evidenced per action ERA1 759, ERA2 3, ERA3 620, ERA4 386, ERA5 205, ERA6 757, ERA7 38.
  - No held-out text was used.
- **P1 (ERA names vs tool v.2):** the official v.2 milestone table rows 5–11 match ERA1–7 verbatim and in order. `fill_717.template_ok` re-checks this on every `make forms`.
- `a/llm_arm.py`:
  - **Coordinates:** the SPLIT.md canonical draw list. (pdf_sha256, page, k) → the k-th row on that page of `outbreaks.csv` (file order = top-down), with the SPLIT wrap rule. On the real corpus: **25/25 mapped, 0 wrapped, 0 unmapped. The IRR mapping check against Varun's own uid labels gives 10/10** (count only). 24 of the 25 rows are clean, 1 is flagged.
  - **Blinding:** no label CSV is read. stdout and `ablation.json` hold counts, row_ids and statuses only, never action_text. Evidence spans go only to `records_717_{rules,llm}.csv`.
  - **rules:** `era_rules.classify_rules`, $0.
  - **llm:** default `gemini-3.5-flash-lite` via `…/v1beta/models/{model}:generateContent`. temperature 0, `responseMimeType: application/json`, fixed prompt (sha256 in `ablation.json` `prompt_sha256`).
  - **API key:** read from `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) and sent **only** in the `x-goog-api-key` header. Everything written or printed passes through a redactor, and tests assert the key is absent from the URL, cache, ablation.json, both CSVs and stdout.
  - **Pacing and budget:** 4 s between calls; backoff 4/8/16/32/64 s on HTTP 429. Another HTTP error stops the run (cached rows kept; a re-run resumes). Budget: the list-price estimate may not exceed `--budget-usd`, clamped to USD 5.
  - **Cache:** `outputs/llm_cache.jsonl`, one line per HTTP 200, keyed by sha256(model, prompt hash, action_text). `--replay-only` (= `make ablation`, offline guard) fails if any row is uncached.
  - **Substring guard:** an `evidence_span` that is not a case-insensitive substring of action_text is dropped (null, status kept) and counted in `ablation.json` `arms.llm.spans_rejected`. A kept span is re-cut from the source, so its casing is verbatim. Malformed model output becomes `parse_failures`, and that row has no llm prediction (eval counts it as missing).
  - **Cost:** `cost_usd: 0.0` (free tier) plus `arms.llm.cost_usd_list_price_estimate` from token counts. **[VERIFY]** The list price is a placeholder (Gemini 2.5 Flash-Lite, USD 0.10 / 0.40 per 1M in/out); override with `--price-in/--price-out`.
  - **Outputs:** `outputs/ablation.json`, plus `outputs/records_717_rules.csv` and `outputs/records_717_llm.csv` (form_717 shape, 25 rows each; check-schema SKIPs both by stem).
- **K3 interface (→ Lane B):** K3 predictions for the 25 SPLIT rows live in `records_717_rules.csv` / `records_717_llm.csv`, not `records_717.csv`. `records_717.csv` stays the 780-form product, so `n_forms` is not inflated by evaluation rows. `make score-holdout` now passes `--k3-rules $(OUT)/records_717_rules.csv --k3-llm $(OUT)/records_717_llm.csv --ablation $(OUT)/ablation.json`. **Request:** add `outputs/records_717_rules.csv` to the `--holdout` dirty-tree input list in `eval/eval.py` (around line 377).
- Tests: `tests/unit/test_llm_arm.py` (11): SPLIT parsing (incl. the real 25), mapping and wrap, rules determinism, the substring guard (case-insensitive, verbatim re-cut, rejection count), malformed output, 429 backoff, request shape (key only in the header), live → cache → offline replay with identical predictions and the key never persisted or printed, replay fails when uncached, budget stop, live requires a key. `test_fill_717.py` gained label-spec rule cases.

Pass command `make test-unit` (run together with `make forms && make numbers && make check-schema`), real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m a.fill_717 --in outputs/outbreaks.csv --template data/raw/717_assessment_tool_v2.docx --out outputs
forms: 780 records (method=rules) -> outputs/records_717.csv; 780 .docx -> outputs/records_717/ (official v.2 template)
selection: clean rows with deaths>=1 or triage disease: fatal=668, triage=210, both=98
rules evidenced per action: ERA1=759, ERA2=3, ERA3=620, ERA4=386, ERA5=205, ERA6=757, ERA7=38
forms: done in 26.4 s
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m a.numbers --outputs outputs
numbers: wrote outputs/numbers.json (22 Lane A keys); required keys still null: k1_ours, k1_ours_ci, k1_naive_default, k1_naive_tuned, k1_baseline, k3_rules_f1, k3_llm_f1, k3_llm_cost, k3_kappa, freeze_commit
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_schema.py --schema schema.json --outputs outputs
  SKIP errata.csv: no schema definition mapped
  OK   filing_matrix.csv: 5220 rows vs #/$defs/filing_cell, 0 errors
  SKIP interval_outliers.csv: no schema definition mapped
  SKIP naive_default.csv: no schema definition mapped
  SKIP naive_tuned.csv: no schema definition mapped
  SKIP numbers.json: no schema definition mapped
  OK   outbreaks.csv: 7006 rows vs #/$defs/outbreak, 0 errors
  OK   records_717.csv: 780 rows vs #/$defs/form_717, 0 errors
  OK   week_headers.csv: 145 rows vs #/$defs/week_header, 0 errors
check-schema: 0 errors
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m pytest tests/unit -q
........................................................................ [ 33%]
........................................................................ [ 66%]
.......................................................................  [100%]
215 passed, 6 warnings in 1.68s
```

`make ablation` before the live run (expected to fail: the cache is empty), real stdout:
```
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 -m a.llm_arm --replay-only --cache outputs/llm_cache.jsonl --out outputs/ablation.json
coordinates: 25 in SPLIT.md; mapped 25 (irr 10, holdout 15), wrapped 0, unmapped 0
ablation: 25 of 25 rows (175 decisions) uncached in outputs/llm_cache.jsonl; run `make ablation-live` first
make: *** [ablation] Error 1
```

## Next
> **Superseded (13 Dec, pre-freeze audit):** A10 live run, A11 and A12 are done (commits deaff7b, ee0a5db, 4660924); the SCRIPT 0:12 note was replaced by the rendered 2:30 script. Current open items: "Pre-freeze audit" at the end of this file.

- **Varun, in your own shell (network):** `export GEMINI_API_KEY=…` then `make ablation-live`, then `make ablation` (offline replay must be green). Commit `outputs/llm_cache.jsonl`, `outputs/ablation.json`, `outputs/records_717_rules.csv` and `outputs/records_717_llm.csv`, and paste both stdouts here. If the model id returns 404, re-run with `--model <id>`: the cache key includes the model.
- Then A11 (`make all && make verify-offline`) and A12 (HANDOFF.md, push).
- Keep `outputs/numbers.json` merge-only: `make numbers` rewrites only the Lane A keys.
- **Lane B (→ Zainab):**
  - Create `README.md` from `README_TOP.md`.
  - `eval/eval.py` must merge K1/K3 keys into numbers.json (don't overwrite Lane A keys).
  - `make check-numbers` lists the literal numbers needing a PRIOR_ART_AUDIT source: 774, 78.31/82.01/83.40 %, 6,948, 27 %, …
  - Late-section rows have no Date of Reporting, so label `date_reported` blank.
  - ~~K4b choice~~ locked before Shift 2: 766 / 7006 = 10.9 % (follow-up rows out of the numerator only).
  - SCRIPT 0:12: see "Locked updates before Shift 2" (64/145 Drive-hosted, Wk 49 2025 leftover heading, split dates/UIDs).

## Open risks
- **2026 wk41 (held-out bulletin): 35 rows `date_unparsed`.** No non-holdout bulletin shows this pattern, and the PDF may not be opened before freeze, so the cause is unknown. It may cost K1 date fields on holdout row `2026 wk41 p5 k1`. Fix only after `v1.0-freeze` (scored as a second, labelled score, PREREG §0).
- **Merged row (2025 wk20 p5, Gujarat/Mahesana):** its UID cell prints `2445120252000013-O`, which has no UID shape, so it merges into `GJ/KHE/2025/20/831` (flagged `state_unresolved` + `date_unparsed`, so out of headline). One outbreak is missing as its own row. Band-based anchoring would fix it; deferred (1 row).
- **Follow-up section (2024, "FOLLOW UP DISEASE OUTBREAKS OF PREVIOUS WEEKS", 4 rows):** emitted as `late_reported` + `section_ambiguous` (flagged), because the schema has no follow-up section. **Resolved (locked decision, A6):** excluded from filing_matrix and listed in errata.csv as `follow_up_excluded`. Also excluded from K4b.
- **Late rows have `date_reported = null` with no flag:** the column is absent from the source, not unparsed. K4 uses current_week only, so it is unaffected. K4b counts sections only.
- `office_line_stripped` (707) is set on a row whose band contains a stripped stamp/footer. In 2026 the File No. footer falls inside the last row's band on most pages, so the flag is noisy. It is non-blocking.
- 3 pages `pages_refit_rejected`: the gap-clusterer fallback could not improve them; the border/header model was kept. Their rows are counted in the 0-mismatch check.
- ~~errata/outliers schema mapping~~: decided in A6. They stay unmapped (SKIP) and schema.json is untouched. numbers.json is also unmapped (SKIP).
- `0R/…` (6 Odisha rows) and other UID typos stay `uid_unparsed` → flagged. The state comes from the State column, so A6 can count them if the matrix uses all rows. A `0R`→`OR` auto-repair would need a schema enum change (both lanes).
- ~~Wk 7 2026 combined?~~ Resolved in A4: every UID week segment is 7. ~~Inline stamp lines~~: handled in A4 S2. ~~State variants~~: measured in A5 (2 unresolved, both explained). ~~False `other` pages~~: continuation pages are `other` by design and their text is appended.
- `tests/golden` and the per-page facts in `tests/golden/README.md` were read by the agent from the PDF text layer. P1's human hand-check (late heading, Kurnool page, Wk 3 2026 header numbers) is still Varun's to confirm.
- `make check-numbers` exits 1 until K1/K3 keys exist (5 PENDING in SCRIPT.md). This is by design: `--allow-pending` exists for pre-freeze runs, and the Makefile target stays strict.
- check_numbers literal review is advisory. A number that equals some numbers.json value by coincidence (e.g. "7") passes unnoticed. A human still reads the final README against numbers.json.
- `demo.py` finds the Nipah row by (West Bengal, "nipah", 2026 wk3). If a re-parse changes that row, the demo prints "row not found" instead of failing.

**Schema version:** 1.2.1 (unchanged; no schema edits in A4–A8).

---

## Lane B — audit + tooling (2026-12-13, AI agent session; uncommitted working tree on top of 725a57a)
Appended; nothing above was edited. Environment: Linux container, Python 3.13.18 venv with the CLAUDE.md dependency list
(pdfplumber 0.11.11, pymupdf 2.2, pandas 3.1.2, jsonschema 4.26.0, pytest 9.2.0, rapidfuzz 3.14.7).
**`idsp.mohfw.gov.in` is blocked by this environment's network proxy (HTTP 403), so `data/raw/` does not exist here:**
no PDF was opened, `make test-golden` skips, and the baselines could not run on the corpus.

### Done (with evidence)
- `eval/common.py`: PREREG K1 normalisation (ISO dates, casefold + whitespace collapse; whitespace-insensitive UID;
  blank ≠ 0), Wilson CI, Cohen's κ (undefined → null, never 1.0), F1/macro-F1 (undefined actions excluded and
  reported), SPLIT.md parser that re-verifies the draw-list sha256.
- `eval/check_gt.py` (B1/B4 pass command): SPLIT hash, set membership, IRR/holdout leakage, manifest pairs, ISO dates,
  canonical state names, ERA ∈ {0,1}, n_human wrap rule. Prints no label value. `--write-templates` created blank
  `zainab_irr.csv`, `k1_rows.csv`, `k3_actions.csv` (coordinates only).
- `eval/baseline_naive.py` (B2): both PREREG arms; minimal header-keyword column mapping, identical for both arms.
  `--check` runs on a synthetic pymupdf PDF.
- `eval/eval.py` (B3): `--selftest`; `--all` (holdout-safe: integrity, IRR κ, K2 hand check, K5; merges only Lane B
  keys into numbers.json; never writes k1_*/k3 F1 keys); `--holdout` refuses unless HEAD is tagged `v1.0-freeze`,
  appends to `eval/holdout_scores.jsonl`, and numbers.json always reports the FIRST record.
- `eval/k2_sample.py`: seeded (20261212) 10-bulletin K2 hand-check sample from the manifest only, excluding the 25
  split PDFs and 6 golden PDFs → `ground_truth/k2_headers.csv` (human columns blank).
- `ground_truth/k5_external.csv`: WB Nipah row vs WHO DON593 (lab confirmation 13 Jan, IHR notification 26 Jan).
- `explorer/build_matrix.py` → `explorer/matrix.html` (B5): 36 × 145, offline, no external resources, legend text is
  grep-safe, Wk 3 2026 annotated, cells link to page 1 of the bulletin. Rendered in headless Chrome: no console
  errors, no network requests.
- `PRIOR_ART_AUDIT.md` (B6, 16 logged searches + 3 direct inspections), `README.md` (B7), `AI_USAGE.md` (B8, Lane B
  part), `ground_truth/ANNOTATION_GUIDE.md`, `demo/SCRIPT.md` 0:12 / 1:05 / 2:05 beats fixed.

Real stdout:
```
$ python eval/check_gt.py --k3 --allow-pending
split: SPLIT.md hash OK; 10 irr + 15 holdout; distinct PDFs 25/25; excluded PDFs drawn 0
OK      varun_irr.csv: 10 rows, 10/10 fully labelled, 0 blank required cells, 0 errors, 0 warnings
PENDING zainab_irr.csv: 10 rows, 0/10 fully labelled, 110 blank required cells, 0 errors, 0 warnings
PENDING k1_rows.csv: 15 rows, 0/15 fully labelled, 60 blank required cells, 0 errors, 0 warnings
PENDING k3_actions.csv: 15 rows, 0/15 fully labelled, 120 blank required cells, 0 errors, 0 warnings
check_gt: OK
$ python eval/baseline_naive.py --check
check naive_default: 3 rows (expected 3); uids found 3/3; rows with district in its own column 3
check naive_tuned: 2 rows (expected 3); uids found 2/3; rows with district in its own column 2
baseline_naive --check: OK
$ python eval/baseline_naive.py
baseline_naive: 25 of 25 PDFs missing from .../data/raw; run `make fetch` first
$ python eval/eval.py --selftest
selftest: K1 ours 0.875, naive_default 0.5, naive_tuned 0.9375; K3 rules acc 0.9286; verdict: DEMOTED: ours < 0.90 -> report K1 only in LIMITATIONS with the error taxonomy
selftest: OK
$ SILENTSTATES_OFFLINE=1 python -m pytest eval/tests -q
25 passed in 0.11s
$ make eval
eval --all: wrote eval/RESULTS.md; merged keys into outputs/numbers.json: k5_n_events; ground truth OK
$ make check-schema
check-schema: 0 errors
$ python explorer/build_matrix.py
matrix.html: 36 x 145 = 5220 cells {'current_listed': 2228, 'no_outbreak_listed': 2837, 'late_only': 155}; 1688 KB; wrote explorer/matrix.html
$ grep -RniE "did not report|silent state|failed to report|detection delay|meeting 7-1-7|release delay|weeks late" README.md demo/ explorer/
(no output, exit 1)
```
(The selftest numbers are from invented fixtures, not results.)

### Not green in this environment
- `make test-unit`: 192 passed, **1 failed** — `test_offline_guard.py::test_create_connection_blocked_when_offline`
  gets `gaierror`, not `OfflineGuardError`: `socket.create_connection` resolves DNS before `connect`, and this
  container has no DNS. The guard patches only `connect`/`connect_ex`. Lane A file; not modified. (Passed on the Mac per A8.)
- `make check-numbers`: 0 errors, 11 PENDING (K1/K3/n_forms keys null by design until A9–A11 + freeze); REVIEW
  literals are external facts cited in PRIOR_ART_AUDIT.md.
- `make verify-offline`: stops at test-unit here; `ablation` target needs `a/llm_arm.py` (A10, not built).

### Next (Lane B)
- **Human annotators:** `zainab_irr.csv` (blind to varun_irr), `k1_rows.csv` + `k3_actions.csv` (holdout), `k2_headers.csv`. Then `python eval/check_gt.py --k3`.
- With `data/raw/`: `python eval/baseline_naive.py` → `outputs/naive_default.csv`, `naive_tuned.csv` (no values printed).
- At `v1.0-freeze`: `make score-holdout`.
- Human pass over PRIOR_ART_AUDIT.md `[VERIFY]` rows and the Telangana counts.

### Open risks / cross-lane requests (need Lane A authorisation; not changed)
- **K3 prediction interface:** eval.py reads rules predictions from `outputs/records_717.csv` (`method == "rules"`, schema form_717) and LLM predictions from `outputs/records_717_llm.csv` (same shape), cost from `outputs/ablation.json` key `cost_usd`. A9/A10 must emit these or tell Lane B the format.
- K3 needs predictions for the 15 holdout rows; `make forms` must not skip them.
- Offline guard: also patch `socket.getaddrinfo` (and fix the test) so the guard is DNS-independent.
- PLAYBOOK B5 asks the legend to read "no outbreak listed ≠ did not report", but PLAYBOOK Phase 3 step 3 / HOSTILE #6 require zero hits for that phrase in `explorer/`. The page uses grep-safe wording; HOSTILE #10 needs re-wording by the team.
- Blank dates/counts are legitimate label values, so `check_gt` cannot distinguish "blank in source" from "not yet labelled" for those fields.
- K5 finding: the bulletin's WB Nipah "date of start" (2026-01-13) equals WHO's lab-confirmation date; WHO puts onset in late Dec 2025. K4 is therefore not an emergence-based interval (already a PREREG limitation; now with one concrete case).
- `varun_irr.csv` stores `file` as `data/raw/<name>`; checker compares file names only.

**Schema version:** 1.2.1 (unchanged; Lane B did not touch schema.json).

## Lane B — technical review pass (2026-12-13, same AI session; still uncommitted on top of 725a57a)
Appended; the Lane B entry above is unchanged.

### Defects found and fixed (Lane B files only)
1. **UID field scoring was asymmetric.** Baselines put the raw cell in both `uid` and `uid_raw`; our parser writes
   `uid = null` for unparsed UIDs but keeps the printed text in `uid_raw`. The scorer now scores `uid or uid_raw` for
   every arm (`eval.pred_value`). Fixture expectation updated (ours 15/16).
2. **Holdout scoring could run on a dirty tree at the freeze tag.** `--holdout` now also refuses (exit 4) when any
   scored input (`a/`, `scripts/`, `eval/`, `ground_truth/`, scored `outputs/`) differs from the tagged commit.
3. **IRR κ completeness** used only the ERA columns; it now requires both IRR files to pass `check_gt` with 10/10 rows
   fully labelled.
4. **k1_rows / k3_actions UID consistency** was unchecked; `check_gt --k3` now flags a coordinate whose UIDs differ
   (value not printed).
5. Wording grep: `explorer/build_matrix.py` itself contained the banned phrases (in its banned list); split so the
   PLAYBOOK grep returns zero hits.

### Added
- `eval/audit_outputs.py` (+ `eval/audit_outputs.json`, + section in `eval/RESULTS.md`): 20 invariants on committed
  outputs — provenance vs manifest (url, anchor, page range, week), duplicate row_id, raw-vs-normalised dates, silent
  date loss, interval arithmetic, late rows without reporting date, quality vs BLOCKING flags, detection_separable,
  integer counts, independent re-computation of all 5220 matrix cells, one week_header per bulletin.
  **Result: 0 of 20 violated.** Observations: 3 blank `cases`, all flagged `cases_unparsed`; 0 blank deaths;
  2 UID strings listed more than once (5 extra rows; counted once per listing in the matrix and K4b — not deduplicated).
- Tests: `eval/tests/test_baseline.py` (header mapping on bulletin-shaped headers, late table, blank stays blank,
  synthetic PDF), `eval/tests/test_audit_outputs.py` (passes on real outputs; catches 4 injected defects), 5 more
  scorer/checker tests. **36 passed.**

### HTTP 403 evidence
`curl -sS -o /dev/null -D - https://idsp.mohfw.gov.in/WriteReadData/l892s/24052485791772688905.pdf` →
`HTTP/1.1 403 Forbidden (agent proxy: no rule or network setting allows this host)`, `curl: (56) CONNECT tunnel failed, response 403`.
Same for `drive.google.com` (2024 bulletins) and the IDSP index page. The 403 comes from this session's local egress
proxy (`HTTPS_PROXY=http://127.0.0.1:<port>`) rejecting the CONNECT; the request never reached the government server,
so nothing is known about the site's own behaviour. Fix: allow `idsp.mohfw.gov.in` and `drive.google.com` in the
cloud environment's network settings, or run on a machine with normal internet access.

### Re-run results (exit codes)
check_gt --k3 --allow-pending 0 · check_gt --k3 1 (labels pending) · baseline_naive --check 0 · baseline_naive 2
(no PDFs) · eval --selftest 0 · audit_outputs 0 · pytest eval/tests 0 (36 passed) · make eval 0 · make check-schema 0
· make test-unit 2 (1 env-specific failure, see above) · make test-golden 0 (32 skipped, no PDFs) · make
demo-offline 0 · make check-numbers 2 (11 pending by design; 0 errors; `--allow-pending` → OK) · make verify-offline 2
· wording grep: 0 hits · tracked PDFs: 0.

### Still open (Lane A authorisation or humans needed)
- Schema has no `cases_raw`/`deaths_raw`: for the 3 `cases_unparsed` rows the printed value (e.g. `1 (Clade I)`)
  survives only in the PDF. Adding optional raw count fields is an additive schema change for both lanes.
- `deaths_unparsed` is not in the BLOCKING set, so such a row would count as clean (0 occur today).
- Repeated UID listings are not deduplicated (see observations); decide whether K4b / matrix should count listings
  or outbreaks, and say which in README.

## Integration pass (2026-12-13, 09:00–10:30 IST; branch `integrate/freeze-candidate`; AI-assisted, reviewed by Varun)
### Done (with evidence)
- **Offline guard.** Loopback allowed; non-loopback `connect`/`connect_ex`/`getaddrinfo` blocked; proxy env vars dropped
  so a loopback proxy cannot tunnel out (this leak was reproduced, then closed). 9 subprocess tests.
- **K3 interface.** `eval.py --k3-rules` defaults to `outputs/records_717_rules.csv`, the same file `score-holdout` uses
  (`records_717.csv` lacks 20 of the 25 split rows; the 5 shared rows predict identically).
- **Reproduction on a second machine** (`eval/REPRODUCE.md`). 145/145 PDF hashes match; `make test-golden` 32 passed on the
  real PDFs; a full re-parse reproduces `outbreaks.csv`, `week_headers.csv`, `filing_matrix.csv`, `errata.csv` and
  `interval_outliers.csv` byte for byte.
- **Exploratory dated evidence** (`exploratory/timeline.py`, `eval/ADDENDUM_TIMELINE.md`, `tests/exploratory`, 18 tests).
  Every explicit date in the notes, with event type and verbatim sentence: 1,268 in-window mentions in 756 rows.
  Spot-check sheet drawn BEFORE any human look: `exploratory/timeline_spotcheck.csv`, seed 20261213, 40 items, split and
  golden rows excluded, sha256 66e750401d6b1aee5c2ce4844f5a4e545f08c4f12bffd56ff2141afcd7a12805.
- **K5 resolved.** The WB Nipah bulletin row's notes say "The female patient died on 12.02.2026". That is after WHO's
  21 Jan status, so the bulletin's 1 death does not contradict WHO DON593.
- **App.** `/api/evidence` (A9 pre-fill + dated evidence) is shown in the record drawer and the 7-1-7 tab; loopback-only
  Host check (403 otherwise); bad `page=` gives 400. 10 app tests. Headless-Chrome check: 0 console errors, 0 external
  requests.
- **Docs.** `README.md` and `demo/SCRIPT.md` are rendered from `docs/*.src.md` + `numbers.json` (`make docs`); null keys
  render as "pending" in words. `requirements.txt` pinned. `make verify-offline` exit 0 (pre-freeze, pending allowed).

### Still open (humans)
1. Labels: `k1_rows.csv` 0/15, `k3_actions.csv` 0/15, `zainab_irr.csv` 0/10, K2 hand check 0/10.
2. Timeline spot check: 40 text-only items in `exploratory/timeline_spotcheck.csv` (about 15 min), then `python -m exploratory.spotcheck score`.
3. `[VERIFY]` items in README §02, the PMO sentence, `[SNAPSHOT URL]`, and the Telangana re-check on submit day.
4. Freeze: no `a/`, `scripts/` or `tools/` commit after the label commit; tag → `make score-holdout` → `make docs check-numbers`.

## Endgame-brief review + corrections (2026-12-13, Claude, Varun's session; append-only)
### Brief vs repo: what was already done, what was wrong in the brief, what changed
- **§4.1 offline guard.** Done before the brief (commit "Review fixes on B-app"). The brief says "keep the test as it is", but
  main's `test_connect_blocked_when_offline` asserts that **127.0.0.1** is blocked, which contradicts the loopback-allowing
  guard the explorer needs. Replaced by 9 subprocess tests:
  - public IP blocked via connect and connect_ex;
  - `example.org` blocked before DNS (the brief's failing case);
  - getaddrinfo blocked;
  - loopback round trip OK; ::1 not blocked;
  - guard off when the flag is unset;
  - a loopback HTTPS_PROXY cannot tunnel out (that leak was reproduced, then closed).
- **§4.3 README.** Done differently. `README.md` is rendered from `docs/README.src.md` (`make docs`), so `{{placeholders}}`
  stay in the source and GitHub shows values, or the word "pending" for null keys. `make check-numbers` checks the sources.
- **§4.5 legend.** Decision: keep the grep-safe legend. HOSTILE #10 now reads "legend states that *no outbreak listed* is not
  a statement about reporting to IHIP".
- **§4.6.** `outputs/records_717_rules.csv` added to `eval/eval.py` SCORED_PATHS: K3 holdout scoring reads it, but it was not
  dirty-checked.
- **§1.5 frame check.** Reproduced independently from IDs and hashes only:
  - DEV 3,047 rows / 63 bulletins;
  - SPLIT 1,316 / 25;
  - test-half non-SPLIT 2,643 / 57.
  `outputs/outbreaks.csv` sha256 `79756a0c…` reproduces byte for byte from the PDFs (eval/REPRODUCE.md), which answers
  §9.1 line 3 as far as the parser is concerned.
- **Retired:** my exploratory narrative-date extractor (`exploratory/`, `outputs/timeline_evidence.csv`, `tl_*` keys,
  `eval/ADDENDUM_TIMELINE.md`, the app panels, and the README "finding" with counts). Reasons:
  - It conflicts with brief §2.3 and D12/DL-9: it showed unevaluated extractor output on real rows and quoted counts.
  - Its development read notes text outside DEV (see the disclosure below).
  - Its spot-check sheet mixed TEST and QUARANTINE rows. That sheet was never shown to a person. It is removed from the tree but remains in commit history; nobody should open it.
  - `numbers.json` is byte-identical to `ee0a5db` again.
  - The milestone study must **not** reuse that code.

### DISCLOSURE (for Zainab's DECISION_LOG; Claude does not resolve it)
Notes text that appeared in this agent's context on 2026-12-13 (debugging prints, and web-search snippets of bulletin PDFs in the research phase):
- **Test-half bulletins exposed (13).** Under the protocol rule these go to EXCLUDED_EXPOSED unless Zainab decides otherwise. If all 13 are excluded, TEST loses up to 340 rows, less any overlap with the 4–5 already exposed. Full hashes:
  - 00f94f96d7b3c4b033d78910ab0f86ed948289c009e6f2101d310eac774fd79a (69 rows: 39 test-half-row, 30 quarantine-half-row)
  - 1dbef0ae7da923be8df5927b78cbc3626c79831383cdce3c9b7a4922030cf510 (46 rows: 22 test-half-row, 24 quarantine-half-row)
  - 3e24b6d111b2b53a13645554446c76d58bb297e2984d01a52fb9620b05d38846 (29 rows: 11 test-half-row, 18 quarantine-half-row)
  - 3f90325e9ab61b106ff03cb19f01309d6936389f8381a485ac3a809a05fe6993 (21 rows: 13 test-half-row, 8 quarantine-half-row)
  - 41947b3c4f66230e256b8a0622ac2b232fc44e2ed2b1cc1886050f8abcb7e9bf (40 rows: 24 test-half-row, 16 quarantine-half-row)
  - 6f879349c6b83466be2d45f3e946b752ec0e77f2648471e57f2124aa0561721e (41 rows: 21 test-half-row, 20 quarantine-half-row)
  - a6aec535bf9be21b23c5a090b8c994dfc7126fca9691a735e081300ecb89efff (135 rows: 70 test-half-row, 65 quarantine-half-row)
  - a9e0721ded0b57fc482fbb2ca7ed3f09739ea5d5481e26b4e19c96a79ed3789c (41 rows: 22 test-half-row, 19 quarantine-half-row)
  - abf6ead7954328371579541e40f641dc882738bff9b181a85e4ba962dc593b12 (34 rows: 16 test-half-row, 18 quarantine-half-row)
  - e8c567312617308d79a833d0f735dcb327c8b731459d5a4b79c9225ccd1b52f9 (61 rows: 25 test-half-row, 36 quarantine-half-row)
  - e9d7d77ec650a042de544c9c3974bd49b562cafc62e4b71017b24838e1cc980e (70 rows: 31 test-half-row, 39 quarantine-half-row)
  - f8c4603ad21b966da6c574e8b30b017e249ed40ae7edc2bd27d4469a59e8c4eb (43 rows: 20 test-half-row, 23 quarantine-half-row)
  - fa1772b37232f8ed66b0b003d2a501fd1eea10a309da4c8d9a595d343dc30f5c (43 rows: 26 test-half-row, 17 quarantine-half-row)
  TOTAL 13 bulletins; rows in test-row half 340, quarantine-row half 333
  - Rows printed in full or in part from these bulletins: TEST `218b6b395d3a785f`, `5ae0a4c0d59b06ea`, `220465c50069655d`;
    QUARANTINE `db04dab516838fc4`, `25d6cb53e6bf7c65`, `44d706554c4c0909`, `c21cd7e7f8efeb0e`, `62b1214b98e2266b`,
    `b7a4056d1fd4c20c`, `9aaa389e829b8c1e`. The other 6 bulletins appeared only as web-search snippets.
- **SPLIT bulletins (K1/K3/IRR).** Notes text from 4 rows was printed: `eda2b23b22983ae4`, `ec6da44708c58b3d`,
  `3480313df57b5f72`, `6b16c314ad6efc42`.
  - **`ec6da44708c58b3d` is at a holdout coordinate** (same pdf, page 11, row order k=1 = the SPLIT holdout k), so it is very
    likely a K1/K3 held-out row. One sentence of its notes was printed.
  - Neither `a/parse.py` nor `a/era_rules.py` was changed by this agent afterwards, and no labeller saw it.
  - Varun/Zainab decide whether PREREG needs an addendum note. Claude recommends disclosing it in LIMITATIONS rather than
    redrawing, because the system under test was not modified.
- **DEV rows (allowed):** 17, including the Nipah row `e42c3d855a49172d`.

### Still open (humans)
1. Labels: zainab_irr 0/10, k1_rows 0/15, k3_actions 0/15, k2_headers 0/10.
2. Verify `explorer/timeline_card.html` against PDF page 13, then replace its DRAFT banner (brief §6.11).
3. M0 pre-registration commit (Zainab's files are not in this repo; brief §6.10). Decide D1–D12, plus the 13-bulletin exposure above.
4. `[VERIFY]` sweep, `[SNAPSHOT URL]`, Telangana re-check.
5. Freeze per brief §4.7. Then `make docs` so README shows the scored values.

## Pre-freeze audit (2026-12-13, 12:35–13:30 IST; Claude in Varun's session; base 59e6e95)
### Frozen paths (`a/`, `scripts/`, `tools/`, `eval/`, scored `outputs/`): 0 P0 defects, nothing changed
- **UID prefix vs State column:** 35 rows have a UID prefix that names another State (28 outside SPLIT bulletins were inspected; 7 inside SPLIT bulletins were counted only). Every inspected case is in the **source PDF**, checked from the UID/State/District columns only (no notes text read):
  - prefix typos where the district code matches the printed district (`WB/UDU` = Udupi, Karnataka; `JK/HAZ` = Hazaribagh, Jharkhand; …);
  - 2025 wk17 (`83738128151750661230.pdf`, p9, p15): `KT/CHI/…719` is printed beside Kerala / Ernakulam, and `UP/BAS/…735` beside Kerala / Malappuram;
  - 2025 wk20 (`46878165591752552468.pdf`): from p5 on, the UID column is shifted down by one row against the other columns (`GJ/MAH/2025/20/832` is printed beside Jammu and Kashmir / Baramulla).
  The parser follows the rule (state from the State column) and is correct. This is disclosed as README limitation 8. No repair (it would need a UID-repair rule and a re-score).
- Counts: quality clean 6902 / flagged 104; clean rows with empty state 0; row_id unique; records_717 780 rows, all clean, detection/notification blank in all; rules/llm 25 rows each, 7 actions each; ablation 25/25 cached, 0 parse failures, 97 spans kept, 0 rejected, cost_usd 0.0; coordinates 25/25 mapped, IRR uid 10/10.
- HOSTILE #11 on `WB-PAR-2026-3-76_e42c3d855a49172d.docx`: page-1 stamp red bold; detection/notification blank; 5 quoted ERA spans, all verbatim in action_text.
- Offline guard (HEAD version, 9 tests pass): TCP connect/connect_ex and DNS blocked, proxies dropped. P2, not fixed: UDP `sendto` without `connect` is not intercepted; nothing in the repo uses it.
- eval/: Wilson, κ (undefined → None), F1/macro-F1 (undefined actions excluded and counted), K1 alignment and verdict order, and the dirty check all match PREREG §1. Two gaps remain:
  - P1 (procedural): demotions are not rendered automatically. `render_docs.py` only substitutes numbers, and HANDOFF wrongly said it renders "the demoted sentence". HANDOFF now has the human verdict step.
  - P2: a K3 gold row whose uid aligns to a different parsed row than the A10 coordinate mapping gets no prediction and counts as wrong. IRR uid match 10/10 makes this unlikely.

### Non-frozen fixes (this commit)
- `explorer/timeline_card.html`: banner "Hand-verified from the bulletin pages (PDF pages 13–14) by Varun Bajpai on 2026-12-13." (Varun's attestation). Links to `#page=13` (table row) and `#page=14` (notes); footer updated. The agent rendered p14 to `/tmp/nipah_p14.png`. All three quotes are on p14 (the 4 Jan sentence starts at the foot of p13).
- `docs/README.src.md` (→ `make docs`):
  - the card is hand-verified, with both page links;
  - the eval-tests command now sets `PYTHONPATH=tools/offline_guard:.` (without it the guard is not loaded);
  - added limitation 8 (UID vs State column).
- `docs/SCRIPT.src.md` 0:37: "notes on the same page" → "notes for the same row" (the notes are on the next page).
- `AI_USAGE.md`: card verification is now pages 13–14; Zainab's labelling is marked in progress (it was stated as done).
- `PRIOR_ART_AUDIT.md`: the stale "human has not yet re-opened" header now matches `checked_by`; S·P·L is marked as added to README §02; open questions 4–5 are marked resolved (2–3 still open).
- `HOSTILE_CHECKLIST.md`: #13 now says 15 items (README §02 lists 15); #17 now says pages 13–14.
- `HANDOFF.md`: freeze steps now run `check_gt --k3` first, add the verdict read-out, and list the demotion rules as a human step before `make docs`.
- `ground_truth/ANNOTATION_GUIDE.md`: P1 ERA-name check marked done. This file is in SCORED_PATHS, so it is committed before the labels and the tag.

### Verification (real stdout, after fixes)
```
make verify-offline                       -> exit 0
  check-schema: 0 errors
  221 passed, 5 warnings in 2.06s          (tests/unit)
  10 passed, 1 skipped, 5 warnings         (explorer/tests)
  ablation-check: identical to committed outputs (timing ignored)
  eval --all: ... merged keys into outputs/numbers.json: k5_n_events; ground truth OK
  check-numbers: 0 errors, 11 pending (allowed) -> OK
  OK   README.md vs docs/README.src.md
  OK   demo/SCRIPT.md vs docs/SCRIPT.src.md
  demo: done in 0.20 s
pytest eval/tests                         -> 36 passed (exit 0)
make test-golden                          -> 32 passed (exit 0)
eval/audit_outputs.py                     -> audit_outputs: 0 invariant(s) violated (20 checked; exit 0)
eval/check_gt.py --k3                     -> check_gt: 3 problem(s) (exit 1: zainab_irr 0/10, k1_rows 0/15, k3_actions 0/15 pending)
HOSTILE #6 0 | #7 pdf 0, docx 0 | #8 0 | #16 0 and 0 | secret scan (tracked + history) 0
serve.py: /api/summary, /api/quality, /api/evidence?row_id=e42c3d855a49172d, /api/download/records_717.csv -> 200; Host: evil.example -> 403
headless Chrome, external DNS forced to fail: /, #/matrix, #/quality, #/records, timeline_card.html -> 0 console messages, 0 failed loads
outputs/*.json, outputs/*.csv, eval/RESULTS.md byte-identical before/after verify-offline
```

### Still open (humans), in order
1. Zainab commits `zainab_irr.csv`, `k1_rows.csv`, `k3_actions.csv` (and `k2_headers.csv`); `python3 eval/check_gt.py --k3` exits 0.
2. `make eval` → `git status --short` empty → `git tag v1.0-freeze` → `make score-holdout` → read the K1/K3 verdicts and the κ gate in RESULTS.md (HANDOFF "Demotions") → `make docs` → `make check-numbers` (strict) → commit, push with tags.
3. Fresh clone in `/tmp/ss-judge`, clean venv: `make verify-offline`.
4. HOSTILE #9: the Telangana figure in the README is from the 12 Dec bulletin. Re-check it within 24 h of submission. #15: the video.

## Plan B — holdout labels and freeze (2026-12-13, 17:20 IST; Claude in Varun's session; append-only)
**PREREG §0 / HANDOFF Plan B disclosure.**
- `v1.0-code-freeze` points at `8ba478b` on `main` (commit time 12:58 IST; a lightweight tag, so git keeps no separate tag time).
  Varun attests that it was tagged and pushed **before he opened any held-out PDF**. It locks the parser (`a/`, `scripts/`, `tools/`, `schema.json`)
  and the scored outputs (`outputs/`). PREREG's solo rule asks for labelling after `v1.0-freeze`. That tag can only come after
  the labels, because `make score-holdout` needs them inside the tagged commit, so `v1.0-code-freeze` takes the parser-freeze role.
- Since `v1.0-code-freeze`, `main` has one commit, `a5865ff`: a README link to the website. It changes only `README.md` and `docs/README.src.md`.
  `git diff --stat v1.0-code-freeze -- a scripts tools schema.json 'eval/*.py' outputs` printed nothing (run 17:15 IST).

**How the held-out labels were made: machine-drafted, then human-verified. This is a deviation, disclosed here.**
- `ground_truth/k1_rows.csv` (15 rows) and `ground_truth/k3_actions.csv` (15 rows × 7 actions) were labelled **solo by Varun under Plan B**.
  Per Varun, the cells were first transcribed by an AI tool from screenshots of the held-out PDF pages. Varun then checked them line by line against the source PDFs.
- This departs from PREREG ("Varun hand-labels"), HANDOFF Plan B ("no AI") and ANNOTATION_GUIDE line 4 ("never copied from `outputs/` or any model output").
  ANNOTATION_GUIDE line 5 requires a machine-drafted label file, even if later checked, to say so in `STATE.md` **and** `eval/RESULTS.md`.
  This entry covers STATE.md. `eval/RESULTS.md` is regenerated by `eval/eval.py` (frozen; "do not edit by hand"), so the RESULTS.md disclosure is an
  open human decision, raised after `make score-holdout`.
- Row 11 (`GJ/GAN/2026/41/1669`): the date labels are blank. Per Varun, the source PDF prints raw Excel serial integers (`46063` / `46275`), not dates, in those cells.
- `ground_truth/zainab_irr.csv` is **not labelled**: a single annotator, so κ is not computed and `k3_kappa` stays null (HANDOFF: K3 is "single annotator, κ not computed").
- Claude (Lane A) did not open, read, grep or print `k1_rows.csv`, `k3_actions.csv` or `zainab_irr.csv`, or any held-out page, in this session. Label status comes from `check_gt` counts only.

**Gates (real stdout, 17:15–17:19 IST)**
```
git diff --stat v1.0-code-freeze -- a scripts tools schema.json 'eval/*.py' outputs   -> (empty)
python3 eval/check_gt.py --k3 --allow-pending                                         -> exit 0
  OK      varun_irr.csv: 10 rows, 10/10 fully labelled, 0 blank required cells, 0 errors, 0 warnings
  PENDING zainab_irr.csv: 10 rows, 0/10 fully labelled, 110 blank required cells, 0 errors, 0 warnings
  OK      k1_rows.csv: 15 rows, 15/15 fully labelled, 0 blank required cells, 0 errors, 0 warnings
  OK      k3_actions.csv: 15 rows, 15/15 fully labelled, 0 blank required cells, 0 errors, 0 warnings
make eval                                                                             -> exit 0
  eval --all: wrote eval/RESULTS.md; merged keys into outputs/numbers.json: k5_n_events; ground truth OK
  (outputs/numbers.json unchanged; K1/K3 keys are filled only by make score-holdout)
```
Next: commit the labels, RESULTS.md and STATE.md → push → `git status --short` empty → `git tag v1.0-freeze` → `make score-holdout` → STOP for Varun's demotion review.

## Holdout scored + post-freeze docs (2026-12-13, Claude in Varun's session; append-only)
**Varun's attestation (verbatim, added at his request):** "I formally attest that the AI transcriber saw ONLY the 15 PDF page screenshots I
uploaded and never had access to `outputs/`, `a/`, or any parser rows; I checked the resulting 15 rows line-by-line against the source
PDFs after `v1.0-code-freeze` locked `8ba478b`."

**First (pre-registered) score**: `make score-holdout` at `v1.0-freeze` = `dc8cc19` (exit 0; "eval: holdout score recorded (first)").
```
K1 ours          100.0%  Wilson 95% CI [96.9%, 100.0%]  120/120  unmatched 0
K1 naive_default  72.5%  [63.9%, 79.7%]                  87/120  unmatched 0
K1 naive_tuned    22.5%  [16.0%, 30.8%]                  27/120  unmatched 7
Verdict: PASS: ours >= 0.95 and Wilson lower bound above best baseline upper bound
Per field (ours): uid, state, district, disease_raw, cases, deaths, date_start, date_reported: each 15/15
K3 rules macro-F1 0.988 (5/7 actions defined), accuracy 99.1% [94.8%, 99.8%]
K3 llm   macro-F1 0.800 (6/7 actions defined), accuracy 97.1% [91.9%, 99.0%], cost $0
K3 verdict: |ΔF1| = 0.188 ≥ 0.05
IRR: BLOCKED (zainab_irr.csv not labelled; k3_kappa null)   K2 hand check: BLOCKED (0 of 10)
```
**Demotion decisions (Varun, HANDOFF rules):** no K1 or K3 demotion. Limitations say "K3: single annotator, κ not computed" (the HANDOFF solo
wording, not PREREG's κ < 0.6 wording) and "K2: header extraction unverified".

**ANNOTATION_GUIDE line 5 (RESULTS.md disclosure) — deviation from the approved plan:** an appended "Human note (not generated)" in
`eval/RESULTS.md` would not survive. `eval/eval.py` (frozen) rewrites RESULTS.md whenever its content, ignoring the timestamp, differs
(`run_all`), so the next `make eval` / `make verify-offline` would delete the note and leave the tree dirty. `eval/` is also in `SCORED_PATHS`.
The note therefore lives in `docs/RESULTS_HUMAN_NOTE.md`, linked from README §Limitations 4, the README K1 row and AI_USAGE.md.

**Docs:** `docs/README.src.md` and `docs/SCRIPT.src.md` updated with the scored wording and caveats; `make docs`. AI_USAGE.md now carries the
Plan B solo-fallback record (who labelled what, how, the attestation, Row 11), replacing "in progress at the time of writing".

**Re-score #1 in `eval/holdout_scores.jsonl` is a test artifact, kept as written (the log is append-only).** Running
`pytest eval/tests` while HEAD was exactly `v1.0-freeze` made `test_holdout_cli_refuses_without_freeze_tag` (frozen test) call the
scoring CLI, which no longer refuses at the tag. It appended record #1 (12:00 UTC, same commit `dc8cc19`, K1 only, K1 values
identical to the first record) and then crashed on the test's dummy `--numbers` path, so `numbers.json` was not touched. The headline
is the FIRST record (11:50 UTC), as `eval.py` specifies. RESULTS.md shows #1 as "Post-freeze re-score #1 (NOT the headline)". The test
passes again once HEAD is past the tag. P2 for the record: this frozen test is not idempotent if run at the tag commit.

## Post-freeze judge run + HOSTILE #1–#17 (2026-12-13, 17:40 IST; Claude in Varun's session; append-only)
**HOSTILE #1: fresh clone of `https://github.com/MACVXACE/silentstates.git` into `/tmp/ss-judge`, clean venv, real stdout:**
```
$ git clone https://github.com/MACVXACE/silentstates.git /tmp/ss-judge
clone exit=0
HEAD 3533a09 | tags: v1.0-code-freeze v1.0-freeze | data/raw present: no
python 3.13.17
pip install -r requirements.txt exit=0 (26s)
No broken requirements found.
$ make verify-offline && make check-numbers
make verify-offline exit=0
check-schema: 0 errors
221 passed, 5 warnings in 6.48s
11 passed, 5 warnings in 2.97s
ablation-check: identical to committed outputs (timing ignored)
eval --all: wrote eval/RESULTS.md; merged keys into outputs/numbers.json: k5_n_events; ground truth OK
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/check_numbers.py --numbers outputs/numbers.json --docs docs/README.src.md docs/SCRIPT.src.md --allow-pending
  OK   docs/README.src.md: 0 errors, 0 pending placeholders, 56 literal numbers not in numbers.json (review)
  OK   docs/SCRIPT.src.md: 0 errors, 0 pending placeholders, 5 literal numbers not in numbers.json (review)
check-numbers: 0 errors, 0 pending (allowed) -> OK
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python3 scripts/render_docs.py --check
OK   README.md vs docs/README.src.md
OK   demo/SCRIPT.md vs docs/SCRIPT.src.md
demo: done in 0.23 s
make check-numbers (strict) exit=0
check-numbers: 0 errors, 0 pending -> OK
git status --short lines: 0
```
`/tmp/ss-judge` removed after the run. gh-pages site: `158b93d` (real scores, verify-offline pill, 01–04 steps); both live URLs HTTP 200, headless Chrome 1440/390 px: 0 errors, 0 failed, 0 external, 0 overflow, 0 banned phrases.

**HOSTILE_CHECKLIST #1–#17 (rechecked on `main` 3533a09)**
| # | Result | Evidence |
|---|---|---|
| 1 | PASS | fresh clone: verify-offline exit 0, strict check-numbers exit 0, status clean (above) |
| 2 | PASS | `make demo-offline` real 0.56 s |
| 3 | PASS | strict check-numbers: 0 errors, 0 pending (README/SCRIPT literals listed for review, unchanged policy) |
| 4 | PASS | first commit Sun 13 02:41; PREREG 03:14, SPLIT 03:15, varun_irr 03:16, all before a/parse.py 04:23 |
| 5 | PASS | v1.0-freeze = dc8cc195…; RESULTS.md "First (pre-registered) score — commit dc8cc195…" |
| 6 | PASS | banned-phrase grep over README, demo/, explorer/, docs/, AI_USAGE: 0 hits |
| 7 | PASS | tracked .pdf 0, .docx 0 |
| 8 | PASS | open [VERIFY]/[RE-CHECK]/[SNAPSHOT]/[confirm] tags: 0 |
| 9 | PASS (re-check before submit) | README cites the DPHFW bulletin of Sat 12 Dec; search at this time found no Sun 13 Dec update |
| 10 | PASS | matrix legend: "not evidence that the jurisdiction had no outbreak, or that it sent nothing to IDSP/IHIP" |
| 11 | PASS | records_717: 780/780 human_review_required, 0 with detection/notification filled |
| 12 | PASS | 9 limitation items incl. Kurnool with page link; K3 single annotator, K2 unverified added |
| 13 | PASS | PRIOR_ART_AUDIT search log 16 rows; README §02 names 15 |
| 14 | PASS | AI_USAGE: tools/models, lanes, human verification, LLM cost, Plan B label record + attestation |
| 15 | OPEN (human) | repo public (HTTP 200 logged-out); the video is not recorded yet |
| 16 | PASS | docs-check OK; `{{` count README 0, SCRIPT 0 |
| 17 | PASS | timeline card banner names Varun Bajpai, pages 13–14; no narrative-date extractor output |
