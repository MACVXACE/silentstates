# CLAUDE.md — SilentStates (Blind Spot Hackathon, Dec 12–13 2026)

## What this repo is
Parses India's public IDSP weekly outbreak PDFs (2024–26) into page-linked rows, a 36-jurisdiction filing matrix, and 7-1-7 Assessment Tool pre-fills. Contract: `schema.json` v1.2.1 (frozen; only additive optional fields). Metrics: `eval/PREREG.md` (frozen).

## Lanes (hard isolation)
- **Lane A (Varun):** writes only `a/`, `tests/`, `tools/`, `scripts/`, `Makefile`, `data/manifest.csv`.
- **Lane B (Zainab):** writes only `ground_truth/`, `eval/`, `explorer/`, `demo/`, `README.md`, `PRIOR_ART_AUDIT.md`, `AI_USAGE.md`.
- **Lane A agents NEVER open, read, grep, or print** `ground_truth/k1_rows.csv`, `ground_truth/k3_actions.csv`, or `ground_truth/zainab_irr.csv`. Never open the held-out pages listed in `ground_truth/SPLIT.md`.
- Held-out scoring runs only via `make score-holdout` at the `v1.0-freeze` tag. The first score is never overwritten.

## Workflow
- One slice at a time: failing test → implement → run the ticket's pass command → paste the real stdout into `STATE.md` → commit.
- After every slice: **UNIFY** (update `STATE.md`: done / next / risks / schema version), push, then `/clear`.
- A ticket is not done without pasted stdout. No "should work".
- Everything except `make fetch` and `make ablation-live` runs under the offline guard (`SILENTSTATES_OFFLINE=1`). `make verify-offline` must stay green on a fresh clone.
- Never commit raw PDFs or the official .docx template. `data/raw/` is gitignored.

## Allowed dependencies (nothing else without a STATE.md entry)
`pdfplumber`, `pymupdf`, `pandas`, `openpyxl`, `python-docx`, `jsonschema`, `pytest`, `requests`, `python-dateutil`, `rapidfuzz`. Standard library otherwise. No scikit-learn. The LLM client for `a/llm_arm.py` is used only in `make ablation-live`.

## Parsing rules that must never regress
- State comes from the State column only. `AP/` is used for both Andhra Pradesh and Arunachal Pradesh.
- Never read dates from the Comments column.
- Flagged rows are kept, never dropped; headline numbers use `quality == "clean"` only.
- `detection_separable` is always `false`; forms leave detection and notification blank and say "human review required".

## Zero-hallucination and wording rules
- No number appears in README, SCRIPT or narration unless it is in `outputs/numbers.json` (`make check-numbers`).
- No fact without a source in `PRIOR_ART_AUDIT.md` or README. Unverified → tag `[VERIFY]` or delete.
- **Banned phrases:** "did not report", "silent state", "failed to report", "detection delay", "meeting 7-1-7", "release delay", "weeks late".
- **Required phrasing:** "had no filing in India's only public national outbreak bulletin". Empty matrix cells = "no outbreak listed".
- Never add the header-derived count to the matrix-derived count.
- IHIP completeness (78.31% S / 82.01% P / 83.40% L) is published by NCDC; never claim no completeness data exists.

## Added 13 Dec
- `docs/*.src.md` are the sources of `README.md` and `demo/SCRIPT.md`. Edit the sources, never the rendered files, then run `make docs`.
- Narrative-date work belongs to the pre-registered milestone study (`eval/milestones/`, Lane B, SILENTSTATES_ENDGAME_BRIEF §6). Only DEV-frame text may be read before its rules freeze. Never print notes text from another frame.
