# AI_USAGE.md — how AI was used in SilentStates

Updated 2026-12-13 covering Lane A, Lane B, the integration pass, and the K3 LLM ablation.

## Tools and models
| Where | Tool / model | Used for |
|---|---|---|
| Lane A (`a/`, `scripts/`, `tests/`, `tools/`) | Claude Code (`claude-opus-5-5`) + Gemini (review/planning), directed and run locally by Varun on macOS | Drafting and testing corpus fetcher, PDF parser (`a/parse.py`), filing matrix, 7-1-7 pre-filler (`a/fill_717.py`), ablation harness (`a/llm_arm.py`), offline guard, schema/number validators |
| Lane B (`eval/`, `explorer/`, docs) | Claude Code (`claude-opus-5-5`) with shell, web search, and web fetch, directed by Zainab | Evaluation harness (`eval/`), pdfplumber baselines, 20-invariant output audit, static matrix and local explorer web app (`explorer/`), prior-art search log, initial docs |
| Integration pass (13 Dec 2026) | Claude Code (`claude-opus-5-5`) + Gemini (pre-freeze code/claim audit) | Proxy-safe loopback offline guard, `/api/evidence` A9 wiring, doc rendering (`scripts/render_docs.py`), second-machine reproduction (`eval/REPRODUCE.md`), draft `explorer/timeline_card.html` |
| K3 LLM ablation arm (`a/llm_arm.py`, `make ablation-live`) | Google Gemini API `gemini-3.5-flash-lite` (temperature 0, fixed prompt SHA-256 `016f157d10e2...`) | Classifying 7 early-response actions on the 25 `SPLIT.md` coordinates (175 decisions), cached in `outputs/llm_cache.jsonl` for offline replay |

## What AI drafted
- **Lane A:** `a/fetch.py`, `a/parse.py`, `a/matrix.py`, `a/numbers.py`, `a/demo.py`, `a/era_rules.py`, `a/fill_717.py`, `a/llm_arm.py`, `scripts/check_schema.py`, `scripts/check_numbers.py`, `scripts/draw_split.py`, `scripts/render_docs.py`, `tools/offline_guard/sitecustomize.py`, `tests/unit/*`, `tests/golden/test_golden_pages.py`.
- **Lane B & Integration:** `eval/*`, `explorer/*` (matrix builder, local server, single-page app, synthetic demo bulletin, tests, draft `timeline_card.html`), `ground_truth/ANNOTATION_GUIDE.md`, blank coordinate templates, `ground_truth/k5_external.csv` (WHO DON593 quotes), `PRIOR_ART_AUDIT.md`, `docs/*.src.md`, `README.md`, `demo/SCRIPT.md`, `eval/REPRODUCE.md`.
- **Retired:** an exploratory narrative-date extractor was built and removed on 13 Dec 2026 (commit history preserved). It showed unevaluated output on real rows and read notes text outside DEV; full exposure hashes are disclosed in `STATE.md`.

## What AI did NOT do
- **Zero reference labels:** No AI created, edited, or scored any ground-truth label (`varun_irr.csv`, `zainab_irr.csv`, `k1_rows.csv`, `k3_actions.csv`, `k2_headers.csv`). All labels are human-read from the source PDFs.
- **No held-out PDFs opened by AI:** Held-out evaluation pages were never opened by Lane A or Lane B agents.

## What humans ran and verified
- **Varun:** Hand-labelled `ground_truth/varun_irr.csv` (10 IRR rows) before `a/parse.py` existed; ran `make fetch`, `make parse`, `make matrix`, `make forms`, `make ablation-live`, and `make verify-offline` locally; opened and verified prior-art links (`PRIOR_ART_AUDIT.md §5`) and the West Bengal Nipah `.docx` form; hand-verified `explorer/timeline_card.html` against PDF pages 13–14 (table row on 13, notes and all three dated quotes on 14) on 2026-12-13; the AI agent rendered page 14 and printed the page text next to the card's quotes for that check.
- **Zainab:** Independent blind human labelling (`zainab_irr.csv`, `k1_rows.csv`, `k3_actions.csv`, `k2_headers.csv`; in progress at the time of writing: `python eval/check_gt.py --k3` reports the label status) and review of `PRIOR_ART_AUDIT.md` / `k5_external.csv`.
- **Reproducibility:** Second-machine reproduction confirmed 145/145 PDF SHA-256 matches, 32/32 golden tests on real PDFs, and byte-identical re-parse of all committed CSV outputs (`eval/REPRODUCE.md`).

## Blinding disclosure
- One sentence of notes text from a row at a likely held-out K1/K3 coordinate (`ec6da44708c58b3d`) was printed during a debugging pass of the now-retired exploratory script. Neither `a/parse.py` nor `a/era_rules.py` was modified afterwards, and no human labeller saw it. Full hashes of all exposed rows/bulletins are logged in `STATE.md`.

## LLM cost (K3 ablation, `outputs/ablation.json`)
- **Actual spend:** USD 0.00 (Gemini API free tier; 25/25 rows cached, 0 parse failures, 97 verbatim spans kept / 0 rejected).
- **Published list-price estimate:** USD 0.0049 for 12,616 input tokens and 9,124 output tokens (reference rate USD 0.10 / 0.40 per 1M in/out; hard cap USD 5.00).
