# a/parse.py — architecture spec (write code against this from H3; no code before)

Goal: beat `extract_tables()` by anchoring on UIDs and words, not ruling lines. The bulletins have broken or absent cell borders, chart pages full of rotated glyphs, and multi-line cells.

## Pipeline (one pure function per stage, each unit-tested in tests/unit)

**S0 — Page classification** `classify(page) -> header | chart | table | other`
- `header`: page 1 text matches `Reporting Status of States[-/]UT` (both variants).
- `chart`: >30% of chars have `upright == False`. The rotated axis labels show up as vertical letter soup ("A / cu / te"). Skip these pages.
- `table`: the column-header tokens {Unique, District, Disease, Cases, Deaths, Reporting, Status} appear, or the page has ≥1 UID match.

**S1 — Words** `pdfplumber.Page.extract_words(keep_blank_chars=False, use_text_flow=False, extra_attrs=["upright","size"])`
- Drop non-upright words.
- Keep x0, x1, top, bottom.

**S2 — Noise strip** (each removal sets `office_line_stripped`):
- `^\d{6,8}/\d{4}/O/O IDSP-NCDC$` (e-office stamp, e.g. `4746325/2026/O/O IDSP-NCDC`)
- `^File No\. T\d+/.*Computer No\. \d+\)?$`
- `^\d+\s*\|\s*P\s?a\s?g\s?e$` (page footers)
- `Tel No\. 23913148.*` and the NCDC address block.

**S3 — Column model**
- On pages with a header row, set column x-boundaries at the midpoints between header token clusters. Columns: UID | State | District | Disease | Cases | Deaths | Start | Reporting | Status | Comments.
- On pages without a header row, carry the previous page's boundaries forward.
- Sanity check: the Cases column is numeric in ≥80% of rows. Otherwise refit with a 1D x-gap clusterer (pure Python, no scikit-learn):
  ```
  xs = sorted(w["x0"] for w in words)
  gaps = sorted(((xs[i+1]-xs[i], i) for i in range(len(xs)-1)), reverse=True)
  cuts = sorted(i for _, i in gaps[:N_COLS-1])        # N_COLS = 10
  bounds = [(xs[i]+xs[i+1])/2 for i in cuts]           # column x-boundaries
  # assign: col = bisect.bisect_right(bounds, word_x_centre)
  # reject the refit if any column gets < 2 % of words; keep previous boundaries and flag the page
  ```

**S4 — Row anchoring on UID**
- Anchor regex, in column 0 only: `^[A-Z]{2}/[A-Z]{2,4}/20\d{2}/(\d{1,2}/)?\d{1,5}$` (A3: any 20xx year, because late-reported rows carry 2023 UIDs).
- **Malformed UIDs are kept, not dropped (A3):** a column-0 token matching `^[A-Z0-9]{2}/[A-Z]{2,4}/2` that still fails the anchor regex (after split repair) anchors a row with `uid = null` + `uid_unparsed`. Corpus case: Wk 26 2025 prints Odisha as `0R/…` (zero-R), 6 rows. S0 uses the same prefix, so such pages still classify as `table`.
- The week segment is optional. When it's missing (Kerala), set `uid_missing_week_segment`.
- **Split repair:** if a column-0 token matches the UID prefix with trailing digits, and the next column-0 token in the same row band is `^\d{1,3}$`, concatenate them.
  - `AS/LAK/2025/26/11` + `15` → `AS/LAK/2025/26/1115`
  - `AP/CHI/2025/26/110` + `9` → `AP/CHI/2025/26/1109`
  - Set `uid_split_repaired`.
- **Row band:** from this UID's `top` to the next UID's `top` (or page bottom). Assign words to columns by x-centre.

**S5 — Cell repair**
- **Dates:** join the cell's tokens with no separator, then match `^(\d{2})[-/.](\d{2})[-/.](\d{4})$`.
  - Fixes `05/12/2`+`025` and `03-03-`+`2026` (`date_split_repaired`).
  - `/` separator → `date_format_slash`.
  - Validity window: [week_start − 400 d, week_end + 14 d]. Outside it → `date_unparsed`, keep `_raw`.
  - Never read dates from the Comments column (it contains `21.10.25`-style lab dates).
- **Numbers:** `^\d+$` → int (`00` → 0). Anything else → `cases_unparsed` / `deaths_unparsed`.
- **State:** join tokens ("Andhra" + "Pradesh"), then exact match → rapidfuzz ≥ 90 against the 36-name enum (`state_fuzzy_matched`). If neither matches → `state_unresolved`.
  - **Never infer state from the UID prefix:** `AP/` appears for both Andhra Pradesh (`AP/ANA/…`) and Arunachal Pradesh (`AP/PAP/…`, `AP/EAS/…`).

**S6 — Section split** (`current_week` vs `late_reported`)
- Detect section headings by case-insensitive substring on lines spanning more than 50% of the page width.
- `[VERIFY BY HAND BEFORE H1]`: open one 2025 and one 2026 bulletin and record the exact late-section heading text in `tests/golden/README.md`.
- Rows inherit the most recent heading above them in reading order across pages.
- A row before any heading → `section_ambiguous`.

**S7 — Combined bulletins**
- Parse week labels from page 1/2 (`48th Week`, `49th Week`; `6th Week`, `7th Week`) and the date range `(dd Month yyyy to dd Month yyyy)`.
- Set `epi_week_first` / `epi_week_last` and `combined_bulletin`.
- Per-row week = the UID week segment when present, else `epi_week_last`.
- **Authority:** the cover-page date range decides the bulletin's week(s), never a page heading alone. Set `combined_bulletin` only when the cover range spans more than one ISO week. As of A2, no bulletin in the 145-file corpus has a multi-week cover range (`epi_week_first == epi_week_last` everywhere). The fields stay in the schema for robustness.
- **Edge case, leftover heading (Wk 49 2025, `…/86962910081768972316.pdf`):** this is **not** a combined bulletin. The cover range is 1–7 Dec 2025, and page 1 and the map say 49th week. But the page-2 heading says "reported in the 48th week 2025", which looks like a heading left over from the previous week's template. A cover-vs-page-2 week mismatch like this must not set `combined_bulletin` or change `epi_week_first`/`epi_week_last`.

**S8 — Header extraction (page 1)**
- `States[-/]UT.?s\s+Submitted outbreak report\s*\(\s*including NIL report\s*\)\s*(\d+)` and `Submitted\s*.NIL.\s*outbreak report\s*(\d+)`.
- `header_label_variant` from the separator found. Missing → `header_present = false`.

**S9 — Emit**
- interval = `date_reported − date_start`.
- < 0 → `interval_negative`; > 60 → `interval_gt_60d`.
- `quality` from the BLOCKING set in schema.json.
- `page_anchor = pdf_url + "#page=" + page`.

## Golden pages (tests/golden, pinned by sha256; dev set, excluded from K1 sampling)
1. Wk 49 2025 (`…/86962910081768972316.pdf`): cover-vs-page-2 leftover-heading edge case (page 2 says 48th week; cover range and page 1 say 49th). Expect `epi_week_first == epi_week_last == 49` and no `combined_bulletin`. Also the Raichur `05/12/2`+`025` date.
2. Wk 7 2026 (`…/97147592791774331421.pdf`): cover range 9–15 Feb 2026, a single week. A2 found no 6th-week label on pages 1–2. Hand-check the UID week segments in A4 before treating it as combined.
3. Wk 26 2025 (`…/34745966901755506823.pdf`): `AS/LAK/2025/26/11`+`15`; `AP/CHI/2025/26/110`+`9`; header variant `Comments/ Action Taken`.
4. Wk 2 2026 (`…/84687716011771571627.pdf`): e-office stamp lines inside the table.
5. Wk 3 2026 (`…/24052485791772688905.pdf`): `AP/PAP/…` Arunachal row (UID-prefix trap); Nipah row; header counts.
Plus outlier fixture: Kurnool Wk 38 2025 (203-day row) → must come out `flagged` with `interval_gt_60d`, never dropped. `[VERIFY BY HAND BEFORE H1: URL + page]`
