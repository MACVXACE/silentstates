# Demo — 2:30, zero slides, real data, one browser + one terminal

**Setup (before recording):**
- `python explorer/serve.py`, with the source PDFs in `data/raw/` so page previews and "Re-parse and compare" work.

**Pre-open tabs:**
1. GitHub README
2. The app at `http://127.0.0.1:8717/#/matrix`
3. A terminal at the repo root
4. `AI_USAGE.md`

**Numbers:** every number spoken comes from `outputs/numbers.json` (this file is rendered from `docs/SCRIPT.src.md`). If K1 is still pending at recording time, say the pending line, not a number.

| t | Screen | Voice (verbatim) |
|---|---|---|
| 0:00 | README hook | "After the headlines." |
| 0:02 | same | "Nipah made headlines in West Bengal in January and in Telangana this week. When the headlines leave, India's only public national record of each outbreak is a weekly PDF bulletin." |
| 0:12 | app, filing matrix, 2026 → West Bengal, week 3 | "SilentStates turns all {{n_bulletins}} bulletins from 2024 to 2026 into {{rows_total}} page-linked rows and this matrix: which State or UT appears in the bulletin each week. Empty means no outbreak listed in the public bulletin, nothing more." |
| 0:27 | click the cell → the Nipah row → drawer: page image + official link | "Every row opens on its exact source page, with the printed text next to what we normalised." |
| 0:37 | drawer: "Dated evidence in the notes" | "Here's what the table hides. Its date of start is 13 January, which is when the lab confirmed. The notes say the patients were admitted on 4 January, sampled on 11 January, and one died on 12 February. We pull every such date out with the exact sentence it came from." |
| 0:55 | README "Finding in progress" | "Across the corpus, {{tl_rows_with_date}} rows carry dates in their notes. Where the notes date an exposure or onset, it's usually earlier than the table's date of start. That's a candidate finding, and a human spot check decides whether we can claim it." |
| 1:10 | app, 7-1-7 review for the Nipah row | "From any row we draft the official 7-1-7 review. Detection and notification stay blank, because the bulletin can't separate them. Each early-response action is backed by quoted text, and the dated evidence is shown alongside for the reviewer." |
| 1:25 | terminal: `make verify-offline` | "From a fresh clone, with the network blocked, this checks the schema, runs our tests, replays the model calls from cache, re-scores, and re-renders the README from numbers.json." |
| 1:38 | `eval/REPRODUCE.md` | "On a second machine, re-parsing the {{n_bulletins}} source PDFs reproduced every committed output byte for byte, and 32 golden-page tests pass on the real bulletins." |
| 1:48 | `eval/RESULTS.md` K1 | "Extraction accuracy on 15 held-out rows against two pdfplumber baselines: {{k1_ours}}." |
| 1:58 | app, Quality → interval outliers → Kurnool | "A real error we keep: a {{kurnool_interval_days}}-day start-to-report gap. It's flagged, linked to its page, and kept out of every headline number." |
| 2:08 | README §02 | "Who else works on this: NCDC itself, the Lancet South-East Asia and BMJ Public Health teams, who still extract these PDFs by hand, EpiClim, a 2021 open notebook, Los Alamos's Epi Archive, temporal-extraction research like THEE, and the 7-1-7 Alliance, whose form we fill." |
| 2:22 | `AI_USAGE.md` | "How we used AI is written down here. Next: errata to IDSP and a weekly auto-parse." |
| 2:30 | (stop) | |

**If you're over time, cut in this order:**
1. The 1:38 reproduction line (keep it in the README).
2. The 1:25 terminal beat.

**Never cut:** the hook, the Nipah dates, the matrix honesty line, K1 (number or "pending"), the real error, prior art.
