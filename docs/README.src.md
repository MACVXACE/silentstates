# SilentStates

> **After the headlines.**
> Nipah made headlines in West Bengal in January 2026 ([WHO DON593](https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON593)) and in Telangana this week (7 confirmed positive cases and 5 deaths, with 579 contacts under surveillance, per the Telangana DPHFW daily bulletin of 12 Dec 2026 as reported by [Telangana Today](https://telanganatoday.com/nipah-tally-rises-to-seven)).
> When the headlines leave, India's only public national record of each outbreak is a weekly PDF bulletin, and researchers still rebuild it by hand: a *BMJ Public Health* study published in August 2026 extracted 774 dengue outbreaks from those PDFs by manual review in May 2026 ([PMC13479492](https://pmc.ncbi.nlm.nih.gov/articles/PMC13479492/)).
> The national analysis of zoonotic outbreaks from these bulletins (*Lancet Reg Health SE Asia*, 2025, [PMC12148586](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12148586/)) could not compute reporting delays, and we found no public tool that shows, week by week, which States/UTs appear in the bulletin at all.

SilentStates turns every 2024–26 IDSP weekly outbreak bulletin into page-linked rows, a 36-jurisdiction filing matrix, and {{n_forms}} pre-filled 7-1-7 Assessment Tool drafts for human review. Every claim below is sourced in [`PRIOR_ART_AUDIT.md`](PRIOR_ART_AUDIT.md); every number comes from `outputs/numbers.json` (`make check-numbers`).

Website: [macvxace.github.io/silentstates](https://macvxace.github.io/silentstates/), a static walkthrough and workspace over a development-split sample of the parser output (served from the `gh-pages` branch; built by Zainab Jamshed).

## Check it yourself in two minutes
```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt
make verify-offline        # fresh clone, network blocked by tools/offline_guard: schema, tests, ablation replay, eval, docs, demo
python explorer/serve.py   # local app on http://127.0.0.1:8717: records with source pages, filing matrix, 7-1-7 drafts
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
| Rules vs cheap LLM on early-response actions (25 split rows, cached) | Predictions DONE; rules macro-F1 {{k3_rules_f1}} ($0), LLM macro-F1 {{k3_llm_f1}} (${{k3_llm_cost}}) | `outputs/ablation.json`, `make ablation` |
| K1 extraction accuracy on 15 held-out rows vs two pdfplumber baselines | Scored once at `v1.0-freeze`: accuracy {{k1_ours}}, every field decision correct (Wilson 95% CI {{k1_ours_ci}}), vs best baseline {{k1_baseline}}; PREREG §1 verdict PASS. One annotator; labels machine-drafted from page screenshots, verified by hand ([note](docs/RESULTS_HUMAN_NOTE.md)) | `eval/RESULTS.md`, `eval/holdout_scores.jsonl`, `eval/PREREG.md` |
| K2 page-1 header (automated) | {{k2_header_present_pct}} found, {{k2_consistent_pct}} consistent; **header extraction unverified** (no human check was done) | `outputs/week_headers.csv`, `eval/RESULTS.md` |
| K4 start→report interval (a proxy, not 7-1-7) | median {{k4_median}} d over {{k4_n}} clean rows | `outputs/numbers.json` |
| K5 external date check | {{k5_n_events}} date pairs, descriptive | `eval/RESULTS.md` |

## 01 — Why does this matter?
- The 7-1-7 target (detect within 7 days of emergence, notify public-health authorities within 1 day, complete early response within 7 days) was proposed in *The Lancet* in July 2021 (Resolve to Save Lives) and is promoted by the 7-1-7 Alliance. Using it starts with a retrospective review of recent events, and that needs dated event records.
- India's public national outbreak record is a weekly PDF that NCDC compiles from every State/UT. NCDC states that weekly reporting, including NIL reports, is mandated ([NCDC IDSP page](https://ncdc.mohfw.gov.in/includes/About/CentresAndDivision/IDSP.php)). The newest bulletin in our corpus is 2026 Week 41 (file, URL and sha256 in `data/manifest.csv`).
- **Who could use this:** epidemiologists preparing 7-1-7 after-action reviews; researchers who now copy rows by hand; journalists and auditors checking which jurisdictions appear in the national public record. (We have not interviewed users; this is intended use, not demonstrated demand.)
- **What we do *not* claim:** that this speeds up detection, or anything about a State/UT's reporting to IHIP. India has run IHIP since April 2021 and it is not public; we measure only the public bulletin.

## 02 — Who else is working on it? (15 named; search log and quotes in PRIOR_ART_AUDIT.md)
1. **NCDC / IDSP:** publishes the PDFs, and publishes aggregate IHIP reporting-unit completeness (78.31% S / 82.01% P / 83.40% L, 1 Apr 2025–31 Mar 2026), not per-jurisdiction bulletin filing. State is read from the State column, never the UID prefix (`AP/` = Andhra *and* Arunachal).
2. **Lancet Reg Health SE Asia 2025** (zoonotic outbreaks, 2018–23, 6,948 outbreaks): PDFs converted to Excel; could not compute reporting delays; recommended standardising the NIL indicator.
3. **BMJ Public Health, Aug 2026** (PMC13479492; dengue, 2021–25, 774 outbreaks): manual review of the IDSP PDFs in May 2026; one disease; no code-availability statement found, and its data-availability statement points both to a public repository and to request-only access.
4. ***Cureus* 2025** (PMC11806968; dengue + chikungunya, 2014–23, IDSP weekly outbreak reports): two diseases, spatial analysis; extraction method not described.
5. **Indian J Community Med 2024** (conference abstract IJCM_369A, [doi:10.4103/ijcm.ijcm_abstract369](https://doi.org/10.4103/ijcm.ijcm_abstract369); malaria/dengue outbreaks during COVID from IDSP weekly reports, entered in MS Excel; the abstract gives both 2020–23 and 2021–23).
6. **EpiClim** (arXiv 2501.18602): weekly district-wise epidemic dataset from IDSP, 2009–2022 (arXiv v2), linked to climate; no outbreak dates or filing counts stated.
7. **`aflip/IDSP`** (GitHub): a 2021 extraction notebook (camelot, 4 commits, all on 2021-03-09). This is automated IDSP extraction; it reports no provenance or evaluation.
8. **Epi Archive** (Los Alamos National Laboratory): automated scraping and PDF table parsing of notifiable-disease data from 20 nations, with provenance; whether India is covered is unknown.
9. **IHME GHDx:** [catalogue record](https://ghdx.healthdata.org/print/565979) for the IDSP weekly outbreak reports (publisher MoHFW); the record does not say it holds extracted tables.
10. **IBM COVID-19 India Dataset** ([arXiv 2110.02311](https://arxiv.org/abs/2110.02311); IBM Research and Arizona State University; Machine Learning in Public Health workshop, NeurIPS 2021): parsed state COVID bulletins; method precedent, not this source.
11. **7-1-7 Alliance Assessment Tool (v.2, 12/2024):** the official Word form we pre-fill.
12. **Lancet Global Health 2023 (PMC10156425):** 7-1-7 retrospective over 41 events in Brazil, Ethiopia, Liberia, Nigeria and Uganda (27% met all three targets); India not included.
13. **Mardan, KP, Pakistan 7-1-7 operational evaluation** ([PreventionWeb listing](https://www.preventionweb.net/quick/105326): "Timeliness of outbreak detection and response: an operational evaluation of the 7-1-7 framework in district Mardan"): a manual district review; our transfer target.
14. **Indian J Public Health 2024** ([doi:10.4103/ijph.ijph_488_23](https://doi.org/10.4103/ijph.ijph_488_23)): 4,208 outbreaks, 2018–22, from "national weekly surveillance data", before vs during COVID; the abstract does not name the source or report delays.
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
| Early-response actions, 105 blind decisions (held-out, scored once) | rules F1 {{k3_rules_f1}} ($0) | cheap LLM F1 {{k3_llm_f1}} (${{k3_llm_cost}}); PREREG §1: a meaningful difference, so we ship rules |

## One example the table hides (hand-verified card)
For the West Bengal Nipah row in the 2026 week 3 bulletin, the printed "Date of Start" is 13 Jan 2026. That matches WHO DON593's lab-confirmation date; WHO puts symptom onset in late December 2025 (K5). The row's notes, which continue onto the next PDF page, record separate, dated events. They are shown with their exact text in [`explorer/timeline_card.html`](explorer/timeline_card.html), hand-verified by Varun Bajpai against PDF pages 13–14 ([table row](https://idsp.mohfw.gov.in/WriteReadData/l892s/24052485791772688905.pdf#page=13), [notes](https://idsp.mohfw.gov.in/WriteReadData/l892s/24052485791772688905.pdf#page=14)) on 2026-12-13.

Pulling such dates out automatically is a separate study. Its protocol is being written for pre-registration before any test bulletin is read, and the study has not been run, so no automated output is shown here.

## Reproduce
```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
make verify-offline                               # offline, committed outputs only (the judge command)
make docs                                         # re-render README.md and demo/SCRIPT.md from docs/*.src.md + numbers.json
python explorer/build_matrix.py                   # rebuilds explorer/matrix.html (offline)
SILENTSTATES_OFFLINE=1 PYTHONPATH=tools/offline_guard:. python -m pytest eval/tests -q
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
   (Done on 13 Dec under the solo Plan B: Varun labelled `k1_rows.csv` and `k3_actions.csv`; `zainab_irr.csv` and `k2_headers.csv` were not labelled.)
5. On a clean tree (with A9–A11 outputs and human labels committed), `git tag v1.0-freeze` and run `make score-holdout`
   (refuses if HEAD is not that tag or if any scored input differs from it).

`make verify-offline` is the judge command. The holdout was scored once at `v1.0-freeze` (first record in `eval/holdout_scores.jsonl`, never overwritten), and strict `make check-numbers` passes with nothing pending. `k3_kappa` stays null, and no doc uses it.

## Limitations
1. **The bulletin is not IHIP.** "No outbreak listed in the public bulletin" says nothing about what a State/UT sent to IHIP.
2. **Dates are proxies.** The bulletin gives "date of start" and "date of reporting" only; detection and notification cannot be separated. For the West Bengal Nipah row the bulletin's start date equals WHO's laboratory-confirmation date, while WHO places symptom onset in late December 2025 (`eval/RESULTS.md`, K5). The start→report interval is therefore not a 7-1-7 interval.
3. **Survivorship.** Only outbreaks that reached the national bulletin are visible.
4. **Small blinded eval, one annotator.** 15 held-out rows (120 field decisions, clustered within rows) and 105 action decisions, labelled solo by Varun under Plan B. **K3: single annotator, κ not computed.** The labels were machine-drafted by an AI tool from screenshots of the held-out pages, then verified line by line by Varun after the parser was locked at `v1.0-code-freeze` ([human note](docs/RESULTS_HUMAN_NOTE.md)). Wilson intervals assume independent decisions and are therefore optimistic. Disclosure: one sentence of notes text from a likely holdout coordinate (`ec6da44708c58b3d`) was printed during a retired exploratory debugging pass; neither `a/parse.py` nor `a/era_rules.py` was modified afterwards (full log in `STATE.md` and `AI_USAGE.md`).
5. **A real error we keep:** Kurnool `AP/KUR/2025/38/1735` shows a {{kurnool_interval_days}}-day start→report gap ([bulletin page](https://idsp.mohfw.gov.in/WriteReadData/l892s/805895871763230500.pdf#page=3)); it is kept, flagged, listed in `outputs/interval_outliers.csv`, and excluded from headline numbers.
6. **Disease names are as printed.** `disease_raw` is not normalised (spellings vary), so filter by disease with care.
7. **Rows are listings.** The same outbreak ID can be listed more than once (a follow-up); listings are not de-duplicated.
8. **Printed UIDs can disagree with the printed State and District.** Some UIDs carry another State's prefix (e.g. `WB/UDU/…` printed beside Karnataka / Udupi), and in one bulletin the UID column is shifted by one row against the other columns from page 5 on ([2025 week 20, page 5](https://idsp.mohfw.gov.in/WriteReadData/l892s/46878165591752552468.pdf#page=5)). SilentStates takes the state from the State column as printed and does not repair UIDs, so such rows keep the printed UID.

9. **K2: header extraction unverified.** The page-1 header counts are automated, and no human check of them was done.

How AI was used: [`AI_USAGE.md`](AI_USAGE.md).
