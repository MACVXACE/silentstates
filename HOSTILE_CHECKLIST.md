# H20:30 hostile-judge audit (read-only) + H22:30 pre-submit checklist (all 15 must pass)

1. **Fresh clone, clean venv, network off:** `make verify-offline` is green. Paste the stdout into STATE.md.
2. `time make demo-offline` < 10 s.
3. `make check-numbers` is green. Every number in README, SCRIPT and the video narration exists in numbers.json.
4. `git log --reverse | head`: first commit is after Sat 23:30 IST; PREREG.md, SPLIT.md and varun_irr.csv predate the first commit of `a/parse.py` (a/fetch.py may come earlier).
5. `make score-holdout` was run at the `v1.0-freeze` commit, and RESULTS.md records that hash.
6. Wording grep returns zero hits (did not report / silent state / detection delay / meeting 7-1-7 / release delay).
7. No raw PDFs committed: `git ls-files | grep -ci '\.pdf$'` = 0. The template .docx is not committed unless its licence allows it.
8. Every open tag is resolved: `grep -RnE "\[(VERIFY|RE-CHECK|SNAPSHOT|confirm)" README.md demo/ eval/ explorer/` = 0.
9. Telangana figures re-checked against a source dated within 24 h, with the date shown in the README.
10. The matrix legend states that "no outbreak listed" is not a statement about reporting to IHIP (grep-safe wording; decision recorded in STATE.md, 13 Dec). Header-derived and matrix-derived counts are never summed.
11. Every 7-1-7 form shows "Machine pre-fill — human review required", and detection/notification are blank.
12. LIMITATIONS has all 4 items plus the real error (Kurnool), with page links.
13. PRIOR_ART_AUDIT.md has ≥ 12 logged searches with dates; README §02 names all 15 items.
14. AI_USAGE.md names tools, models, which files AI drafted, what humans verified, and the LLM cost.
15. The video is 2:00–3:00, shows the live tool, says "After the headlines." in the first 3 s, and names the other people working on this. Repo is public and the URL opens logged-out.

16. `make docs-check` is OK, and `grep -c "{{" README.md demo/SCRIPT.md` gives 0 and 0.
17. `explorer/timeline_card.html` is shown only if its banner names the person who hand-verified it from PDF pages 13–14 (table row on 13, dated notes on 14). No narrative-date extractor output appears in README, demo or app.
