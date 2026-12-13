# SilentStates

> **After the headlines.**
> Nipah made headlines in West Bengal in January 2026 ([WHO DON593](https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON593)) and in Telangana this week; reported counts still differ between sources `[RE-CHECK ON SUBMIT DAY: cite a Telangana government source with its date]`.
> When the headlines leave, India's only public national record of each outbreak is a weekly PDF bulletin, and researchers still rebuild it by hand: a *BMJ Public Health* study published in August 2026 extracted 774 dengue outbreaks from those PDFs by manual review in May 2026 ([PMC13479492](https://pmc.ncbi.nlm.nih.gov/articles/PMC13479492/)).
> The only all-disease national analysis we found (*Lancet Reg Health SE Asia*, 2025, [PMC12148586](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12148586/)) could not compute reporting delays, and we found no public tool that shows, week by week, which States/UTs appear in the bulletin at all.

SilentStates turns every 2024–26 IDSP weekly outbreak bulletin into page-linked rows, a 36-jurisdiction filing matrix, and {{n_forms}} pre-filled 7-1-7 Assessment Tool drafts for human review. It also pulls every explicit date out of the bulletin's free-text notes, with the exact sentence it came from (exploratory; see the finding below). Every claim below is sourced in [`PRIOR_ART_AUDIT.md`](PRIOR_ART_AUDIT.md); every number comes from `outputs/numbers.json` (`make check-numbers`).

## Check it yourself in two minutes
```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
make verify-offline        # fresh clone, network blocked by tools/offline_guard: schema, tests, ablation replay, eval, docs, demo
python explorer/serve.py   # local app on http://127.0.0.1:8717: records, filing matrix, 7-1-7 drafts with dated evidence
```

## What is built and what is measured
| Piece | Status | Evidence |
|---|---|---|
| Corpus: {{n_bulletins}} bulletins, sha256-pinned | DONE | `data/manifest.csv`, `make fetch` |
| Rows: {{rows_total}} outbreak listings ({{rows_clean}} clean), each with a `#page=` link | DONE | `outputs/outbreaks.csv`, `make check-schema` |
| Re-parse from the raw PDFs reproduces every committed output byte for byte | DONE on a second machine (13 Dec) | [`eval/REPRODUCE.md`](eval/REPRODUCE.md) |
| Golden-page parser tests on real bulletin pages | 32 passed on the real PDFs (13 Dec) | `make test-golden`, `eval/REPRODUCE.md` |
| Filing matrix: 36 × {{n_bulletins}} cells | DONE | `outputs/filing_matrix.csv`, app "Filing matrix" |
| 7-1-7 drafts: {{n_forms}} forms, detection/notification left blank, actions quoted verbatim | DONE (rules) | `outputs/records_717.csv`, `make forms` |
| Rules vs cheap LLM on early-response actions (25 split rows, cached) | Predictions DONE; accuracy {{k3_rules_f1}} | `outputs/ablation.json`, `make ablation` |
| K1 extraction accuracy on 15 held-out rows vs two pdfplumber baselines | {{k1_ours}} | `eval/PREREG.md`, `ground_truth/SPLIT.md` |
| K2 page-1 header (automated) | {{k2_header_present_pct}} found, {{k2_consistent_pct}} consistent; hand check pending | `outputs/week_headers.csv` |
| K4 start→report interval (a proxy, not 7-1-7) | median {{k4_median}} d over {{k4_n}} clean rows | `outputs/numbers.json` |
| K5 external date check | {{k5_n_events}} date pairs, descriptive | `eval/RESULTS.md` |
| Dated evidence from notes (exploratory) | {{tl_mentions}} dated mentions in {{tl_rows_with_date}} rows; precision pending a human spot check | `outputs/timeline_evidence.csv`, `eval/ADDENDUM_TIMELINE.md` |

## 01 — Why does this matter?
- The 7-1-7 target (detect within 7 days of emergence, notify public-health authorities within 1 day, complete early response within 7 days) was proposed in *The Lancet* in July 2021 (Resolve to Save Lives) and is promoted by the 7-1-7 Alliance. Using it starts with a retrospective review of recent events, and that needs dated event records.
- India's public national outbreak record is a weekly PDF that NCDC compiles from every State/UT. NCDC states that weekly reporting, including NIL reports, is mandated ([NCDC IDSP page](https://ncdc.mohfw.gov.in/includes/About/CentresAndDivision/IDSP.php)). `[VERIFY: IDSP statement that the weekly report is shared with the Prime Minister's Office — not on the NCDC page checked]`. The newest bulletin in our corpus is 2026 Week 41 `[SNAPSHOT URL]`.
- **Who could use this:** epidemiologists preparing 7-1-7 after-action reviews; researchers who now copy rows by hand; journalists and auditors checking which jurisdictions appear in the national public record. (We have not interviewed users; this is intended use, not demonstrated demand.)
- **What we do *not* claim:** that this speeds up detection, or anything about a State/UT's reporting to IHIP. India has run IHIP since April 2021 and it is not public; we measure only the public bulletin.

## 02 — Who else is working on it? (16 named; search log and quotes in PRIOR_ART_AUDIT.md)
1. **NCDC / IDSP:** publishes the PDFs, and publishes aggregate IHIP reporting-unit completeness (78.31% S / 82.01% P / 83.40% L, 1 Apr 2025–31 Mar 2026), not per-jurisdiction bulletin filing. State is read from the State column, never the UID prefix (`AP/` = Andhra *and* Arunachal).
2. **Lancet Reg Health SE Asia 2025** (zoonotic outbreaks, 2018–23, 6,948 outbreaks): PDFs converted to Excel; could not compute reporting delays; recommended standardising the NIL indicator.
3. **BMJ Public Health, Aug 2026** (PMC13479492; dengue, 2021–25, 774 outbreaks): manual review of the IDSP PDFs in May 2026; one disease; no code-availability statement found, and its data-availability statement points both to a public repository and to request-only access.
4. ***Cureus* 2025** (PMC11806968; dengue + chikungunya, 2014–23, IDSP weekly outbreak reports): two diseases, spatial analysis; extraction method not described.
5. **Indian J Community Med 2024** (malaria/dengue outbreaks during COVID, IDSP weekly reports; the abstract gives both 2020–23 and 2021–23) `[VERIFY: not re-checked in this audit]`.
6. **EpiClim** (arXiv 2501.18602): weekly district-wise epidemic dataset from IDSP, 2009–2022 (arXiv v2), linked to climate; no outbreak dates or filing counts stated `[VERIFY: IISER Bhopal affiliation]`.
7. **`aflip/IDSP`** (GitHub): a 2021 extraction notebook (camelot, 4 commits, all on 2021-03-09). This is automated IDSP extraction; it reports no provenance or evaluation.
8. **Epi Archive** (Los Alamos National Laboratory): automated scraping and PDF table parsing of notifiable-disease data from 20 nations, with provenance; whether India is covered is unknown.
9. **IHME GHDx:** catalogues IDSP bulletins; no extraction `[VERIFY: not re-checked in this audit]`.
10. **IBM COVID-19 India Dataset** ([arXiv 2110.02311](https://arxiv.org/abs/2110.02311); IBM Research and Arizona State University; Machine Learning in Public Health workshop, NeurIPS 2021): parsed state COVID bulletins; method precedent, not this source `[VERIFY: agent-checked on 2026-12-13; a person must open it]`.
11. **7-1-7 Alliance Assessment Tool (v.2, 12/2024):** the official Word form we pre-fill.
12. **Lancet Global Health 2023 (PMC10156425):** 7-1-7 retrospective over 41 events in Brazil, Ethiopia, Liberia, Nigeria and Uganda (27% met all three targets); India not included.
13. **Mardan, KP, Pakistan 7-1-7 operational evaluation** ([PreventionWeb listing](https://www.preventionweb.net/quick/105326): "Timeliness of outbreak detection and response: an operational evaluation of the 7-1-7 framework in district Mardan"): a manual district review; our transfer target `[VERIFY: found by an agent search on 2026-12-13; a person must open it]`.
14. **Frontiers in Public Health 2026 (IIT Bombay):** qualitative study of dengue surveillance information flow in western India `[VERIFY: not re-checked in this audit]`.
16. **Temporal extraction for event-based surveillance:** THEE-TimeML / TheeBank (Niu et al., LREC 2020), EpiTator/GRITS, JRC's LLM extraction from ProMED and WHO DON (2024). These extract event dates from news and outbreak reports. Our dated-evidence step applies the same idea to India's official bulletin notes, keeps the verbatim sentence, and compares the dates with the bulletin's own "date of start".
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

## Finding in progress: the bulletin's "date of start" is often not when the outbreak began
For a 7-1-7 review, "emergence" is the first exposure or symptom onset. The bulletin table only gives "date of start" and "date of reporting", and the start→report gap is short: median {{k4_median}} day, with {{k4_le7_share}} of clean rows at 7 days or less. The notes tell a different story when they carry dates.

- **West Bengal Nipah, 2026 week 3** (`WB/PAR/2026/3/76`): the table's date of start is 13 Jan, which is WHO DON593's lab-confirmation date. The notes say: *"Both were admitted on 04.01.2026"*, *"sent to AIIMS Kalyani on 11.01.2026"*, *"The female patient died on 12.02.2026."* That last line also explains why the bulletin shows 1 death although WHO reported both alive on 21 Jan: the death came later.
- **Across the corpus:** {{tl_rows_with_date}} of {{tl_rows}} rows ({{tl_rows_with_date_pct}}) have at least one explicit date in their notes, {{tl_mentions}} dated mentions in all. Each one is stored with its verbatim sentence and character offsets.
- **Candidate result (not yet claimable):** in {{tl_rows_emergence}} rows the notes date an exposure or onset. In {{tl_emergence_before_start_n}} of them that date is earlier than the table's date of start, by more than 7 days in {{tl_emergence_before_start_gt7_n}}. This depends on cue-based event typing, so it stays a candidate until the pre-registered 40-item human spot check passes (`eval/ADDENDUM_TIMELINE.md`; date precision ≥ 0.95, type precision ≥ 0.80).

What this means if it holds: a reviewer who uses the bulletin's date of start as "emergence" will understate the detection interval for some outbreaks, and the notes say which ones.

## Reproduce
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
make verify-offline                               # offline, committed outputs only (the judge command)
make docs                                         # re-render README.md and demo/SCRIPT.md from docs/*.src.md + numbers.json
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

`make verify-offline` is the judge command. Before the freeze it passes with the K1/K3 keys reported as pending; after `make score-holdout`, `make check-numbers` must pass with nothing pending.

## Limitations
1. **The bulletin is not IHIP.** "No outbreak listed in the public bulletin" says nothing about what a State/UT sent to IHIP.
2. **Dates are proxies.** The bulletin gives "date of start" and "date of reporting" only; detection and notification cannot be separated. For the West Bengal Nipah row the bulletin's start date equals WHO's laboratory-confirmation date, while WHO places symptom onset in late December 2025 (`eval/RESULTS.md`, K5). The start→report interval is therefore not a 7-1-7 interval.
3. **Survivorship.** Only outbreaks that reached the national bulletin are visible.
4. **Small blinded eval.** 15 held-out rows (120 field decisions, clustered within rows), 105 action decisions, possibly one annotator. Wilson intervals assume independent decisions and are therefore optimistic.
5. **A real error we keep:** Kurnool `AP/KUR/2025/38/1735` shows a {{kurnool_interval_days}}-day start→report gap ([bulletin page](https://idsp.mohfw.gov.in/WriteReadData/l892s/805895871763230500.pdf#page=3)); it is kept, flagged, listed in `outputs/interval_outliers.csv`, and excluded from headline numbers.

6. **Disease names are as printed.** `disease_raw` is not normalised (spellings vary), so filter by disease with care.
7. **Rows are listings.** The same outbreak ID can be listed more than once (a follow-up); listings are not de-duplicated.
8. **Dated evidence is partial.** About one row in ten has an explicit date in its notes; relative dates ("two days later") are not resolved; event types are cue heuristics until the spot check passes.

How AI was used: [`AI_USAGE.md`](AI_USAGE.md).
