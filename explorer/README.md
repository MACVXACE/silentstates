# SilentStates app (Lane B)

A local web app over the real pipeline outputs.

```
python explorer/serve.py      # then open http://127.0.0.1:8717
```

It needs only the repo's existing dependencies: pdfplumber, pymupdf and jsonschema, for processing and page previews.

## What it shows
- **Overview, Records, Filing matrix, Quality, Exports.** These read the committed `outputs/`: the real rows from `a/parse.py`, with page links.
- **Process a bulletin.** It runs the real `a/parse.py` and `a/matrix.py` without modifying them, in a subprocess with `SILENTSTATES_OFFLINE=1`. It accepts:
  - an uploaded PDF;
  - a corpus PDF found in `data/raw/`, which is re-parsed and diffed against the committed rows;
  - the synthetic demo bulletin.
- **7-1-7 review.** A draft pre-fill:
  - Detection and notification are left blank for a person to fill in.
  - Text cues are keyword highlights, not a classifier.
  - Reviewer choices are stored only in the browser's localStorage.
  - For corpus rows, it displays the A9 rules pre-fill from `outputs/records_717.csv` via `/api/evidence`; it must not be used to make evaluation labels.

## Demo data
`explorer/demo_bulletin.py` builds an **invented** bulletin: year 2099, districts "Demo District A–G", and a banner on every page. Every row it produces is labelled SYNTHETIC DEMO in the UI. Its rows cannot meet the schema's provenance rules (official hosts, years 2024–26), and the run log says so.

## Safety
- The server binds to 127.0.0.1 only.
- Uploads go to a temp folder (`$SILENTSTATES_UPLOADS`, default `/tmp/silentstates-uploads`), never into the repo.
- The server never reads `ground_truth/` and makes no network calls.
- The only outbound links are the official page links the user clicks.

## Tests
```
python -m pytest -q explorer/tests
```
