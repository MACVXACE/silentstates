# Demo — 2:30, zero slides, Chrome + one terminal

Pre-open tabs:
1. GitHub README
2. The IDSP index
3. The Wk 49 2025 PDF, page 2 (leftover "48th week" heading; STATE.md P3 decision 2: no combined bulletin exists in the corpus)
4. explorer/matrix.html (BMJ PH Methods paragraph in tab 3b)
5. The 7-1-7 .docx (rendered)
6. AI_USAGE.md

| t | Screen | Voice (verbatim) |
|---|---|---|
| 0:00 | README hook | "After the headlines." |
| 0:02 | same | "Nipah made headlines in West Bengal in January and in Telangana this week. When the headlines leave, this is India's only public national record of an outbreak:" |
| 0:12 | IDSP index → Wk 49 2025 PDF, page 2 | "a weekly PDF, with headings left over from the previous week and dates broken across lines." |
| 0:22 | BMJ PH 2026 Methods paragraph (PMC13479492) | "In May 2026, a published study still pulled 774 dengue outbreaks out of these PDFs by manual review. One disease, by hand." |
| 0:30 | terminal: `make verify-offline` (fresh clone, network off) | "From a fresh clone, offline, this verifies all {{n_bulletins}} parsed bulletins, runs our tests, replays the LLM cache, and checks every README number against numbers.json." |
| 0:40 | click a row's `#page=` link → PDF opens on that page | "Every row links back to its exact page." |
| 0:50 | eval/RESULTS.md K1 table | "On 15 held-out rows we never looked at while building, the best pdfplumber baseline gets {{k1_baseline}}. We get {{k1_ours}}." (If PREREG demotes K1, say the demoted sentence from RESULTS.md instead.) |
| 1:05 | matrix.html, Wk 3 2026 column | "In the week of the West Bengal Nipah cluster, the bulletin header shows {{wk3_2026_header_submitted}} of 36 jurisdictions filing. Grey means no outbreak listed in the public bulletin. It says nothing about what a state sent to IHIP, which is not public." |
| 1:25 | .docx | "For any row, we pre-fill the official 7-1-7 Assessment Tool. Detection and notification dates stay blank because the bulletin can't separate them, and a human has to review it." |
| 1:40 | ablation table | "Reading the seven early-response actions: free rules score {{k3_rules_f1}}; a cheap LLM scores {{k3_llm_f1}} for ${{k3_llm_cost}}." |
| 1:50 | interval_outliers.csv → Kurnool row → PDF page | "Here's a real error we can't fix: a 203-day gap from start to report. We keep it, flag it, and exclude it from every headline number." |
| 2:05 | README §02 | "Who else works on this: NCDC itself, the *Lancet* SE Asia and *BMJ Public Health* teams, EpiClim, a 2021 open notebook that extracted these PDFs, Los Alamos's Epi Archive, and the 7-1-7 Alliance, whose form we fill. We found no public, page-linked dataset of the 2024–26 bulletins." |
| 2:18 | AI_USAGE.md | "Next: errata to IDSP, a weekly auto-parse, and an adapter for another WHO member's bulletin. How we used AI is in AI_USAGE.md." |
| 2:28 | README | (stop) |

**If you're over time, cut in this order:**
1. The 0:22 BMJ beat (keep it in the README).
2. The ablation beat (one sentence).
3. The `#page` click.

Never cut: the hook, K1, the matrix honesty line, the real error, prior art.
