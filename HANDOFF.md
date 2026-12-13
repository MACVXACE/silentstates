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

**Freeze (Varun).** Plan A: Zainab's labels arrive by 13:45 IST (go/no-go for Plan B; moved from 14:15 because solo labelling takes about 95 min).
```bash
git pull && python3 eval/check_gt.py --k3            # Plan A gate: exit 0 (IRR, K1 and K3 labels complete)
make eval                                            # writes eval/RESULTS.md (κ, K2 hand check) + merges numbers.json
git add ground_truth/ eval/RESULTS.md outputs/numbers.json STATE.md
git commit -m "Labels (Zainab, no AI) + make eval before freeze" && git push
make verify-offline && git status --short            # exit 0, and status must print nothing
git tag v1.0-freeze && make score-holdout            # STOP here: read the verdicts before rendering anything
grep -n "Verdict\|K3 verdict\|Gate:\|BLOCKED" eval/RESULTS.md   # PREREG §1 verdicts; apply demotions (below)
make docs && make check-numbers && make docs-check   # strict: 0 pending
# AI_USAGE.md: replace "in progress at the time of writing" with the final label status (who labelled what)
git add eval/RESULTS.md eval/holdout_scores.jsonl outputs/numbers.json README.md demo/SCRIPT.md docs/ AI_USAGE.md STATE.md
git commit -m "Score holdout at v1.0-freeze" && git push origin main --tags
```
The labels and the `make eval` outputs are committed **before** the tag, so the tagged commit holds the labels it is
scored on. (`score-holdout` refuses on any change under `ground_truth/`, `a/`, `scripts/`, `eval/` code or the scored
outputs; it ignores `eval/RESULTS.md`, and `outputs/numbers.json` is not a scored input.)

**Plan B (solo, triggered at 13:45 IST if the labels are not in; PLAYBOOK solo fallback, PREREG §0 "Varun labels them after the freeze").**
**PREREG §0 disclosure (log in STATE.md when Plan B runs):** `v1.0-code-freeze` locks the parser and the scored outputs
before Varun opens any held-out PDF. It plays the role of PREREG's parser freeze, because `make score-holdout` requires
the labels inside the commit tagged `v1.0-freeze`, so that tag can only come after the labels.
```bash
git status --short && make verify-offline            # clean tree, exit 0
git tag v1.0-code-freeze && git push origin v1.0-code-freeze   # parser + outputs locked BEFORE any holdout PDF is opened
# Varun labels k1_rows.csv + k3_actions.csv from the PDFs (ANNOTATION_GUIDE.md), no AI, no outputs/ open
python3 eval/check_gt.py --k3 | grep -E "k1_rows|k3_actions"   # Plan B gate: both lines OK (zainab_irr stays PENDING)
git diff --stat v1.0-code-freeze -- a scripts tools schema.json eval/*.py outputs   # must print nothing
make eval
git add ground_truth/ eval/RESULTS.md outputs/numbers.json STATE.md
git commit -m "Holdout labels (Varun, solo, after v1.0-code-freeze, no AI)" && git push
git status --short                                   # must print nothing
git tag v1.0-freeze && make score-holdout            # STOP: read verdicts; κ is not computed (single annotator)
```
Then continue as in Plan A from `grep -n "Verdict…"`. Solo-specific doc edits: K3 is "single annotator, κ not
computed" in LIMITATIONS (PLAYBOOK solo row). Strict `make check-numbers` passes with `k3_kappa` null, because no doc
placeholder uses it, so this sentence is a human step. AI_USAGE.md then says Varun labelled the holdout after
`v1.0-code-freeze` and that `zainab_irr.csv` was not labelled.

**Video (HOSTILE #15).** Rehearse now; record the final 2:30 video only after `make score-holdout` and `make docs`, so the scored
K1/K3 values (or the demoted wording) are on screen. A recording that says "pending" is a rehearsal, not the submission.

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
