// Data source adapter. This is the ONLY module that knows where data comes from.
//
// Today: a static SAMPLE file built by tools/build_sample.py from committed SilentStates outputs,
// restricted to the development split. It is unverified parser output, not validated data.
//
// Later: replace `fetchDataset()` with calls to the approved API contract. Everything else in the site
// consumes the shape returned by `load()` and never fetches on its own. No backend endpoint exists today,
// and nothing here pretends one does.

export const SOURCE = {
  kind: "static-sample",
  url: "data/sample/dataset.json",
  label: "Sample data: development split only, unverified parser output",
};

async function fetchDataset() {
  const ac = new AbortController();
  const timer = setTimeout(() => ac.abort(), 12000);
  let res;
  try {
    res = await fetch(SOURCE.url, { cache: "no-cache", signal: ac.signal });
  } catch (err) {
    clearTimeout(timer);
    throw err.name === "AbortError" ? new Error("Timed out loading sample data") : err;
  }
  clearTimeout(timer);
  if (!res.ok) throw new Error(`Could not load ${SOURCE.url} (HTTP ${res.status})`);
  return res.json();
}

let cached = null;

export function load() {
  if (!cached) cached = fetchDataset().then(index).catch((e) => { cached = null; throw e; });
  return cached;
}

function index(d) {
  const recordsById = new Map(d.records.map((r) => [r.id, r]));
  const formsById = new Map(d.forms.map((f) => [f.id, f]));
  const weeksByKey = new Map(d.weeks.map((w, i) => [w.key, { ...w, i }]));
  const cells = new Map();
  for (const [week, jur, cell, nCur, nLate] of d.matrix) cells.set(week + "|" + jur, { week, jur, cell, nCur, nLate });
  const recordsByCell = new Map();
  for (const r of d.records) {
    const k = r.week + "|" + r.state;
    if (!recordsByCell.has(k)) recordsByCell.set(k, []);
    recordsByCell.get(k).push(r);
  }
  const pageImages = new Set();
  for (const sha of Object.keys(d.pageIndex || {})) {
    for (let p = 1; p <= d.pageIndex[sha]; p++) pageImages.add(sha.slice(0, 12) + "-p" + p);
  }
  return { ...d, recordsById, formsById, weeksByKey, cells, recordsByCell, pageImages,
    weeks: d.weeks.map((w, i) => ({ ...w, i })) };
}

// Page image for a record, only where the source PDF was available to render (development split only).
export function pageImage(ds, rec) {
  const key = rec.pdfSha.slice(0, 12) + "-p" + rec.page;
  return ds.pageImages.has(key) ? `assets/pages/${key}.jpg` : null;
}
