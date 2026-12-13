# PRIOR_ART_AUDIT.md — what already exists, and what SilentStates may claim

Lane B (PLAYBOOK B6). Searches were run on **2026-12-13** by an AI agent (Claude, see `AI_USAGE.md`) with a web-search
tool and page fetches. Many fetches returned a cached copy; where the tool reported a retrieval time it is noted.
The README items were then re-opened by a human (Varun Bajpai, 2026-12-13; `checked_by` in §4 and decisions in §5).
Rows not named in §5 remain as the agent read them.

Rules applied: every claim below is quoted or paraphrased from the linked primary source; unverified claims were resolved or deleted in §5.
"Not found" means "not found in these searches", never "does not exist".

## 1. Search log (date, query, hits that mattered, delta to SilentStates)

| # | Date | Query (tool) | Relevant hits | Delta |
|---|---|---|---|---|
| 1 | 2026-12-13 | WHO Disease Outbreak News Nipah virus India West Bengal 2026 DON593 | WHO DON593 | Independent dated source for the WB Nipah row (K5). |
| 2 | 2026-12-13 | BMJ Public Health 2026 dengue outbreaks India IDSP 774 outbreaks | none on target | Re-searched (#3). |
| 3 | 2026-12-13 | "BMJ Public Health" dengue outbreaks India IDSP 2021-2025 weekly reports (extended) | PMC13479492 | Closest research precedent: manual extraction, one disease. |
| 4 | 2026-12-13 | Lancet Regional Health Southeast Asia 2025 zoonotic disease outbreaks India IDSP 2018-2023 | PMC12148586 | All-disease analysis; PDF→Excel; no reporting delays. |
| 5 | 2026-12-13 | 7-1-7 target outbreak detection notification response Frieden Lancet 2021 | RTSL 7-1-7 pages; PMC10156425 | Framework + 5-country retrospective. |
| 6 | 2026-12-13 | Epi Archive outbreak data Los Alamos | OSTI 1629248 | Automated PDF table parsing with provenance, 20 nations; India not named. |
| 7 | 2026-12-13 | PopHIVE Yale public health data platform | YSPH launch article | US dashboards; adjacent, not comparable. |
| 8 | 2026-12-13 | NIH Pakistan weekly IDSR bulletin | nih.org.pk weekly PDFs | Transfer target; aggregate counts, not an outbreak line list. |
| 9 | 2026-12-13 | Reducto document parsing API PDF tables | docs.reducto.ai | General document-parsing API; adjacent tool. |
| 10 | 2026-12-13 | Extend document processing platform extend.ai PDF extraction | docs.extend.ai | General document-processing API; adjacent tool. |
| 11 | 2026-12-13 | Biobot Analytics wastewater surveillance | biobot.io/about | Different data source (wastewater); adjacent only. |
| 12 | 2026-12-13 | NCDC IHIP reporting units completeness 78.31% annual report | none on target | Re-searched (#13). |
| 13 | 2026-12-13 | IHIP reporting completeness S P L forms percentage NCDC 2025-26 (extended) | NCDC IDSP page; surveillance-analysis.github.io | Verified the 78.31/82.01/83.40 % figures; found an IHIP completeness dashboard. |
| 14 | 2026-12-13 | 7-1-7 Alliance assessment tool download Word | 717alliance.org resource library | Tool exists; licence still unverified (see §4). |
| 15 | 2026-12-13 | Telangana Nipah virus cases deaths December 2026 (extended) | Siasat 9 Dec; BEACON; ANI | Counts conflict across sources (§4). |
| 16 | 2026-12-13 | Mardan Khyber Pakhtunkhwa 7-1-7 evaluation median detection | none on target | Superseded the same day: PreventionWeb 105326 found (see §5). |
| — | 2026-12-13 | `git clone https://github.com/aflip/IDSP` (direct inspection) | 4 commits, 2021-03-09 | Direct code precedent for IDSP PDF extraction. |
| — | 2026-12-13 | arXiv 2501.18602 (direct fetch) | EpiClim abstract | Weekly district counts, not outbreak rows. |
| — | 2026-12-13 | PMC11806968 (direct fetch) | Cureus 2025 | Two-disease IDSP analysis; method not described. |

## 2. Findings by item

| Item | Source (accessed 2026-12-13) | What the source establishes | Relation to SilentStates |
|---|---|---|---|
| **WHO 7-1-7** | [RTSL, 7 Jul 2021](https://resolvetosavelives.org/timeline/7-1-7-an-organizing-principle-target-and-accountability-metric-to-make-the-world-safer-from-pandemics/) → *The Lancet* PII S0140-6736(21)01250-2 | Target: identify within 7 days of emergence, report to public-health officials within 1 day, respond within 7 days. Authors verified via [PMC9636000](https://pmc.ncbi.nlm.nih.gov/articles/PMC9636000/): Frieden TR, Lee CT, Bochner AF, Buissonnière M, McClelland A (*Lancet* 2021;398(10300):638–40). | The assessment frame we pre-fill. Not a WHO-authored framework on this evidence; README should say "7-1-7 target (Resolve to Save Lives / 7-1-7 Alliance)" unless a WHO source is added. |
| **7-1-7 five-country retrospective** | [PMC10156425](https://pmc.ncbi.nlm.nih.gov/articles/PMC10156425/) *Lancet Glob Health* 2023 (fetch cached 2026-11-06) | 41 events 2018–22, Brazil, Ethiopia, Liberia, Nigeria, Uganda; 11/41 (27 %) met all three targets. Defines detection, notification, early-response completion and lists the **seven early-response actions**. | Our `ERA1…ERA7` names are short forms of that list; see `ground_truth/ANNOTATION_GUIDE.md`. India not included. |
| **BMJ Public Health 2026, dengue** | [PMC13479492](https://pmc.ncbi.nlm.nih.gov/articles/PMC13479492/) vol 4 e003908, published 12 Aug 2026 | 774 dengue outbreaks, Jan 2021–Dec 2025 (800 records, 26 mixed excluded). Data from IDSP weekly PDFs by **manual review in the 2nd–3rd weeks of May 2026**; locations hand-parsed from "Comments/Action taken". Data-availability statement is internally inconsistent (public repository vs. on request). No code statement found. | Closest research precedent. Delta: one disease, manual; we parse all diseases automatically with page links. We must not imply their data are wrong. |
| **Lancet Reg Health SE Asia 2025, zoonoses** | [PMC12148586](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC12148586/) (DOI 10.1016/j.lansea.2025.100601) | 6,948 IDSP outbreaks 2018–23, 583 (8.3 %) zoonotic. PDFs "downloaded … from the dashboard", converted to Excel; conversion "could cause formatting errors". Could not compute median reporting delay. Recommends standardising NIL reporting. Data on request; no code statement found. | Motivates K4/K4b. K4b is reported *beside* their work, never as a trend against it (PREREG). |
| **Cureus 2025, dengue + chikungunya** | [PMC11806968](https://pmc.ncbi.nlm.nih.gov/articles/PMC11806968/) | IDSP weekly outbreak reports 2014–23; extraction method not described; no data/code statement. | README calls it "PMC11806968": journal is *Cureus* (17(1): e77193). |
| **EpiClim** | [arXiv 2501.18602](https://arxiv.org/abs/2501.18602) v2 (cached 2026-10-07) | Weekly district-wise dataset for major epidemics in India, 2009–present, from IDSP, linked to climate. First author at IISER Bhopal with multi-institution co-authors (verified via arXiv v2 HTML; README claims no affiliation). | Different unit (district-week counts), no outbreak dates/actions stated. |
| **aflip/IDSP** | `github.com/aflip/IDSP` (cloned) | 4 commits, all 2021-03-09; one notebook using `camelot`; README: "this hacky way of getting this data". | **Direct precedent for automated IDSP PDF extraction.** Our README must not say "nobody publishes extraction"; it can say the 2021 notebook predates the 2024–26 layouts and reports no provenance or evaluation (not verified that it fails on them). |
| **Epi Archive (LANL)** | [OSTI 1629248](https://www.osti.gov/biblio/1629248) | Automated scraping + PDF table parsing of notifiable-disease data from 20 nations into SQL, original files kept "for parsing and data provenance". Countries not listed. | **Methodologically comparable.** Published OJPHI papers (PMC5462193, PMC6606272) do not list the 20 countries, and 2026 operational status is unverified. |
| **PopHIVE (Yale)** | [YSPH, 2 Jul 2025](https://ysph.yale.edu/news-article/yale-school-of-public-health-unveils-pophive) | US-focused dashboards from hospital records, search data, CDC syndromic surveillance, surveys. | Adjacent (open public-health data access). Not an outbreak-bulletin parser. |
| **Pakistan NIH IDSR** | [Weekly Report 07-2026](https://www.nih.org.pk/wp-content/uploads/2026/03/Weekly%20Report-07-2026.pdf) | Weekly public bulletin: suspected-case counts by province/district, lab confirmations, **IDSR reporting-compliance tables**; not an outbreak line list. | A second-country adapter would need a different target (aggregate counts + compliance), not the IDSP row model. |
| **Reducto** | [docs.reducto.ai](https://docs.reducto.ai/quickstart.md) | Hosted API: parse/extract/split; tables as HTML/MD/JSON/CSV; per-block bounding boxes. | Adjacent general-purpose tool. We did not benchmark it; no comparative claim allowed. |
| **Extend** | [docs.extend.ai](https://docs.extend.ai/overview.md) | Hosted document-processing platform (parse, extract to JSON, classify, split). Citations/confidence not stated on the page. | Adjacent; same as above. |
| **Biobot Analytics** | [biobot.io/about](https://biobot.io/about/) | Wastewater epidemiology. | Different signal entirely; adjacent only. |
| **NCDC / IDSP completeness** | [NCDC IDSP page](https://ncdc.mohfw.gov.in/includes/About/CentresAndDivision/IDSP.php) | IHIP reporting-unit completeness 1 Apr 2025–31 Mar 2026: **S 78.31 %, P 82.01 %, L 83.40 %**; also 1 Apr–31 Aug 2026: S 81.97 %, P 76.50 %, L 76.85 %. Weekly outbreak reporting incl. NIL is mandated. | Confirms CLAUDE.md's figures. The page does **not** mention sharing with the PMO → README sentence deleted (13 Dec sweep). |
| **S·P·L Reporting Monitor** | [surveillance-analysis.github.io](https://surveillance-analysis.github.io/) | District IHIP S/P/L completeness dashboard from user-uploaded IHIP exports; operator not named. | Added to README §02 (item 15). Measures facility reporting, not bulletin listing. |
| **WHO DON593** | [WHO DON593](https://www.who.int/emergencies/disease-outbreak-news/item/2026-DON593), 30 Jan 2026 (rev. 31 Jan) | Two confirmed NiV cases, Barasat, North 24 Parganas; onset "late December 2025"; NIV Pune confirmation 13 Jan; IHR notification to WHO 26 Jan. | K5 anchor (`ground_truth/k5_external.csv`). The bulletin's "date of start" (13 Jan) equals the lab-confirmation date, not onset. |

## 3. What may be claimed (and what may not)

May claim, with this audit as the source:
- In these searches, no public, reusable, row-level dataset of the **2024–26** IDSP weekly outbreak rows with page-level provenance, no per-jurisdiction filing matrix, and no 7-1-7 pre-fill tool for this source was found.
- Published IDSP analyses (BMJ PH 2026, Lancet RH SEA 2025) describe manual or PDF→Excel extraction and do not publish extraction code (no statement found).

Must not claim:
- "Nobody has automated IDSP extraction" (aflip/IDSP 2021; Epi Archive's coverage unknown).
- Any accuracy advantage over Reducto, Extend, Epi Archive or camelot: none were run.
- That 7-1-7 is a WHO framework, unless a WHO primary source is added.
- Adoption, user demand or market size: no evidence was collected.

## 4. Open questions

1. Telangana Nipah counts conflict: Siasat (9 Dec 2026, 10:35 IST, updated 17:24) reports a toll of 7 including unconfirmed deaths, its own meta description says 6; BEACON's headline says six cases including five deaths (page body did not load). Resolved 13 Dec 2026: Telangana DPHFW daily bulletin of 12 Dec 2026 (via Telangana Today) reports 7 confirmed positive cases, 5 deaths, and 579 contacts under surveillance.
2. Licence of the 7-1-7 Assessment Tool .docx: still unverified, so the file stays gitignored and is never committed.
3. Epi Archive's country list and current status: still open; README claims nothing about India coverage.
4. Mardan (KP, Pakistan) 7-1-7 evaluation: resolved 13 Dec (PreventionWeb 105326, §5).
5. EpiClim affiliation and the Frieden et al. author list: resolved in §2 (arXiv v2 HTML; PMC9636000). README claims no EpiClim affiliation.

| checked_by (human) | date |
|---|---|
| Varun Bajpai | 2026-12-13 |

## 5. Submit-day sweep (13 Dec 2026; sources opened by Varun)

| README item | Source | Decision |
|---|---|---|
| PMO sentence | not on the NCDC page | deleted |
| Week 41 snapshot | `data/manifest.csv` (URL + sha256) | manifest cited instead of an archive snapshot |
| 5 IJCM 2024 | [doi:10.4103/ijcm.ijcm_abstract369](https://doi.org/10.4103/ijcm.ijcm_abstract369) (conference abstract IJCM_369A) | kept, link added |
| 6 EpiClim | arXiv 2501.18602 | kept; no affiliation claimed |
| 9 IHME GHDx | [record 565979](https://ghdx.healthdata.org/print/565979) | kept, link added; tables not stated |
| 10 IBM | arXiv 2110.02311 | kept |
| 13 Mardan | [PreventionWeb 105326](https://www.preventionweb.net/quick/105326) | kept |
| old 14 Frontiers 2026 | not found | deleted |
| new 14 IJPH 2024 (Agiwal et al.) | [doi:10.4103/ijph.ijph_488_23](https://doi.org/10.4103/ijph.ijph_488_23) | added: 4,208 outbreaks 2018–22 from "national weekly surveillance data"; source not named in abstract |
| hook line | Lancet RH SEA 2025 covers zoonotic outbreaks | "all-disease" corrected to "zoonotic" |

