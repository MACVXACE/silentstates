# SilentStates

> **After the headlines.**
> Nipah made headlines in West Bengal in January 2026 ([WHO DON593](https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON593)) and in Telangana this week; reported counts still differ between sources `[RE-CHECK ON SUBMIT DAY: cite a Telangana government source with its date]`.
> When the headlines leave, India's only public national record of each outbreak is a weekly PDF bulletin, and researchers still rebuild it by hand: a *BMJ Public Health* study published in August 2026 extracted 774 dengue outbreaks from those PDFs by manual review in May 2026 ([PMC13479492](https://pmc.ncbi.nlm.nih.gov/articles/PMC13479492/)).
> The only all-disease national analysis we found (*Lancet Reg Health SE Asia*, 2025, [PMC12148586](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12148586/)) could not compute reporting delays, and we found no public tool that shows, week by week, which States/UTs appear in the bulletin at all.

SilentStates turns every 2024–26 IDSP weekly outbreak bulletin into page-linked rows, a 36-jurisdiction filing matrix, and (in progress) pre-filled 7-1-7 Assessment Tool forms for human review. Every claim below is sourced in [`PRIOR_ART_AUDIT.md`](PRIOR_ART_AUDIT.md); every number comes from `outputs/numbers.json` (`make check-numbers`).

## What is built today
Lane A statuses come from `STATE.md` (fetch and parse were not re-run in the Lane B environment, which cannot reach the
PDF hosts); `make check-schema` and `python eval/audit_outputs.py` were re-run on the committed outputs (0 errors,
0 of 20 invariants violated).

| Piece | Status | Evidence |
|---|---|---|
| Corpus: {{n_bulletins}} bulletins, sha256-pinned | COMPLETE | `data/manifest.csv`, `make fetch` |
| Rows: {{rows_total}} outbreak rows ({{rows_clean}} clean), each with a `#page=` link | COMPLETE | `outputs/outbreaks.csv`, `make check-schema` |
| Filing matrix: 36 × {{n_bulletins}} cells | COMPLETE | `outputs/filing_matrix.csv`, [`explorer/matrix.html`](explorer/matrix.html) |
| 7-1-7 pre-fills | NOT STARTED (Lane A ticket A9) | — |
| Rules vs LLM action ablation | NOT STARTED (A10) | — |
| K1 extraction accuracy on 15 held-out rows | BLOCKED: reference labels not yet made by a human; scored once at the `v1.0-freeze` tag | `eval/PREREG.md`, `ground_truth/SPLIT.md` |
| K2 header hand check (10 seeded bulletins) | BLOCKED: human check pending | `ground_truth/k2_headers.csv` |
| K4 start→report proxy | COMPLETE (Lane A) | `outputs/numbers.json` |
| K5 external date check | 1 event, 2 date pairs (descriptive) | `eval/RESULTS.md`, `ground_truth/k5_external.csv` |
| pdfplumber baselines (`eval/baseline_naive.py`) | IMPLEMENTED, NOT VERIFIED on the real corpus; passes on a synthetic PDF only | `python eval/baseline_naive.py --check` |
| Scorer (`eval/eval.py`) | IMPLEMENTED; tested on synthetic fixtures only | `python eval/eval.py --selftest`, `eval/tests/` |

## 01 — Why does this matter?
- The 7-1-7 target (detect within 7 days of emergence, notify public-health authorities within 1 day, complete early response within 7 days) was proposed in *The Lancet* in July 2021 (Resolve to Save Lives) and is promoted by the 7-1-7 Alliance. Using it starts with a retrospective review of recent events, and that needs dated event records.
- India's public national outbreak record is a weekly PDF that NCDC compiles from every State/UT. NCDC states that weekly reporting, including NIL reports, is mandated ([NCDC IDSP page](https://ncdc.mohfw.gov.in/includes/About/CentresAndDivision/IDSP.php)). `[VERIFY: IDSP statement that the weekly report is shared with the Prime Minister's Office — not on the NCDC page checked]`. The newest bulletin in our corpus is 2026 Week 41 `[SNAPSHOT URL]`.
- **Who could use this:** epidemiologists preparing 7-1-7 after-action reviews; researchers who now copy rows by hand; journalists and auditors checking which jurisdictions appear in the national public record. (We have not interviewed users; this is intended use, not demonstrated demand.)
- **What we do *not* claim:** that this speeds up detection, or anything about a State/UT's reporting to IHIP. India has run IHIP since April 2021 and it is not public; we measure only the public bulletin.

## 02 — Who else is working on it? (15 named; search log and quotes in PRIOR_ART_AUDIT.md)
1. **NCDC / IDSP:** publishes the PDFs, and publishes aggregate IHIP reporting-unit completeness (78.31% S / 82.01% P / 83.40% L, 1 Apr 2025–31 Mar 2026), not per-jurisdiction bulletin filing. State is read from the State column, never the UID prefix (`AP/` = Andhra *and* Arunachal).
2. **Lancet Reg Health SE Asia 2025** (zoonotic outbreaks, 2018–23, 6,948 outbreaks): PDFs converted to Excel; could not compute reporting delays; recommended standardising the NIL indicator.
3. **BMJ Public Health, Aug 2026** (PMC13479492; dengue, 2021–25, 774 outbreaks): manual review of the IDSP PDFs in May 2026; one disease; no code-availability statement found, and its data-availability statement points both to a public repository and to request-only access.
4. ***Cureus* 2025** (PMC11806968; dengue + chikungunya, 2014–23, IDSP weekly outbreak reports): two diseases, spatial analysis; extraction method not described.
5. **Indian J Community Med 2024** (malaria/dengue outbreaks during COVID, IDSP weekly 2020–23) `[VERIFY: not re-checked in this audit]`.
6. **EpiClim** (arXiv 2501.18602): weekly district-wise epidemic dataset from IDSP, 2009–present, linked to climate; no outbreak dates or filing counts stated `[VERIFY: IISER Bhopal affiliation]`.
7. **`aflip/IDSP`** (GitHub): a 2021 extraction notebook (camelot, 4 commits, all on 2021-03-09). This is automated IDSP extraction; it reports no provenance or evaluation.
8. **Epi Archive** (Los Alamos National Laboratory): automated scraping and PDF table parsing of notifiable-disease data from 20 nations, with provenance; whether India is covered is unknown.
9. **IHME GHDx:** catalogues IDSP bulletins; no extraction `[VERIFY: not re-checked in this audit]`.
10. **IBM COVID-19 India Dataset** (NeurIPS 2021 workshop): parsed state COVID bulletins; method precedent, not this source `[VERIFY: not re-checked in this audit]`.
11. **7-1-7 Alliance Assessment Tool (v.2, 12/2024):** the official Word form we pre-fill.
12. **Lancet Global Health 2023 (PMC10156425):** 7-1-7 retrospective over 41 events in Brazil, Ethiopia, Liberia, Nigeria and Uganda (27% met all three targets); India not included.
13. **Mardan, KP, Pakistan 7-1-7 operational evaluation** `[VERIFY: no source found on 2026-12-13; delete if none]`.
14. **Frontiers in Public Health 2026 (IIT Bombay):** qualitative study of dengue surveillance information flow in western India `[VERIFY: not re-checked in this audit]`.
15. **S·P·L Reporting Monitor** (surveillance-analysis.github.io): district IHIP S/P/L reporting-completeness dashboard from IHIP exports; measures facility reporting, not the bulletin.

Adjacent, not comparable: Reducto and Extend (general document-parsing APIs; we did not benchmark them), PopHIVE (US public-health dashboards), Biobot Analytics (wastewater surveillance).

**Gap (as far as these searches found):** no public, reusable, row-level dataset of the 2024–26 bulletins with page provenance, no per-jurisdiction filing matrix, and no 7-1-7 pre-fill for this source.

## 03 — Why is 24 hours enough?
One public source ({{n_bulletins}} PDFs), one parser, one official form. The extraction method will be measured once, on 15 held-out rows drawn before the parser existed (`ground_truth/SPLIT.md`), against two pdfplumber baselines (`eval/baseline_naive.py`).
**Next steps:**
1. Send `outputs/errata.csv` to IDSP-CSU.
2. A weekly GitHub Action that parses each new bulletin.
3. An adapter for a second weekly surveillance bulletin. Pakistan NIH's weekly IDSR bulletin publishes aggregate counts and reporting-compliance tables rather than an outbreak line list, so it needs a different target model.

## Before → After (every cell from outputs/numbers.json; demotion rules in eval/PREREG.md §1)
| Axis | Before | After |
|---|---|---|
| Public row-level 2024–26 outbreak dataset with page links | 0 found | {{rows_total}} rows ({{rows_clean}} clean), {{n_bulletins}} bulletins |
| Per-jurisdiction filing matrix | 0 found | 36 × {{n_bulletins}} |
| 7-1-7 pre-fills (human review required) | 0 | {{n_forms}} |
| Extraction, 15 unseen rows | best pdfplumber baseline {{k1_baseline}} | SilentStates {{k1_ours}} |
| Early-response actions, 105 blind decisions | rules F1 {{k3_rules_f1}} ($0) | cheap LLM F1 {{k3_llm_f1}} (${{k3_llm_cost}}) |

## Reproduce
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install pdfplumber pymupdf pandas openpyxl python-docx jsonschema pytest requests python-dateutil rapidfuzz
make check-schema test-unit demo-offline          # offline, committed outputs only
python explorer/build_matrix.py                   # rebuilds explorer/matrix.html (offline)
SILENTSTATES_OFFLINE=1 python -m pytest eval/tests -q
python eval/check_gt.py --k3 --allow-pending      # ground-truth integrity (prints no label values)
python eval/audit_outputs.py                      # provenance / duplicate / raw-vs-normalised / matrix reconciliation audit
make eval                                         # eval/RESULTS.md (holdout-safe) + numbers.json merge
make fetch && make parse matrix                   # NETWORK: re-download PDFs and re-parse
python eval/baseline_naive.py                     # needs data/raw: pdfplumber baselines on the 25 split PDFs
```
### Resuming the real-corpus evaluation (needs network access to idsp.mohfw.gov.in and drive.google.com)
1. `make fetch` — downloads the {{n_bulletins}} PDFs and fails on any sha256 mismatch against `data/manifest.csv`.
2. `make test-golden` — the 32 golden-page tests (they skip without `data/raw/`).
3. `python eval/baseline_naive.py` — both pdfplumber arms on the 25 SPLIT.md PDFs → `outputs/naive_*.csv`.
4. A human fills `ground_truth/zainab_irr.csv` (blind), `k1_rows.csv`, `k3_actions.csv`, `k2_headers.csv`
   following `ground_truth/ANNOTATION_GUIDE.md`; `python eval/check_gt.py --k3` must exit 0.
5. Lane A builds forms + ablation (A9–A11), then `git tag v1.0-freeze` on a clean tree and `make score-holdout`
   (refuses if HEAD is not that tag or if any scored input differs from it).

`make verify-offline` is the full judge command; it needs the Lane A ablation and form steps and is not green yet (see `STATE.md`).

## Limitations
1. **The bulletin is not IHIP.** "No outbreak listed in the public bulletin" says nothing about what a State/UT sent to IHIP.
2. **Dates are proxies.** The bulletin gives "date of start" and "date of reporting" only; detection and notification cannot be separated. For the West Bengal Nipah row the bulletin's start date equals WHO's laboratory-confirmation date, while WHO places symptom onset in late December 2025 (`eval/RESULTS.md`, K5). The start→report interval is therefore not a 7-1-7 interval.
3. **Survivorship.** Only outbreaks that reached the national bulletin are visible.
4. **Small blinded eval.** 15 held-out rows (120 field decisions, clustered within rows), 105 action decisions, possibly one annotator. Wilson intervals assume independent decisions and are therefore optimistic.
5. **A real error we keep:** Kurnool `AP/KUR/2025/38/1735` shows a {{kurnool_interval_days}}-day start→report gap ([bulletin page](https://idsp.mohfw.gov.in/WriteReadData/l892s/805895871763230500.pdf#page=3)); it is kept, flagged, listed in `outputs/interval_outliers.csv`, and excluded from headline numbers.

How AI was used: [`AI_USAGE.md`](AI_USAGE.md).
