# SilentStates website (static, sample data)

Live: https://macvxace.github.io/silentstates/ (served from the `gh-pages` branch of MACVXACE/silentstates; the parser, outputs and checks are on `main`).

Light, motion-led landing page: a CSS 3D ring of real development-split bulletin pages orbits the headline and, on scroll,
gathers into a glass lens that holds the sample matrix (`js/lens.js`); step cards, a walkthrough stage, an evidence viewer,
the matrix, 7-1-7 drafts, limits and a run section follow. Under 900px wide, under 600px tall or with reduced motion the story
is not pinned and the spin stops. Built by Zainab Jamshed with Claude, 2026-12-13.

A landing page (`index.html`) and an interactive workspace (`app.html`) for SilentStates.
Static HTML/CSS/JS. No framework, no npm packages, no backend, no network calls at runtime.

## Run
```
git clone -b gh-pages --depth 1 https://github.com/MACVXACE/silentstates silentstates-site
python3 -m http.server 8082 --directory silentstates-site
# then open http://localhost:8082
```
All paths are relative, so the site works at a domain root or under a subpath such as `/silentstates/`.
Opening `index.html` straight from disk will not load data (browsers block `fetch` on file://); the page shows an error state saying so.

## Data: what is real, what is sample
- `data/sample/dataset.json` is built by `tools/build_sample.py` from committed SilentStates outputs
  (`outputs/outbreaks.csv`, `records_717.csv`, `filing_matrix.csv`, `week_headers.csv`, `data/manifest.csv`)
  at commit ee0a5db. It is **unverified parser output**.
- Only bulletins whose rows are all in the **DEV** frame of the proposed v0.3 frame assignment are included
  (63 of 145 weeks, 3,047 rows, 325 7-1-7 drafts). TEST, quarantine, holdout and exposed weeks are excluded;
  the matrix shows those weeks hatched as "not in this sample" with no values.
- `assets/pages/*.jpg` are page renders of the two DEV bulletins available locally
  (24052485791772688905.pdf = 2026 W3, 86962910081768972316.pdf = 2025 W49), made by `tools/render_pages.py`.
- The highlight boxes in the landing-page walkthrough were positioned by hand for that one page. The parser does not output coordinates.
- Review decisions in the workspace are held in memory only. They are not saved, not sent, and are not evaluation labels.
- Numbers on the landing page (145 bulletins, 7,006 rows, 780 forms) are from the committed `outputs/numbers.json`.

## Swapping in a real API
`js/data.js` is the only module that knows where data comes from. Replace `fetchDataset()` with calls to the
approved API and return the same shape (`meta, weeks, headers, matrix, records, forms, pageIndex`). No endpoint exists today.

## Rebuild the sample
```
python3 -I tools/build_sample.py <repo>/outputs <repo>/data/manifest.csv <frame_assignment.csv> data/sample <commit>
<venv with pypdfium2>/bin/python tools/render_pages.py assets/pages <DEV pdf> [<DEV pdf> ...]   # DEV PDFs only
```

## Files
- `index.html`, `app.html`
- `css/tokens.css` (design tokens), `base.css` (shared components), `landing.css`, `app.css`, `fonts.css`
- `js/data.js` (data adapter), `shared.js` (helpers, flag vocabulary, matrix renderer), `views.js` (7-1-7 draft view),
  `landing.js`, `app.js` (workspace), `export.js` (CSV + dependency-free XLSX)
- `assets/fonts/` Newsreader, Inter, JetBrains Mono (SIL OFL, latin subset, self-hosted)
- `assets/thumbs/` 360px thumbnails of the two development-split bulletins, used by the 3D ring

## Known limits
- XLSX files are checked structurally (valid zip, well-formed XML), not yet opened in Excel or LibreOffice.
- Hero matrix scrolls horizontally on phones.
- Tested in headless Chrome only (desktop 1440, tablet 820, phone 390). Not tested in Safari or Firefox.
