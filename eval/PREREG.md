# SilentStates — Pre-registration (eval/PREREG.md)

Committed before any line of `a/parse.py` exists. The git timestamp of this file is the pre-registration timestamp.
Every number in README.md and demo/SCRIPT.md must come from `outputs/numbers.json`, which `make check-numbers` enforces.

## 0. Splits and blinding (fixed now, before parsing)

- **Sampling frame:** (pdf_sha256, page) pairs from `data/manifest.csv` × table pages. Rows cannot be sampled before parsing, so we sample *positions*:
  - `SEED = 20261212`.
  - Draw 25 (pdf, table_page, k) triples, where k is the k-th UID-anchored row on that page counted top-down by a human.
  - **Exclude** every page used in `tests/golden/`.
  - Store the draw in `ground_truth/SPLIT.md` together with the sha256 of the draw list. Commit it before H3.
- **IRR set (10 rows) → `ground_truth/varun_irr.csv`.**
  - Varun hand-labels these from the PDF *before touching a/parse.py*.
  - Zainab labels the same 10 independently, without seeing Varun's file. Labels: K1 fields + K3 actions.
- **Held-out set (15 rows) → `ground_truth/k1_rows.csv`.**
  - Labelled by Zainab only. Varun never opens these pages.
  - If solo: Varun labels them **after** the `v1.0-freeze` tag, so the parser is frozen before he sees them.
- **Score once.**
  - K1 and K3 on the held-out 15 are scored exactly once, at freeze. Record the commit hash in `eval/RESULTS.md`.
  - Any parser change after that is reported as a second, labelled score. The first one is never overwritten.

## 1. Metrics

### K1 — Extraction accuracy (headline method delta)
- **Unit:** field decision. 15 rows × 8 fields = 120 decisions.
- **Fields:** uid, state, district, disease_raw, cases, deaths, date_start, date_reported.
- **Exact-match rules:**
  - Dates are normalized to ISO.
  - Strings: casefold + whitespace collapse. No fuzzy credit.
- **Arms:**
  - `naive_default`: `pdfplumber.Page.extract_tables()` with defaults.
  - `naive_tuned`: `extract_tables(table_settings={"vertical_strategy":"text","horizontal_strategy":"text"})`.
  - `ours`: `a/parse.py`.
  - Row alignment for the baselines: match on the uid string; an unmatched row scores 0 on all 8 fields.
- **Report:** accuracy + Wilson 95% CI per arm and per field.
- **Pass bar:** `ours ≥ 0.95` AND the Wilson lower bound of `ours` exceeds the upper bound of the *best* baseline.
- **Demotion rules:**
  - Δ(ours − best baseline) < 10 pp, or CIs overlap → README states "comparable to a tuned baseline". The headline switches to the World delta (§2).
  - `ours` < 0.90 → K1 is reported only in LIMITATIONS, with the error taxonomy.

### K2 — Header reconciliation (completeness of the public bulletin)
- **Unit:** bulletin.
- **Report:**
  - % with header present.
  - % `consistent`.
  - count of `header_below_listed` (→ `outputs/errata.csv`).
  - Distribution of `36 − header_submitted_incl_nil` (jurisdictions with no filing in the public bulletin).
- **Hand check:** Zainab verifies the header values on 10 seeded bulletins.
- **Pass bar:** 10/10 match. Otherwise K2 is demoted to "header extraction unverified".
- **Wording rule:** the matrix-derived count and the header-derived count are **never added together**. Each is quoted with its source.

### K3 — Early-response actions: Rules vs cheap LLM (ablation)
- **Unit:** decision. 15 held-out rows × 7 early-response actions = 105.
- **Label:** `evidenced_in_text` / `not_evidenced`, from `action_text` only.
- **Arms:**
  - `rules`: keyword/regex, deterministic, $0.
  - `llm`: one cheap model, temperature 0, fixed prompt hash. Every response is cached in `outputs/llm_cache.jsonl`. Hard budget cap: USD 5.
- **Report:** macro-F1, accuracy + Wilson CI, USD cost, seconds.
- **IRR:** Cohen's κ on the 10-row IRR set (70 decisions).
  - κ < 0.6 → K3 is reported as "action labels are not reliable enough to score", and the forms ship with every action marked for human review.
- **Demotion:** |ΔF1| < 0.05 → "no meaningful difference; we ship rules (free, deterministic)".

### K4 — Start→report interval (a proxy, NOT 7-1-7 detection)
- **Population:** `quality = clean`, `section = current_week`, both dates present.
- **Report:**
  - median, IQR, share ≤ 7 days (Wilson CI).
  - count excluded per reason.
  - Sensitivity run including flagged rows.
  - Every row > 60 days is listed by `page_anchor` in `outputs/interval_outliers.csv`.
- **K4b (comparability):**
  - share of all rows that sit in the `late_reported` section, 2024–26.
  - This is reported *beside* the Lancet Reg Health SE Asia 2025 figure, never as a trend claim against it. The definitions may differ.
- **Forbidden phrasing:** "% meeting 7-1-7", "detection delay", "states were slow".

### K5 — External date check
- **Set:** ≤ 5 bulletin rows with independent dated public sources. Anchor: the West Bengal Nipah row vs WHO DON593.
- **Report:** per-event table of bulletin dates vs source dates and the difference in days. Descriptive only, no statistics.

## 2. Headline table (filled only from numbers.json)

| Axis | Before | After |
|---|---|---|
| World: public row-level dataset of 2024–26 IDSP outbreak rows with page provenance | 0 found (PRIOR_ART_AUDIT.md, 12 logged searches) | `{{rows_total}}` rows (`{{rows_clean}}` clean) from `{{n_bulletins}}` bulletins |
| World: per-jurisdiction filing matrix | 0 found | 36 × `{{n_bulletins}}` cells |
| World: 7-1-7 Assessment Tool pre-fills | 0 | `{{n_forms}}` (human review required) |
| Method (K1, 15 unseen rows) | best baseline `{{k1_baseline}}` | ours `{{k1_ours}}` |
| Ablation (K3, 105 decisions) | rules F1 `{{k3_rules_f1}}` ($0) | LLM F1 `{{k3_llm_f1}}` (${{k3_llm_cost}}) |

## 3. Limitations stated up front
1. **The bulletin is not IHIP.** India has run IHIP since April 2021. "No filing in the public bulletin" is not "did not report". NCDC separately publishes aggregate reporting-unit completeness; we do not measure that.
2. **Dates are proxies.** We see "date of start" and "date of reporting" only. Detection and notification are not separable, and response completion dates are absent. Forms are machine pre-fills that need human review.
3. **Survivorship.** Only outbreaks that reached the national bulletin are visible. Undetected outbreaks are invisible. We make no release-delay claim.
4. **Small blinded eval.** 15 held-out rows, 105 action decisions, one annotator if solo. Confidence intervals are wide and reported.

## 4. numbers.json required keys
`rows_total, rows_clean, n_bulletins, n_weeks_covered, n_forms, k1_ours, k1_ours_ci, k1_naive_default, k1_naive_tuned, k1_baseline, k2_header_present_pct, k2_consistent_pct, k2_errata_n, k3_rules_f1, k3_llm_f1, k3_llm_cost, k3_kappa, k4_median, k4_iqr, k4_le7_share, k4_le7_ci, k4b_late_share, wk3_2026_header_submitted, freeze_commit`
