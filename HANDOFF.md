# HANDOFF.md — Lane A (A12), 13 Dec 2026

**State of Lane A.** Everything below comes from STATE.md entries, with their pasted stdout.

| Ticket | Output | Re-check command |
|---|---|---|
| A1 | offline guard, schema validator | `make check-schema test-unit` |
| A2 | `data/manifest.csv`: 145 bulletins, sha256-pinned (64 on Drive) | `make fetch` (network) |
| A3–A5 | `a/parse.py` → `outputs/outbreaks.csv` (7,006 rows) + `week_headers.csv` (145) | `make parse` (needs data/raw); byte-identical on a second machine (`eval/REPRODUCE.md`) |
| A6 | filing matrix (5,220 cells), errata, interval outliers | `make matrix` |
| A7 | `a/demo.py`, `scripts/check_numbers.py`, `a/numbers.py` | `make demo-offline` |
| A8 | Gate 2: fresh-clone offline verification | `make verify-offline` |
| A9 | `a/fill_717.py` → `outputs/records_717.csv` (780 drafts; .docx gitignored) | `make fetch && make forms` |
| A10 | `a/llm_arm.py`: rules vs LLM on the 25 SPLIT rows, cache committed | `make ablation-check` (offline replay, writes nothing) |
| A11 | `numbers.json`, `eval/RESULTS.md` | `make numbers eval` |

**Do not touch before the freeze:**
- `a/`, `scripts/`, `tools/`, `schema.json`, `eval/PREREG.md`, `ground_truth/SPLIT.md`;
- the scored outputs (see `SCORED_PATHS` in `eval/eval.py`).

After the labels are committed there are no commits under `a/`, `scripts/` or `tools/`.

**Freeze (Varun):**
```bash
git status --short                                   # must be empty
python3 eval/check_gt.py --k3                       # must exit 0 (all labels complete) before tagging
git tag v1.0-freeze && make score-holdout && make check-numbers
grep -n "Verdict\|K3 verdict\|Gate:" eval/RESULTS.md  # read the PREREG §1 verdicts (see below) BEFORE make docs
make docs                                            # fills the scored values into README/SCRIPT (it does not apply demotions)
git add eval/RESULTS.md eval/holdout_scores.jsonl outputs/numbers.json README.md demo/SCRIPT.md
git commit -m "Score holdout at v1.0-freeze"
git push origin main --tags
```

**Demotions are a human step.** `scripts/render_docs.py` only substitutes numbers. If `eval/RESULTS.md` says:
- K1 `DEMOTED: ours < 0.90`: move K1 to LIMITATIONS with the error taxonomy (PREREG §1), in `docs/README.src.md` and `docs/SCRIPT.src.md`.
- K1 `DEMOTED: delta < 10 pp or CIs overlap`: say "comparable to a tuned baseline" in the sources, and lead with the World delta.
- `Gate: κ < 0.6`: say "action labels are not reliable enough to score" in the sources, not the two F1 values.
- K3 `no meaningful difference`: say "no meaningful difference; we ship rules (free, deterministic)".

Then `make docs check-numbers docs-check`, and commit the sources together with the rendered files.

**Known limits Lane A carries into the submission:**
- the parser is rule-based;
- extraction accuracy is unknown until K1 is scored;
- the 7-1-7 drafts leave detection and notification blank by design;
- the K3 LLM arm cost USD 0 on the free tier (list-price estimate USD 0.0049).
