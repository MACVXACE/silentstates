# Relay playbook (H0 = Sat 23:30 IST)

**Protocol for every ticket:**
1. Write the failing test first.
2. Implement.
3. Paste the pass command's real stdout into STATE.md.
4. Commit.

At each **UNIFY** line: update STATE.md (done / next / open risks / schema version), push, `/clear`.
No ticket is "done" without pasted stdout.

## Pre-kickoff (research window, no production code)
| ID | Owner | By | Task | Done when |
|---|---|---|---|---|
| P1 | Varun | 23:30 | Hand-verify the remaining tags (late-section heading, Kurnool page, Wk 3 2026 header numbers, 7 ERA names vs tool v.2, template licence, BMJ data-availability statement) | each tag replaced or claim deleted |
| P2 | Varun | 01:30 | Wayback snapshot of the IDSP index + screenshot | URL in STATE.md |

## Post-kickoff setup (H0:00–H2:00, 23:30–01:30). Order matters: the manifest must exist before the split
| ID | Box | Files | Pass command |
|---|---|---|---|
| A1 | 25m | repo init, CLAUDE.md, Makefile, tools/offline_guard/sitecustomize.py, scripts/check_schema.py, tests/unit/ | `make check-schema && make test-unit` |
| A2 | 35m | a/fetch.py → data/manifest.csv + data/raw/ (PDFs + 717_assessment_tool_v2.docx) | `make fetch && [ $(wc -l < data/manifest.csv) -ge 140 ] && ls data/raw/717_assessment_tool_v2.docx` |
| P3 | 60m | Commit eval/PREREG.md, schema.json, ground_truth/SPLIT.md (seeded draw from the manifest + sha256), then ground_truth/varun_irr.csv (10 rows, blind, labelled from the PDFs) | `git log --oneline -- a/parse.py` is empty AND all four files are committed |

## Varun — Shift 1 (H3–H8, 02:30–07:30) → Gate 2
| ID | Box | Files | Pass command |
|---|---|---|---|
| A3 | 50m | a/parse.py S0–S2 + S4–S5 pure functions | `pytest tests/unit -q` (UID/date repair, office strip, AP trap) |
| — | | **UNIFY + /clear (H4:30, 04:00)** | |
| A4 | 60m | a/parse.py S3, S6–S9 | `make test-golden` → 5/5 + Kurnool flagged |
| A5 | 40m | full corpus → outputs/outbreaks.csv, week_headers.csv | `make parse && make check-schema` (0 errors); STATE.md: rows_total, % flagged |
| — | | **UNIFY + /clear (H6:10, 05:40)** | |
| A6 | 35m | a/matrix.py → filing_matrix.csv, errata.csv, interval_outliers.csv | `make matrix && make check-schema && test -s outputs/interval_outliers.csv` |
| A7 | 25m | a/demo.py, outputs/numbers.json stub | `time make demo-offline` < 10 s |
| A8 | 20m | Gate 2 | `make verify-offline` green on a fresh clone in /tmp |
| — | | **UNIFY + /clear (H8, 07:30)** | |

## Varun — Shift 2 (H8:30–11:30, 08:00–11:00)
| ID | Box | Files | Pass command |
|---|---|---|---|
| A9 | **60m hard** | a/fill_717.py → records_717.csv + .docx (official template from data/raw; if missing or invalid, fall back to the labelled v2 replica) | `make forms`; open one .docx; WB Nipah form present; detection/notification blank; "human review required" on page 1. At 60m, ship CSV-only. |
| A10 | 60m | a/llm_arm.py (rules + LLM, temp 0, cache) | `make ablation-live` once (≤ $5), then `make ablation` offline replay green |
| A11 | 40m | full run + numbers.json + offline pack | `make all && make verify-offline` |
| A12 | 20m | HANDOFF.md, push | Zainab acknowledges in STATE.md, or the solo flag is set |

## Zainab — Shift 1 (H5:30–8, 05:00–07:30). Writes only to ground_truth/ eval/ explorer/ demo/ README.md PRIOR_ART_AUDIT.md
| ID | Box | Pass command |
|---|---|---|
| B1 | 50m | Label the 15 held-out rows from SPLIT.md → ground_truth/k1_rows.csv; label varun_irr rows blind → zainab_irr.csv. `python eval/check_gt.py` |
| B2 | 40m | eval/baseline_naive.py, both arms → outputs/naive_*.csv. `python eval/baseline_naive.py --check` |
| B3 | 60m | eval/eval.py: Wilson CIs, per-field, κ. `python eval/eval.py --selftest` (synthetic fixtures) |

## Zainab — Shift 2 (H8:30–13:30, 08:00–13:00)
| ID | Box | Pass command / done when |
|---|---|---|
| B4 | 45m | K3 labels: 105 decisions in k3_actions.csv. `python eval/check_gt.py --k3` |
| B5 | 90m | explorer/matrix.html: one page, 36 rows × weeks, three colours, legend reads "no outbreak listed ≠ did not report"; Wk 3 2026 annotation; works from file://. Opens offline in Chrome |
| B6 | 45m | PRIOR_ART_AUDIT.md: 12 searches with date, query, hits, delta |
| B7 | 60m | README.md (from README_TOP.md) + demo/SCRIPT.md with {{placeholders}}. `make check-numbers` |
| B8 | 30m | AI_USAGE.md: tools, models, what AI wrote, what humans checked |

## Phase 3 — Adversarial revision (H13:30–16:30, 13:00–16:00)
1. **13:00** Fresh read-only `silent-failure-hunter` on a/ (prompt: "find any path where a row is dropped, mis-assigned to a state, or marked clean when wrong"). Fix only P0/P1.
2. **13:45** Fresh `code-reviewer` on eval/ (prompt: "find leakage between golden pages, IRR rows and held-out rows; find metric bugs").
3. **14:30** Wording grep, which must return zero hits:
   `grep -RniE "did not report|silent state|failed to report|detection delay|meeting 7-1-7|release delay|weeks late" README.md demo/ explorer/`
4. **14:45** Bloat cut: delete anything that `make verify-offline` doesn't reach.
5. **15:15** Fresh-clone run in a clean venv: `make verify-offline`.
6. **15:45** `git tag v1.0-freeze && make score-holdout && make check-numbers`. Commit RESULTS.md. Push the tag.
**Gate 3 (16:00 IST):** after this, only documentation commits that pass check-numbers.

## Solo-fallback triggers
| Time | Zainab status | Action |
|---|---|---|
| H6 (05:30) | not online | Varun keeps A-lane. B1 is deferred: the 15 held-out rows stay unopened until freeze. |
| H8 (07:30) | not online | Varun writes B2 in A8's slot (baseline_naive, 25 min). Cut A7 polish. |
| H11:30 (11:00) | not online | Cut B5 to a static PNG of the matrix. README is built from README_TOP.md. K3 κ → LIMITATIONS ("single annotator"). Varun labels the held-out rows after the v1.0-freeze tag (16:00), then runs score-holdout. |
| Any time she joins | online | She reads STATE.md, takes the earliest open B-ticket, and stays in her directories. If she joins after Varun has opened the held-out pages, the IRR is reported as "post-hoc". |
