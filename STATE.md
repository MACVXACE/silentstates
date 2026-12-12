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

## Next
- A2: `a/fetch.py` → `data/manifest.csv` + `data/raw/` (PDFs + 7-1-7 template).
- Then STOP for P3 (`ground_truth/SPLIT.md` + `ground_truth/varun_irr.csv`). `a/parse.py` must not exist before P3 is committed.

## Open risks
- `schema.json` and `eval/PREREG.md` are untracked and get committed in P3. Until then, `make check-schema` fails on a fresh clone because `schema.json` is missing.
- `errata.csv` and `interval_outliers.csv` have no schema def mapping yet, so check-schema SKIPs them. Decide in A6.
