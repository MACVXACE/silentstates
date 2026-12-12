# SilentStates

> **After the headlines.**
> Nipah made headlines in West Bengal in January 2026 (WHO DON593) and in Telangana this week: 6 confirmed cases including 5 deaths, per state officials on 9 Dec 2026 `[RE-CHECK ON SUBMIT DAY]`.
> When the headlines leave, India's only public national record of each outbreak is a weekly PDF bulletin, and researchers still rebuild it by hand: a *BMJ Public Health* study published in August 2026 extracted 774 dengue outbreaks from those PDFs by manual review in May 2026.
> The only all-disease national analysis (*Lancet Reg Health SE Asia*, 2025) could not compute reporting delays, and no public tool shows, week by week, which states appear in the bulletin at all.

SilentStates turns every 2024–26 IDSP weekly outbreak bulletin into page-linked rows, a 36-jurisdiction filing matrix, and pre-filled 7-1-7 Assessment Tool forms. It runs offline from a fresh clone: `make verify-offline`.

## 01 — Why does this matter?
- 7-1-7 (detect ≤7 days, notify ≤1, complete early response ≤7) is the accountability metric for outbreak response, published in *The Lancet* in July 2021. Using it starts with a retrospective review of recent events, and that needs dated event records.
- India's public national outbreak record is a weekly PDF that NCDC compiles from every State/UT. NIL reporting is mandatory, and IDSP states the weekly report is shared with stakeholders including the Prime Minister's Office. The Telangana Nipah outbreak will eventually appear there; today the newest public bulletin is Week 41 (5–11 Oct 2026) `[SNAPSHOT URL]`.
- **Who uses this:** state and district epidemiologists running 7-1-7 after-action reviews; researchers who currently hand-copy rows; journalists and auditors checking which jurisdictions appear in the national record.
- **What we do *not* claim:** that this speeds up detection, or that a state "did not report". India runs IHIP privately since 2021; we measure only the public bulletin.

## 02 — Who else is working on it? (13 named; full search log in PRIOR_ART_AUDIT.md)
1. **NCDC / IDSP:** publishes the PDFs; publishes aggregate IHIP reporting-unit completeness (78.31% S / 82.01% P / 83.40% L, Apr 2025–Mar 2026), not per-jurisdiction bulletin filing. State is read from the State column, never the UID prefix (`AP/` = Andhra *and* Arunachal).
2. **Lancet Reg Health SE Asia 2025** (zoonotic outbreaks, 2018–23, 6,948 outbreaks): PDFs → Excel; could not compute reporting delays; recommended standardizing the NIL indicator.
3. **BMJ Public Health, Aug 2026** (PMC13479492; dengue, 2021–25, 774 outbreaks): data extracted by manual review of the IDSP PDFs in the 2nd–3rd weeks of May 2026; one disease; no extraction code published `[confirm the data-availability statement]`.
4. **PMC11806968** (dengue + chikungunya syndemic mapping, 2014–23, IDSP weekly reports): two diseases, spatial only.
5. **Indian J Community Med 2024** (malaria/dengue outbreaks during COVID, IDSP weekly 2020–23).
6. **EpiClim** (IISER Bhopal, arXiv 2501.18602): weekly district case counts 2009–2022; no outbreak dates or filing counts.
7. **`aflip/IDSP`** (GitHub): extraction notebook, 4 commits; no timeliness or completeness metrics shown.
8. **IHME GHDx:** catalogues IDSP bulletins; no extraction.
9. **IBM COVID-19 India Dataset** (NeurIPS 2021 workshop): parsed state COVID bulletins; prior art for the method, not this source.
10. **7-1-7 Alliance Assessment Tool (v.2, 12/2024):** the official manual Word form we pre-fill.
11. **Lancet Global Health 2023 (PMC10156425):** 7-1-7 retrospective over 41 events in Brazil, Ethiopia, Liberia, Nigeria and Uganda (27% met all three targets); India not included.
12. **Mardan, KP, Pakistan 7-1-7 operational evaluation:** manual district review (median detection 9 days); our transfer target.
13. **Frontiers in Public Health 2026 (IIT Bombay):** qualitative study of dengue surveillance information flow in western India.

**Gap:** nobody publishes reusable extraction of the 2024–26 bulletins with page provenance, a per-jurisdiction filing matrix, or 7-1-7 pre-fills.

## 03 — Why is 24 hours enough?
One public source (~145 PDFs), one parser, one official form. Small, working, measured on held-out rows we never trained on.
**Next steps:**
1. Send `outputs/errata.csv` to IDSP-CSU.
2. A weekly GitHub Action that parses each new bulletin.
3. An adapter for a second WHO-member weekly IDSR bulletin (Pakistan NIH weekly IDSR bulletins).

## Before → After (every cell from outputs/numbers.json; demotion rules in eval/PREREG.md §1)
| Axis | Before | After |
|---|---|---|
| Public row-level 2024–26 outbreak dataset with page links | 0 found | {{rows_total}} rows ({{rows_clean}} clean), {{n_bulletins}} bulletins |
| Per-jurisdiction filing matrix | 0 found | 36 × {{n_bulletins}} |
| 7-1-7 pre-fills (human review required) | 0 | {{n_forms}} |
| Extraction, 15 unseen rows | best pdfplumber baseline {{k1_baseline}} | SilentStates {{k1_ours}} |
| Early-response actions, 105 blind decisions | rules F1 {{k3_rules_f1}} ($0) | cheap LLM F1 {{k3_llm_f1}} (${{k3_llm_cost}}) |

## Limitations
See `eval/PREREG.md §3`. In short:
- The bulletin is not IHIP.
- The dates are proxies.
- We only see outbreaks that reached the bulletin.
- The blinded eval is small.
