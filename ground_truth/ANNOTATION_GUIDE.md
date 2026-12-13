# ground_truth/ANNOTATION_GUIDE.md — how reference labels are made (Lane B)

These labels are the reference for K1 (extraction) and K3 (early-response actions) in `eval/PREREG.md`.
They must be made **by a human reading the PDF page**, never copied from `outputs/` or any model output.
A label file that was machine-drafted, even if later checked, must say so in `STATE.md` and in `eval/RESULTS.md`.

## Files and who fills them
| File | Rows | Who | Blind to |
|---|---|---|---|
| `varun_irr.csv` | 10 IRR coordinates | Varun (done, P3) | parser (labelled before `a/parse.py` existed) |
| `zainab_irr.csv` | the same 10 IRR coordinates | second annotator | `varun_irr.csv` and all parser outputs |
| `k1_rows.csv` | 15 holdout coordinates, 8 K1 fields | Zainab only | parser outputs for those PDFs |
| `k3_actions.csv` | the same 15 holdout coordinates, uid + 7 actions | Zainab only | rules/LLM predictions |
| `k2_headers.csv` | 10 seeded bulletins (`eval/k2_sample.py`) | Zainab | `outputs/week_headers.csv` |
| `k5_external.csv` | ≤ 5 rows with an independent dated public source | anyone; each row quotes its source | — |

Templates with coordinates already filled are created by `python eval/check_gt.py --write-templates` (never overwrites).
Lane A never opens `k1_rows.csv`, `k3_actions.csv` or `zainab_irr.csv`, and never opens the held-out pages (CLAUDE.md).

## Finding the row
Open the PDF at `page` (1-based, as printed by a PDF viewer). Count UID-bearing table rows top-down on that page; the
labelled row is the `k`-th. A row that continues from the previous page counts on the page where its UID is printed.
If the page has fewer than `k` UID rows, use k' = ((k − 1) mod n) + 1 and write n in `n_human` (SPLIT.md wrap rule).

## K1 fields (8)
| Field | Write | Notes |
|---|---|---|
| `uid` | exactly as printed, without spaces | Rejoin a UID the PDF splits across lines. Keep source typos (`0R/…`). |
| `state` | the canonical name from `schema.json` `jurisdiction` enum | From the State column only, never the UID prefix (`AP/` = Andhra **and** Arunachal). |
| `district` | as printed | Keep the source spelling (`24 Paraganas North`). |
| `disease_raw` | as printed | Do not map to a disease ontology. |
| `cases`, `deaths` | integer as printed | Blank only if the PDF cell is blank. **Blank ≠ 0.** Non-numeric text (`1 (Clade I)`): copy it; the checker warns. |
| `date_start` | ISO `YYYY-MM-DD` | From "Date of start of outbreak" only. Day-first source dates. |
| `date_reported` | ISO `YYYY-MM-DD`, or blank | Blank for late-reported rows (that table has no Date of Reporting column) or a blank cell. **Never read dates from Comments.** |

Blank dates and counts are legitimate values, so the checker cannot tell "not yet labelled" from "blank in the source".
Fill a row in one sitting and re-run `python eval/check_gt.py` after each row.

## K3 actions (7 per row; `1` = evidenced_in_text, `0` = not_evidenced)
Read the **Comments/Action taken** cell only. Mark `1` only if the text states the action was taken or is under way;
a recommendation or plan is `0`. Do not infer an action from the disease or status.
| Id | Evidence that counts |
|---|---|
| ERA1_investigate_or_deploy | RRT/team visited, investigated, house-to-house survey, active case search |
| ERA2_epi_analysis_risk_assessment | line list analysed, epi curve, risk assessment, source identified by analysis |
| ERA3_lab_confirmation | samples collected/sent/tested, lab result reported |
| ERA4_case_mgmt_ipc | patients treated/admitted/referred, isolation, infection prevention measures |
| ERA5_community_countermeasures | chlorination, vector control, fogging, vaccination, prophylaxis, water/food source closed |
| ERA6_risk_comm_engagement | health education, awareness, IEC, community meetings |
| ERA7_coordination_mechanism | coordination with other departments/agencies, meetings of a committee, joint team |

These seven names follow `schema.json` (`form_717.early_response_actions`). Lane A's P1 task is done: the
official 7-1-7 Assessment Tool v.2 milestone table rows 5–11 match ERA1–ERA7 verbatim and in order (template
sha256 `65a87447…`; STATE.md "P1"), and `a/fill_717.py:template_ok()` re-checks this on every `make forms`.
Do not rename columns silently (that is a schema change for both lanes).

## Integrity rules
- Do not open `outputs/outbreaks.csv`, `outputs/naive_*.csv` or any form while labelling.
- Commit label files with a message that says who labelled them and whether any AI tool was used.
- After `v1.0-freeze`, holdout labels may be corrected only with a STATE.md entry; the first score stays as recorded.
