# Reproduction run: 13 Dec 2026 (second machine)

**Purpose:** check that the committed outputs follow from the pinned source PDFs and the committed code, on a machine other than the one that produced them.

**Setup:**
- Python 3.13, Linux, `requirements.txt`.
- The 145 bulletin PDFs copied from Varun's `data/raw/` (no network fetch).
- Every command run with `SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:.`.

**Results:**

| Check | Command | Result |
|---|---|---|
| Source integrity | sha256 of every PDF vs `data/manifest.csv` | 145 / 145 match |
| Golden-page tests on the real PDFs | `make test-golden` | 32 passed |
| Full re-parse | `python -m a.parse --raw data/raw --manifest data/manifest.csv --out /tmp/reparse` | 7,006 rows, 145 headers, 0 duplicate row_ids, about 2 minutes |
| Rows reproduce | `cmp outputs/outbreaks.csv /tmp/reparse/outbreaks.csv` | byte-identical |
| Headers reproduce | `cmp outputs/week_headers.csv /tmp/reparse/week_headers.csv` | byte-identical |
| Matrix reproduces | `python -m a.matrix --in /tmp/reparse --out /tmp/reparse`, then `cmp` | `filing_matrix.csv`, `errata.csv` and `interval_outliers.csv` byte-identical |

**What this does and does not show:**
- **It shows** that the pipeline is deterministic, and that the committed outputs are what the committed code produces from the pinned PDFs.
- **It does not** measure extraction *accuracy*. That is K1, scored once on held-out human labels at `v1.0-freeze` (`eval/PREREG.md`).

The parser's own layout log for the run:
```
headers: present 145/145 (100.0%); consistency consistent=145
layout: headers=288, headers_repaired_by_borders=1, headers_rejected=0, pages_ruled=2956, pages_unruled=0, pages_refit=0,
        pages_refit_rejected=3, pages_without_column_model=0, continuations=721, late_heading_found=140,
        rows_late_without_reporting_col=770
```
