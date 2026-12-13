# Human note (not generated) — companion to `eval/RESULTS.md`

`eval/RESULTS.md` is regenerated in full by `eval/eval.py`, which is frozen. A note appended there would be removed by the
next `make eval` or `make verify-offline`, and the tree would no longer be clean. `eval/` is also a scored path. This note,
which `ground_truth/ANNOTATION_GUIDE.md` line 5 requires, therefore lives here and is linked from `README.md`, `STATE.md`
and `AI_USAGE.md`.

**Machine-drafted label disclosure (ANNOTATION_GUIDE line 5).** The held-out label files scored in `eval/RESULTS.md`,
`ground_truth/k1_rows.csv` and `ground_truth/k3_actions.csv`, were **machine-drafted and then human-verified**:

- An AI transcription tool read screenshots of the 15 held-out PDF pages and drafted the cells.
- Varun Bajpai then checked every row line by line against the source PDFs.
- Both steps happened after `v1.0-code-freeze` (`8ba478b`) locked the parser and the scored outputs.
- The labels were committed in `dc8cc19`, which is tagged `v1.0-freeze`. `make score-holdout` recorded the first score at that commit.

**Varun's attestation (verbatim):** "I formally attest that the AI transcriber saw ONLY the 15 PDF page screenshots I
uploaded and never had access to `outputs/`, `a/`, or any parser rows; I checked the resulting 15 rows line-by-line
against the source PDFs after `v1.0-code-freeze` locked `8ba478b`."

**What this means for the scores.**
- K1 and K3 rest on one annotator.
- **K3: single annotator, κ not computed.** `zainab_irr.csv` was not labelled, so `k3_kappa` is null.
- **K2: header extraction unverified.** No human check of `ground_truth/k2_headers.csv` was done.
- Row 11 (`GJ/GAN/2026/41/1669`) has blank date labels because the source PDF prints raw Excel serial integers (`46063` / `46275`) in those cells.
- The Lane A and Lane B Claude sessions never read a label value; they saw `eval/check_gt.py` counts only.
