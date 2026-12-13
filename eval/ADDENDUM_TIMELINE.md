# Pre-registration addendum: dated evidence from bulletin notes (exploratory)

Committed before any human spot check. It does **not** change `eval/PREREG.md`, K1–K5, the SPLIT or the holdout.

## Why
K5 found that the bulletin's "date of start" for the West Bengal Nipah row (13 Jan 2026) matches WHO DON593's
lab-confirmation date, not symptom onset. The same row's notes say the patients were "admitted on 04.01.2026",
samples were sent "on 11.01.2026", and the female patient "died on 12.02.2026". A 7-1-7 reviewer needs those
dates separately, with the sentence each one came from.

## What `exploratory/timeline.py` does
- **Finds** every explicit date in `action_text`: numeric day-first dates, dates written with month names, and
  source typos with mixed separators that have a 4-digit year.
- **Infers the year** when the note omits it, from the bulletin week (flag `year_inferred`).
- **Assigns an event type** from a fixed cue list: exposure, onset, admission, sample, result, death, response,
  other. The cue is the nearest one in the same sentence, preferring cues before the date.
- **Quotes the source:** stores the exact sentence and its character offsets. Every quote is asserted to be
  verbatim.
- **Leaves the data alone:** it never changes `outputs/outbreaks.csv` and never fills a 7-1-7 milestone.

## Claims and their status
| Claim | Status before the spot check |
|---|---|
| Share of rows with ≥ 1 explicit in-window date in the notes (`tl_rows_with_date_pct`) | Reportable as a descriptive count. It depends on date *detection* only. |
| Event-type counts and "notes put exposure/onset before the table's date of start" (`tl_emergence_before_start_*`) | **Not claimable** until the spot check passes. It depends on cue-based typing. |
| Recall (dates the extractor misses) | **Not measured.** It would need full-note labels. Stated as a limitation. |

## Spot check (human, text-only)
- **Draw:** `python -m exploratory.spotcheck draw`.
  - Seed `20261213`, 40 in-window mentions, uniform over all eligible mentions.
  - Mentions from the 25 SPLIT bulletins and the golden pages are excluded, so the K1/K3 holdout stays untouched.
  - The sheet's sha256 is printed and recorded in STATE.md at draw time.
- **Checker:** a person, not an AI. For each item, read the quote and fill in:
  - `date_correct`: 1 if `extracted_date` is the date the quote's date text means (day-first, year as written or obvious from context), else 0.
  - `type_correct`: 1 if `extracted_type` is the event the date belongs to in the quote, else 0. If 0, write the correct type in `correct_type_if_wrong`.
  - `checker`: initials.
- **Score:** `python -m exploratory.spotcheck score` gives precision with Wilson 95% CIs and merges `tl_spot_*` into numbers.json.
- **Pass bars:** date precision ≥ 0.95 AND type precision ≥ 0.80.
- **If it fails:**
  - The README reports only the detection coverage and the raw quotes.
  - The "emergence before date of start" statistic is withdrawn.
  - The failing numbers are reported as they are.

## Limitations
- Cue typing is a heuristic. It is not a 7-1-7 milestone decision.
- Only explicit dates count. "Two days later" and "last week" are not resolved.
- About one row in ten carries any date, so most rows give no extra evidence.
- 40 items give wide intervals.

## Prior art
Event-date extraction for epidemic intelligence is established:
- THEE-TimeML / TheeBank (Niu et al., LREC 2020), temporal annotation for event-based surveillance;
- EpiTator / GRITS, date extraction from outbreak reports;
- JRC's LLM extraction from ProMED and WHO DON (2024).

What is specific here:
- the source is India's official IDSP bulletin notes;
- every date carries its verbatim quote;
- the dates are compared against the bulletin's own "date of start".

No novelty claim beyond that.
