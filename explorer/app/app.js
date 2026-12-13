/* SilentStates app (Lane B). Vanilla JS, no dependencies, no network calls beyond the local server (explorer/serve.py).
 * Data sources, always labelled on screen:
 *   corpus  = committed outputs/ produced by a/parse.py (real IDSP bulletins, real rows)
 *   session = rows produced in this browser session by running a/parse.py on an uploaded PDF or the synthetic demo PDF
 */
"use strict";

// ------------------------------------------------------------------ constants --------------------------------
const BLOCKING = new Set(["uid_unparsed", "date_unparsed", "state_unresolved", "cases_unparsed", "interval_negative",
  "interval_gt_60d", "section_ambiguous"]);
const FLAG_INFO = {
  uid_split_repaired: "The outbreak ID was printed across two lines and was re-joined.",
  uid_missing_week_segment: "The printed ID has no week segment (e.g. KL/TSR/2025/123).",
  uid_unparsed: "The printed ID does not have a valid shape. The printed text is kept in uid_raw.",
  date_split_repaired: "A date was split across lines in the PDF and was re-joined.",
  date_format_slash: "A date was printed with slashes instead of dashes and was normalised.",
  date_unparsed: "A date could not be read reliably. The printed text is kept.",
  office_line_stripped: "An e-office stamp line printed inside the table was removed from the cell text.",
  combined_bulletin: "The bulletin covers more than one epidemiological week.",
  state_fuzzy_matched: "The State column matched a canonical name only approximately.",
  state_unresolved: "The State column did not resolve to one of the 36 jurisdictions.",
  cases_unparsed: "The cases cell is not a plain number.",
  deaths_unparsed: "The deaths cell is not a plain number (non-blocking).",
  interval_negative: "The start date is after the reporting date.",
  interval_gt_60d: "More than 60 days between start and reporting dates; worth checking on the page.",
  section_ambiguous: "The row's table section (current week vs late) is unclear, e.g. a follow-up table.",
};
const ACTIONS = [
  { n: 1, key: "investigate", name: "Investigation or team deployed", color: "#338ced",
    re: /\b(RRT|rapid response team|investigat\w*|house[- ]to[- ]house|active (?:case )?search|active (?:fever )?surveillance|visited|door[- ]to[- ]door)\b/gi },
  { n: 2, key: "epi", name: "Epidemiological analysis / risk assessment", color: "#e76624",
    re: /\b(line[- ]?list\w*|epi(?:demic)?[- ]curve|risk assessment|analy[sz]\w*|source (?:of|was) identified)\b/gi },
  { n: 3, key: "lab", name: "Laboratory confirmation", color: "#00a888",
    re: /\b(samples?|tested|lab(?:oratory)?|ELISA|RT-?PCR|PCR|culture|IgM|positive)\b/gi },
  { n: 4, key: "case", name: "Case management / infection prevention", color: "#d28e05",
    re: /\b(treated|treatment|admitted|hospitali[sz]\w*|referred|isolat\w*|infection prevention|ORS)\b/gi },
  { n: 5, key: "community", name: "Community countermeasures", color: "#e24d8b",
    re: /\b(chlorinat\w*|fogging|vector control|source reduction|larv\w*|vaccinat\w*|immuni[sz]\w*|prophyla\w*|disinfect\w*|halogen\w*)\b/gi },
  { n: 6, key: "riskcomm", name: "Risk communication / community engagement", color: "#0aac23",
    re: /\b(health education|awareness|IEC|community meetings?|sensiti[sz]\w*)\b/gi },
  { n: 7, key: "coord", name: "Coordination mechanism", color: "#9887ef",
    re: /\b(coordinat\w*|inter-?sectoral|joint team|committee|meeting with)\b/gi },
];
const REVIEW_CHOICES = [["", "Not reviewed"], ["yes", "Evidenced"], ["no", "Not evidenced"], ["unclear", "Unclear"]];
const FEATURED = { nipah: "e42c3d855a49172d", kurnool: "4c5a14776890ab3a" };
const PAGE_SIZE = 50;

// ------------------------------------------------------------------ state --------------------------------------
const S = {
  summary: null, records: null, byId: new Map(), matrix: null, quality: null, bulletins: null,
  session: JSON.parse(sessionStorage.getItem("ss-session") || '{"records":[],"jobs":[]}'),
  reviews: JSON.parse(localStorage.getItem("ss-reviews") || "{}"),
  rec: { dataset: "corpus", q: "", year: "", state: "", disease: "", section: "", quality: "", flag: "", sha: "", sort: "bulletin", dir: 1, page: 0 },
  proc: { tab: "demo", file: null, selSha: "", job: null, poll: null, bq: "" },
  mx: { year: "", sort: "canonical", sel: null, q: "" },
  review: { id: "", q: "", onlyReviewed: false },
};
for (const r of S.session.records) S.byId.set(r.row_id + "@s", r);

// ------------------------------------------------------------------ utils ---------------------------------------
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fmt = (n) => (n == null ? "—" : typeof n === "number" ? n.toLocaleString("en-IN") : String(n));
const pct = (x, d = 1) => (x == null ? "—" : (100 * x).toFixed(d) + "%");
const wk = (r) => (r.epi_week_first === r.epi_week_last ? `wk ${r.epi_week_first}` : `wk ${r.epi_week_first}–${r.epi_week_last}`);
const debounce = (fn, ms = 180) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const icon = {
  search: '<svg viewBox="0 0 20 20"><circle cx="9" cy="9" r="5.5"/><path d="m13.5 13.5 3.5 3.5"/></svg>',
  ext: '<svg viewBox="0 0 20 20"><path d="M11 4h5v5M16 4l-7 7M14 12v4H4V6h4"/></svg>',
  dl: '<svg viewBox="0 0 20 20"><path d="M10 3v10M6 9l4 4 4-4M4 17h12"/></svg>',
  play: '<svg viewBox="0 0 20 20"><path d="M6 4l10 6-10 6z"/></svg>',
  x: '<svg viewBox="0 0 20 20"><path d="M5 5l10 10M15 5 5 15"/></svg>',
  check: '<svg viewBox="0 0 20 20"><path d="M4 10.5 8 14l8-9"/></svg>',
  warn: '<svg viewBox="0 0 20 20"><path d="M10 3 2 17h16zM10 8v4M10 14.5v.01"/></svg>',
  info: '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="7"/><path d="M10 9v5M10 6.5v.01"/></svg>',
  arrow: '<svg viewBox="0 0 20 20"><path d="M4 10h12M11 5l5 5-5 5"/></svg>',
  copy: '<svg viewBox="0 0 20 20"><rect x="7" y="7" width="9" height="9" rx="2"/><path d="M4 13V5a1 1 0 0 1 1-1h8"/></svg>',
  upload: '<svg viewBox="0 0 40 40"><path d="M20 26V10M13 17l7-7 7 7M8 28v4h24v-4"/></svg>',
  dot: '<svg viewBox="0 0 20 20"><circle cx="10" cy="10" r="3" fill="currentColor"/></svg>',
};

async function api(path, opts) {
  const res = await fetch(path, opts);
  let body = null;
  try { body = await res.json(); } catch (_) { /* non-JSON */ }
  if (!res.ok) throw new Error((body && body.error) || `${res.status} ${res.statusText}`);
  return body;
}
function toast(msg) {
  const t = $("#toast"); t.textContent = msg; t.hidden = false;
  clearTimeout(toast._t); toast._t = setTimeout(() => (t.hidden = true), 2600);
}
function download(name, text, mime = "text/csv;charset=utf-8") {
  const blob = text instanceof Blob ? text : new Blob([text], { type: mime });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  toast(`Downloaded ${name}`);
}
function csvCell(v) {
  if (v == null) return "";
  if (typeof v === "object") v = JSON.stringify(v);
  v = String(v);
  return /[",\n\r]/.test(v) ? `"${v.replace(/"/g, '""')}"` : v;
}
const toCSV = (rows, cols) => [cols.join(","), ...rows.map((r) => cols.map((c) => csvCell(r[c])).join(","))].join("\n") + "\n";
const EXPORT_COLS = ["row_id", "uid", "uid_raw", "section", "state", "district", "disease_raw", "cases", "deaths", "date_start",
  "date_reported", "date_start_raw", "date_reported_raw", "interval_days_proxy", "status", "quality", "flags", "bulletin_year",
  "epi_week_first", "epi_week_last", "pdf_sha256", "page", "page_anchor", "action_text", "dataset"];
async function copyText(text, label = "Copied") {
  try { await navigator.clipboard.writeText(text); toast(label); }
  catch (_) {
    const ta = document.createElement("textarea"); ta.value = text; document.body.appendChild(ta); ta.select();
    try { document.execCommand("copy"); toast(label); } catch (e) { toast("Copy failed: select the text manually"); }
    ta.remove();
  }
}
function saveSession() { sessionStorage.setItem("ss-session", JSON.stringify(S.session)); }
function saveReviews() { localStorage.setItem("ss-reviews", JSON.stringify(S.reviews)); }
const isOfficial = (url) => /^https:\/\/(idsp\.mohfw\.gov\.in|drive\.google\.com)\//.test(url || "");
const hostOf = (url) => (url || "").replace(/^https?:\/\//, "").split("/")[0];
const recKey = (r) => r.row_id + (r.dataset === "corpus" ? "" : "@s");
function datasetBadge(r) {
  if (r.dataset === "demo") return '<span class="badge demo" title="Invented data from the synthetic demo bulletin">SYNTHETIC DEMO</span>';
  if (r.dataset === "upload") return '<span class="badge demo" title="Parsed from a PDF uploaded in this session; not part of the corpus">UPLOAD · NOT IN CORPUS</span>';
  if (r.dataset === "corpus-rerun") return '<span class="badge accent" title="Re-parsed in this session from a pinned corpus PDF">RE-PARSED</span>';
  return "";
}
const qualityBadge = (r) => r.quality === "clean"
  ? `<span class="badge good">${icon.check}Clean</span>`
  : `<span class="badge warn" title="At least one blocking flag: excluded from headline numbers, kept in the data">${icon.warn}Flagged</span>`;
const sectionBadge = (r) => r.section === "late_reported" ? '<span class="badge late">Late listing</span>' : '<span class="badge">Current week</span>';

// ------------------------------------------------------------------ data -----------------------------------------
async function loadSummary() {
  if (!S.summary) S.summary = await api("/api/summary");
  return S.summary;
}
async function loadRecords() {
  if (S.records) return S.records;
  const { columns, rows } = await api("/api/records");
  S.records = rows.map((a) => { const o = { dataset: "corpus" }; columns.forEach((c, i) => (o[c] = a[i])); return o; });
  for (const r of S.records) S.byId.set(r.row_id, r);
  S.facets = {
    years: [...new Set(S.records.map((r) => r.bulletin_year))].sort(),
    states: (S.summary ? S.summary.jurisdictions : [...new Set(S.records.map((r) => r.state).filter(Boolean))]).slice(),
    diseases: Object.entries(S.records.reduce((m, r) => ((m[r.disease_raw] = (m[r.disease_raw] || 0) + 1), m), {}))
      .sort((a, b) => b[1] - a[1]),
    flags: Object.entries(S.records.reduce((m, r) => (r.flags.forEach((f) => (m[f] = (m[f] || 0) + 1)), m), {})).sort((a, b) => b[1] - a[1]),
  };
  return S.records;
}
async function loadMatrix() { if (!S.matrix) S.matrix = await api("/api/matrix"); return S.matrix; }
const TL_COLOR = { exposure: "#e24d8b", onset: "#e76624", admission: "#d28e05", sample: "#00a888", result: "#338ced",
  death: "#dc3c3d", response: "#0aac23", other: "#6f7884" };
async function loadEvidence(rowId) {
  S.ev = S.ev || new Map();
  if (!S.ev.has(rowId)) S.ev.set(rowId, await api(`/api/evidence?row_id=${encodeURIComponent(rowId)}`));
  return S.ev.get(rowId);
}
function quoteMark(quote, dateText, color) {
  const i = quote.indexOf(dateText);
  if (i < 0) return esc(quote);
  return esc(quote.slice(0, i)) + `<span class="hl" style="--hc:${color}">${esc(dateText)}</span>` + esc(quote.slice(i + dateText.length));
}
function timelineHTML(ev, r) {
  const tl = (ev && ev.timeline) || [];
  if (!tl.length) return '<p class="muted small">No explicit dates in this row\'s notes. (About one row in ten has any.)</p>';
  const rows = [...tl].sort((a, b) => a.date.localeCompare(b.date));
  const tbl = [{ date: r.date_start, event_type: "table", label: "Bulletin table: date of start" },
    { date: r.date_reported, event_type: "table", label: "Bulletin table: date of reporting" }].filter((x) => x.date);
  const all = rows.map((m) => ({ ...m, label: m.event_type })).concat(tbl).sort((a, b) => a.date.localeCompare(b.date));
  return `<ol class="timeline" style="margin-top:4px">${all.map((m) => m.event_type === "table"
      ? `<li><span class="ic" style="background:var(--surface-3)">${icon.dot}</span><div class="t"><span class="mono">${esc(m.date)}</span><span class="sec">table</span></div><div class="d">${esc(m.label)}</div></li>`
      : `<li><span class="ic" style="background:color-mix(in srgb, ${TL_COLOR[m.event_type] || "#888"} 25%, transparent)">${icon.dot}</span>
          <div class="t"><span class="mono">${esc(m.date)}${m.year_inferred ? ' <span class="badge" title="year inferred from the bulletin week">year inferred</span>' : ""}${m.in_window ? "" : ' <span class="badge warn" title="outside the bulletin window; check the page">out of window</span>'}</span><span class="sec">${esc(m.event_type)}</span></div>
          <div class="d">“${quoteMark(m.quote, m.date_text, TL_COLOR[m.event_type] || "#888")}”</div></li>`).join("")}</ol>
    <p class="small faint" style="margin-top:6px">Every date is quoted verbatim from the notes. Event types come from cue words, an exploratory heuristic that a human spot check is still to measure (eval/ADDENDUM_TIMELINE.md). They are evidence for a reviewer, not 7-1-7 milestones.</p>`;
}
async function loadQuality() { if (!S.quality) S.quality = await api("/api/quality"); return S.quality; }
async function loadBulletins() { if (!S.bulletins) S.bulletins = await api("/api/bulletins"); return S.bulletins; }
const getRecord = (key) => S.byId.get(key);

// ------------------------------------------------------------------ router ----------------------------------------
const ROUTES = { "": viewOverview, process: viewProcess, records: viewRecords, matrix: viewMatrix, review: viewReview,
  quality: viewQuality, exports: viewExports, method: viewMethod };
function parseHash() {
  const h = location.hash.replace(/^#\/?/, "");
  const [path, qs] = h.split("?");
  return { route: path || "", params: new URLSearchParams(qs || "") };
}
async function render() {
  const { route, params } = parseHash();
  $("#tip").hidden = true;
  const fn = ROUTES[route] || viewOverview;
  $$(".nav a").forEach((a) => a.classList.toggle("active", (a.dataset.route === "overview" ? "" : a.dataset.route) === route));
  const view = $("#view");
  view.className = "view" + (route === "matrix" ? " wide" : "");
  view.style.animation = "none"; void view.offsetWidth; view.style.animation = "";
  view.innerHTML = '<div class="empty"><p class="muted">Loading…</p></div>';
  try { await fn(view, params); }
  catch (e) {
    view.innerHTML = `<div class="empty"><h3>Could not load this view</h3><p>${esc(e.message)}</p>
      <p class="small faint" style="margin-top:8px">Is the local server running? Start it with <code>python explorer/serve.py</code>.</p></div>`;
  }
  const t = { "": "Overview", process: "Process a bulletin", records: "Records", matrix: "Filing matrix", review: "7-1-7 review",
    quality: "Quality & evaluation", exports: "Exports", method: "Method & limits" }[route] || "Overview";
  document.title = `${t} · SilentStates`;
}
function go(hash) { if (location.hash === hash) render(); else location.hash = hash; }

// ------------------------------------------------------------------ overview ---------------------------------------
async function viewOverview(v) {
  const [sum, mx] = await Promise.all([loadSummary(), loadMatrix()]);
  const n = sum.numbers;
  const flagged = sum.n_records - sum.n_clean;
  const last = mx.bulletins.length;
  const take = Math.min(52, last);
  const cols = mx.bulletins.slice(last - take);
  const mini = mx.jurisdictions.map((_, i) => cols.map((_, k) => mx.cell[i][last - take + k])).flat();
  const first = mx.bulletins[last - take], lastB = mx.bulletins[last - 1];
  v.innerHTML = `
  <section class="hero">
    <div>
      <div class="eyebrow">India · IDSP weekly outbreak bulletins · 2024–26</div>
      <h1>Every outbreak row in India's public bulletin, traceable to its page.</h1>
      <p class="lede">India publishes its national outbreak bulletin as weekly PDFs. SilentStates parses them into structured records that link back to the exact source page. It also builds a jurisdiction-by-week filing matrix and drafts 7-1-7 review forms for a person to complete.</p>
      <div class="ctas">
        <a class="btn primary lg" href="#/process?run=demo">${icon.play}Run the parser on a demo bulletin</a>
        <a class="btn lg" href="#/records">Explore ${fmt(sum.n_records)} records ${icon.arrow}</a>
      </div>
      <p class="small faint" style="margin-top:14px">Records on this site come from the committed parser outputs (real IDSP bulletins). The demo bulletin is synthetic and is labelled wherever it appears.</p>
    </div>
    <div class="hero-panel" aria-label="Filing matrix preview">
      <div class="panel-bar"><span>Filing matrix · last ${take} bulletins</span><span>${first.year} wk ${first.wk1} → ${lastB.year} wk ${lastB.wk1}</span></div>
      <div class="mini-matrix" style="grid-template-columns:repeat(${take},1fr)">
        ${mini.map((c) => `<i style="background:${c === 2 ? "var(--seq-2)" : c === 1 ? "var(--late)" : ""}"></i>`).join("")}
      </div>
      <div class="legend" style="margin-top:12px">
        <span><i class="c2b"></i>Current-week listing</span><span><i class="c1"></i>Late listing only</span><span><i></i>No outbreak listed</span>
      </div>
      <p class="small faint" style="margin-top:10px">36 jurisdictions (rows) × bulletins (columns). An empty cell means that no outbreak is listed. It does not show that none occurred. <a href="#/matrix">Open the full matrix →</a></p>
    </div>
  </section>

  <div class="stats" role="list">
    <div class="stat" role="listitem"><div class="v">${fmt(n.rows_total)}</div><div class="l">outbreak rows, each with a page link</div><div class="s">${fmt(n.rows_clean)} clean · ${fmt(flagged)} flagged for review</div></div>
    <div class="stat" role="listitem"><div class="v">${fmt(n.n_bulletins)}</div><div class="l">weekly bulletins parsed</div><div class="s">sha256-pinned in data/manifest.csv</div></div>
    <div class="stat" role="listitem"><div class="v">${fmt(n.n_jurisdictions || 36)} × ${fmt(n.n_bulletins)}</div><div class="l">filing-matrix cells</div><div class="s">${fmt(n.n_filing_cells)} jurisdiction-weeks</div></div>
    <div class="stat" role="listitem"><div class="v">${n.k4_median == null ? "—" : n.k4_median + " d"}</div><div class="l">median start→report interval</div><div class="s">a proxy, not 7-1-7 detection · n = ${fmt(n.k4_n)}</div></div>
  </div>

  <section class="section">
    <div class="section-head"><div class="eyebrow">How it works</div><h2>From a PDF to a record you can check</h2>
      <p>Each step is deterministic and runs offline. Every output keeps a pointer back to the page it came from.</p></div>
    <div class="steps">
      <div class="card step"><div class="n">1</div><h3>Pin the sources</h3><p>The bulletins are listed in a manifest with their URL, SHA-256 hash, size and page count. If a file doesn't match its hash, the run stops.</p>
        <div class="snip">145 PDFs · 3,314 pages\nsha256 42745d05…789199\nhost  gdrive / idsp</div></div>
      <div class="card step"><div class="n">2</div><h3>Parse, anchored on outbreak IDs</h3><p>Rows are found from the printed Unique IDs and the table rules. Each row records the PDF hash and the page number it came from.</p>
        <div class="snip">WB/PAR/2026/3/76\nWest Bengal · Nipah Virus\n2 cases · 1 death · p.13</div></div>
      <div class="card step"><div class="n">3</div><h3>Flag, never drop</h3><p>Repairs and doubts are recorded as flags. Flagged rows stay in the data but are kept out of the headline numbers.</p>
        <div class="snip">${esc((sum.flag_counts || []).slice(0, 3).map(([f, c]) => `${f.padEnd(21)} ${c}`).join("\n"))}</div></div>
      <div class="card step"><div class="n">4</div><h3>Review and export</h3><p>Explore the filing matrix, check each record against its source page, draft a 7-1-7 review, and export CSV or JSON.</p>
        <div class="snip">detection      blank (human)\nnotification   blank (human)\nactions        7 · reviewer</div></div>
    </div>
  </section>

  <section class="section">
    <div class="section-head"><div class="eyebrow">Inspect a result</div><h2>Two real rows, traced to their pages</h2>
      <p>These come straight from the committed outputs. Open one to see its evidence, flags and normalisation.</p></div>
    <div class="spot" id="spot"></div>
  </section>

  <section class="section">
    <div class="section-head"><div class="eyebrow">What this is not</div><h2>Built to be checked, not trusted blindly</h2></div>
    <div class="not-list">
      <div class="card"><h3>${icon.info}Not IHIP</h3><p>The public bulletin is not India's full surveillance system (IHIP, since April 2021). An empty cell means no outbreak is listed in the bulletin. It is not evidence that no outbreak happened. NCDC publishes reporting-unit completeness separately.</p></div>
      <div class="card"><h3>${icon.info}Dates are proxies</h3><p>A bulletin gives a start date and a reporting date. Detection and notification can't be told apart from these, so 7-1-7 drafts leave those fields blank for a person to fill in.</p></div>
      <div class="card"><h3>${icon.info}Accuracy not yet measured</h3><p>The pre-registered held-out evaluation (K1, K3) has not run yet. It needs human labels and a frozen release, so no accuracy figure is claimed. <a href="#/quality">See status</a></p></div>
    </div>
  </section>`;
  await loadRecords();
  const spot = $("#spot", v);
  if (!spot) return;
  const cards = [[FEATURED.nipah, "West Bengal Nipah listing, 2026 week 3", "Cross-checked against WHO Disease Outbreak News 593 (K5). The lab-confirmation date matches."],
    [FEATURED.kurnool, "A 203-day start→report interval", "Flagged interval_gt_60d. It stays in the data and is listed for human checking, not silently corrected."]];
  spot.innerHTML = cards.map(([id, title, note]) => {
    const r = getRecord(id);
    if (!r) return "";
    return `<div class="card"><div style="display:flex;gap:6px;flex-wrap:wrap">${qualityBadge(r)}${sectionBadge(r)}<span class="badge">${r.bulletin_year} ${wk(r)} · p.${r.page}</span></div>
      <h3>${esc(title)}</h3>
      <div class="mono muted">${esc(r.uid || r.uid_raw)} · ${esc(r.state)} · ${esc(r.district)} · ${esc(r.disease_raw)} · ${fmt(r.cases)} cases, ${fmt(r.deaths)} deaths</div>
      <div class="quote">${esc(r.action_text)}</div>
      <p class="small muted">${esc(note)}</p>
      <div style="display:flex;gap:8px;margin-top:auto"><button class="btn sm primary" data-open="${esc(id)}">Inspect evidence</button>
      <a class="btn sm" href="#/review?id=${esc(id)}">Draft 7-1-7 review</a></div></div>`;
  }).join("");
  spot.addEventListener("click", (e) => { const b = e.target.closest("[data-open]"); if (b) openRecord(b.dataset.open); });
}

// ------------------------------------------------------------------ process -----------------------------------------
async function viewProcess(v, params) {
  const [sum, bl] = await Promise.all([loadSummary(), loadBulletins()]);
  if (params.get("tab")) S.proc.tab = params.get("tab");
  if (params.get("sha")) { S.proc.tab = "corpus"; S.proc.selSha = params.get("sha"); }
  v.innerHTML = `
  <div class="page-head"><div><div class="eyebrow">Process</div><h1>Process a bulletin</h1>
    <p>Run the real SilentStates parser (<code>a/parse.py</code>) on a PDF. It runs on this machine with the network guard on. Each stage below is reported when it actually finishes, with its real timing.</p></div></div>
  <div class="proc">
    <div class="card card-pad">
      <div class="tabs" role="tablist" aria-label="Source">
        <button role="tab" data-tab="demo" aria-selected="${S.proc.tab === "demo"}">Synthetic demo</button>
        <button role="tab" data-tab="upload" aria-selected="${S.proc.tab === "upload"}">Upload a PDF</button>
        <button role="tab" data-tab="corpus" aria-selected="${S.proc.tab === "corpus"}">Corpus bulletin</button>
      </div>
      <div id="srcBody" style="margin-top:20px"></div>
    </div>
    <div class="card card-pad" id="runCard" aria-live="polite"></div>
  </div>
  <div id="procResult"></div>
  <section class="section" style="margin-top:48px" id="jobHist"></section>`;
  const body = $("#srcBody", v);
  const renderSrc = () => {
    $$('[role="tab"]', v).forEach((b) => b.setAttribute("aria-selected", b.dataset.tab === S.proc.tab));
    if (S.proc.tab === "demo") {
      body.innerHTML = `
        <div class="callout warn">${icon.warn}<div><b>Synthetic data.</b> This demo bulletin is invented (year 2099, "Demo District A–G"). It is laid out like an IDSP table so the real parser can read it. Nothing it produces is a real outbreak record.</div></div>
        <p class="muted" style="margin:16px 0">The demo bulletin has a page-1 header, five current-week rows, one row with an impossible date (to show flagging), and one late-reported row on its own page.</p>
        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <button class="btn primary" id="runDemo">${icon.play}Run parser on demo bulletin</button>
          <a class="btn" href="/api/demo-bulletin.pdf" download>${icon.dl}Download the demo PDF</a>
        </div>`;
      $("#runDemo", v).onclick = () => startJob("/api/process?source=demo");
    } else if (S.proc.tab === "upload") {
      const f = S.proc.file;
      body.innerHTML = `
        <div class="drop" id="drop" tabindex="0" role="button" aria-label="Choose a PDF to upload">
          ${icon.upload}<div><b>Drop an IDSP bulletin PDF here</b> or click to choose</div>
          <div class="small faint" style="margin-top:4px">Up to 40 MB. The file is processed on this machine and stored in a temporary folder, not in the repository.</div>
          ${f ? `<div class="fname">${esc(f.name)} · ${(f.size / 1048576).toFixed(2)} MB</div>` : ""}
        </div>
        <input type="file" id="fileIn" accept="application/pdf,.pdf" hidden>
        <div class="row-fields">
          <label class="field">Bulletin year<input class="input" id="fYear" inputmode="numeric" placeholder="2026"></label>
          <label class="field">Epi week<input class="input" id="fWeek" inputmode="numeric" placeholder="3"></label>
          <label class="field">Last week (if combined)<input class="input" id="fWeek2" inputmode="numeric" placeholder="optional"></label>
        </div>
        <label class="field" style="margin-top:12px">Cover date range (optional, used to repair dates)<input class="input" id="fCover" placeholder="2026-01-12/2026-01-18"></label>
        <p class="small faint" style="margin-top:10px">If the file is one of the 145 pinned corpus bulletins, it is recognised by its SHA-256 hash and the manifest week is used, so these fields are not needed.</p>
        <div style="margin-top:16px"><button class="btn primary" id="runUp" ${f ? "" : "disabled"}>${icon.play}Upload and run parser</button></div>`;
      const drop = $("#drop", v), inp = $("#fileIn", v);
      const pick = (file) => {
        if (!file) return;
        if (!/\.pdf$/i.test(file.name) && file.type !== "application/pdf") { toast("Please choose a PDF file"); return; }
        S.proc.file = file; renderSrc();
      };
      drop.onclick = () => inp.click();
      drop.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); inp.click(); } };
      inp.onchange = () => pick(inp.files[0]);
      drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
      drop.ondragleave = () => drop.classList.remove("over");
      drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); pick(e.dataTransfer.files[0]); };
      $("#runUp", v).onclick = () => {
        const p = new URLSearchParams({ filename: S.proc.file.name });
        const y = $("#fYear", v).value.trim(), w = $("#fWeek", v).value.trim(), w2 = $("#fWeek2", v).value.trim(), c = $("#fCover", v).value.trim();
        if (y) p.set("bulletin_year", y); if (w) p.set("epi_week_first", w); if (w2) p.set("epi_week_last", w2); if (c) p.set("cover_range", c);
        startJob("/api/process?" + p, { method: "POST", body: S.proc.file, headers: { "Content-Type": "application/pdf" } });
      };
    } else {
      const q = S.proc.bq.toLowerCase();
      const list = bl.filter((b) => !q || `${b.bulletin_year} wk ${b.epi_week_first} ${b.file}`.toLowerCase().includes(q));
      const sel = bl.find((b) => b.sha256 === S.proc.selSha);
      body.innerHTML = `
        <div class="search" style="margin-bottom:10px">${icon.search}<input class="input" id="bq" placeholder="Filter by year, week or file" value="${esc(S.proc.bq)}" aria-label="Filter bulletins"></div>
        <div class="small faint" style="margin-bottom:8px">${sum.n_pdfs_local} of ${bl.length} source PDFs are present on this machine.</div>
        <div class="blist" role="list">${list.map((b) => `<button role="listitem" data-sha="${b.sha256}" aria-pressed="${b.sha256 === S.proc.selSha}">
          <span class="mono">${b.bulletin_year} wk ${b.epi_week_first}${b.epi_week_last !== b.epi_week_first ? "–" + b.epi_week_last : ""}</span>
          <span class="muted small">${fmt(b.n_rows)} rows · ${b.pages} pages · ${b.host}</span>
          ${b.pdf_local ? '<span class="badge good">PDF here</span>' : '<span class="badge">PDF not here</span>'}</button>`).join("")}</div>
        <div id="selB" style="margin-top:16px"></div>`;
      $("#bq", v).oninput = debounce((e) => { S.proc.bq = e.target.value; renderSrc(); $("#bq", v).focus(); const el = $("#bq", v); el.setSelectionRange(el.value.length, el.value.length); }, 150);
      $(".blist", v).onclick = (e) => { const b = e.target.closest("[data-sha]"); if (b) { S.proc.selSha = b.dataset.sha; renderSrc(); } };
      if (sel) {
        $("#selB", v).innerHTML = `
          <dl class="kv"><dt>Bulletin</dt><dd>${sel.bulletin_year} week ${sel.epi_week_first}${sel.epi_week_last !== sel.epi_week_first ? "–" + sel.epi_week_last : ""} · cover ${esc(sel.cover_range || "n/a")}</dd>
          <dt>Committed rows</dt><dd>${fmt(sel.n_rows)} (${fmt(sel.n_flagged)} flagged)</dd>
          <dt>Page-1 header</dt><dd>${sel.header_submitted_incl_nil == null ? "not found" : `${sel.header_submitted_incl_nil} States/UTs submitted incl. NIL · ${sel.header_nil} NIL`}</dd>
          <dt>Source</dt><dd><a href="${esc(sel.url)}" target="_blank" rel="noopener noreferrer">${esc(hostOf(sel.url))} ${icon.ext}</a></dd>
          <dt>SHA-256</dt><dd class="mono">${sel.sha256}</dd></dl>
          ${sel.pdf_local ? "" : `<div class="callout" style="margin-top:14px">${icon.info}<div>The source PDF isn't on this machine, so it can't be re-parsed here. Run <code>make fetch</code> from the repository with internet access, then reload this page. You can still inspect the committed results.</div></div>`}
          <div style="display:flex;gap:10px;margin-top:14px;flex-wrap:wrap">
            <button class="btn primary" id="runCorpus" ${sel.pdf_local ? "" : "disabled"}>${icon.play}Re-parse and compare</button>
            <a class="btn" href="#/records?sha=${sel.sha256}">View committed rows</a>
            <a class="btn ghost" href="#/matrix?sha=${sel.sha256}">Show in matrix</a></div>`;
        if (sel.pdf_local) $("#runCorpus", v).onclick = () => startJob(`/api/process?source=corpus&sha=${sel.sha256}`);
      }
    }
  };
  $$('[role="tab"]', v).forEach((b) => (b.onclick = () => { S.proc.tab = b.dataset.tab; renderSrc(); }));
  renderSrc();
  renderRun();
  renderHistory();
  if (params.get("run") === "demo" && !S.proc.autoRan) { S.proc.autoRan = true; S.proc.tab = "demo"; renderSrc(); startJob("/api/process?source=demo"); }
}

function renderRun() {
  const card = $("#runCard"); if (!card) return;
  const job = S.proc.job;
  if (!job) {
    card.innerHTML = `<h3>Run log</h3><p class="muted small" style="margin-top:4px">Choose a source and run the parser. The stages are:</p>
      <ol class="timeline" style="margin-top:18px">${["File received and fingerprinted", "Identified against the pinned manifest", "Parsed with a/parse.py", "Validated against schema.json", "Quality flags applied", "Filing-matrix column built"]
      .map((t) => `<li><span class="ic">${icon.dot}</span><div class="t"><span class="faint">${t}</span></div></li>`).join("")}</ol>`;
    return;
  }
  const stIcon = { done: icon.check, warn: icon.warn, fail: icon.x };
  const items = job.stages.map((s) => `<li class="${s.status}"><span class="ic">${stIcon[s.status] || icon.dot}</span>
      <div class="t"><span>${esc(s.label)}</span>${s.seconds != null ? `<span class="sec">${s.seconds.toFixed(2)} s</span>` : ""}</div>
      <div class="d">${esc(s.detail)}</div></li>`).join("");
  const running = job.status === "running" ? `<li class="running"><span class="ic"></span><div class="t"><span>Working…</span></div><div class="d">Waiting for the next stage to finish.</div></li>` : "";
  card.innerHTML = `<div style="display:flex;justify-content:space-between;gap:10px;align-items:center"><h3>Run log</h3>
      ${job.kind === "demo" ? '<span class="badge demo">SYNTHETIC DEMO</span>' : job.kind === "upload" ? '<span class="badge demo">UPLOAD · NOT IN CORPUS</span>' : job.kind === "corpus" ? '<span class="badge accent">CORPUS PDF</span>' : ""}</div>
    <p class="small faint mono" style="margin:4px 0 18px">${esc(job.filename || "")}</p>
    <ol class="timeline">${items}${running}</ol>`;
}

async function startJob(url, opts = { method: "POST" }) {
  clearInterval(S.proc.poll);
  S.proc.job = { status: "running", stages: [], filename: "", kind: null };
  renderRun();
  const res = $("#procResult"); if (res) res.innerHTML = "";
  let id;
  try { id = (await api(url, opts)).id; }
  catch (e) {
    S.proc.job = { status: "failed", filename: "", kind: null, stages: [{ label: "Could not start", status: "fail", detail: e.message }] };
    renderRun(); return;
  }
  const tick = async () => {
    let j;
    try { j = await api(`/api/jobs/${id}`); } catch (e) { clearInterval(S.proc.poll); return; }
    S.proc.job = j; renderRun();
    if (j.status !== "running") {
      clearInterval(S.proc.poll);
      if (j.status === "done") onJobDone(j);
    }
  };
  S.proc.poll = setInterval(tick, 350);
  tick();
}

function onJobDone(j) {
  const ds = j.kind === "demo" ? "demo" : j.kind === "upload" ? "upload" : "corpus-rerun";
  const recs = j.result.records.map((r) => ({ ...r, dataset: ds, job: j.id }));
  S.session.records = S.session.records.filter((r) => r.pdf_sha256 !== j.sha256).concat(recs);
  S.session.jobs = [{ id: j.id, filename: j.filename, kind: j.kind, sha256: j.sha256, n: recs.length, at: Date.now(),
    flagged: recs.filter((r) => r.quality === "flagged").length }, ...S.session.jobs.filter((x) => x.sha256 !== j.sha256)].slice(0, 12);
  for (const r of recs) S.byId.set(r.row_id + "@s", r);
  saveSession();
  renderResult(j, recs);
  renderHistory();
}

function renderResult(j, recs) {
  const el = $("#procResult"); if (!el) return;
  const res = j.result;
  const listed = res.matrix.filter((c) => c.cell !== "no_outbreak_listed").length;
  const flagged = recs.filter((r) => r.quality === "flagged").length;
  const abbr = (s) => s.split(/\s+/).filter((w) => !/^(and|of)$/i.test(w)).map((w) => w[0]).join("").slice(0, 3);
  el.innerHTML = `
  <section class="section" style="margin-top:32px">
    <div class="page-head"><div><div class="eyebrow">Result</div><h2>${fmt(recs.length)} rows extracted from ${esc(j.filename)}</h2>
      <p>${j.kind === "demo" ? "These rows come from the <b>synthetic demo bulletin</b>. They show what the parser does and are not outbreak data." : j.kind === "upload" ? "This file is <b>not in the pinned corpus</b>. Its rows can be inspected and exported here but are never merged into the committed outputs." : "Re-parsed from a pinned corpus PDF and compared with the committed rows."}</p></div>
      <div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn" href="#/records?dataset=session">Open in Records</a>
        <button class="btn" id="expJob">${icon.dl}Export CSV</button>
        <a class="btn primary" href="#/review?id=${esc(recs[0] ? recs[0].row_id + "@s" : "")}">Draft a 7-1-7 review</a></div></div>
    <div class="grid g4" style="margin-bottom:16px">
      <div class="card card-pad"><div class="muted small">Rows</div><div style="font-size:24px;font-weight:680">${recs.length}</div></div>
      <div class="card card-pad"><div class="muted small">Clean / flagged</div><div style="font-size:24px;font-weight:680">${recs.length - flagged} / ${flagged}</div></div>
      <div class="card card-pad"><div class="muted small">Jurisdictions with a listing</div><div style="font-size:24px;font-weight:680">${listed} of 36</div></div>
      <div class="card card-pad"><div class="muted small">Page-1 header (as printed)</div><div style="font-size:24px;font-weight:680">${res.header.header_submitted_incl_nil ?? "—"}</div><div class="small faint">States/UTs submitted incl. NIL</div></div>
    </div>
    <div class="card card-pad" style="margin-bottom:16px"><h3>Filing-matrix column for this bulletin</h3><p class="small muted" style="margin:4px 0 12px">Built by <code>a/matrix.py</code>. Hover a cell for its jurisdiction.</p>
      <div class="minicol">${res.matrix.map((c) => `<span class="${c.cell === "current_listed" ? "c2" : c.cell === "late_only" ? "c1" : ""}" title="${esc(c.jurisdiction)}: ${c.cell.replace(/_/g, " ")}">${esc(abbr(c.jurisdiction))}</span>`).join("")}</div>
      <div class="legend" style="margin-top:12px"><span><i class="c2b"></i>Current-week listing</span><span><i class="c1"></i>Late listing only</span><span><i></i>No outbreak listed</span></div></div>
    ${res.compare ? `<div class="callout ${res.compare.identical ? "" : "warn"}" style="margin-bottom:16px">${res.compare.identical ? icon.check : icon.warn}<div><b>Reproducibility:</b> ${res.compare.identical ? `all ${res.compare.new_rows} rows are identical to the committed outputs.` : `${res.compare.changed} changed, ${res.compare.only_new} new and ${res.compare.only_committed} missing compared with the ${res.compare.committed_rows} committed rows.`}</div></div>` : ""}
    ${(res.provenance_errors || []).length ? `<details class="card card-pad" style="margin-bottom:16px"><summary><b>Schema provenance checks not met (${res.provenance_errors.length})</b> <span class="muted small">This is expected for files outside the official corpus.</span></summary><pre class="mono small muted" style="white-space:pre-wrap;margin-top:10px">${esc(res.provenance_errors.join("\n"))}</pre></details>` : ""}
    <div class="table-wrap">${recordTable(recs, { compact: true })}</div>
  </section>`;
  $("#expJob", el).onclick = () => download(`silentstates_${j.kind}_${j.sha256.slice(0, 8)}.csv`, toCSV(recs, EXPORT_COLS));
  bindTableOpen(el);
}

function renderHistory() {
  const el = $("#jobHist"); if (!el) return;
  if (!S.session.jobs.length) { el.innerHTML = ""; return; }
  el.innerHTML = `<div class="section-head"><h2>This session</h2><p>Files you processed in this browser tab. Rows are kept until the tab closes.</p></div>
    <div class="table-wrap"><table class="data"><thead><tr><th>File</th><th>Source</th><th class="num">Rows</th><th class="num">Flagged</th><th>When</th><th></th></tr></thead><tbody>
    ${S.session.jobs.map((x) => `<tr data-sha="${x.sha256}"><td class="mono">${esc(x.filename)}</td><td>${x.kind === "demo" ? '<span class="badge demo">SYNTHETIC DEMO</span>' : x.kind === "upload" ? '<span class="badge demo">UPLOAD</span>' : '<span class="badge accent">CORPUS</span>'}</td>
      <td class="num">${x.n}</td><td class="num">${x.flagged}</td><td class="muted">${new Date(x.at).toLocaleTimeString()}</td><td><a href="#/records?dataset=session&sha=${x.sha256}">View rows</a></td></tr>`).join("")}
    </tbody></table></div>
    <div style="margin-top:10px"><button class="btn sm ghost" id="clrSess">Clear session rows</button></div>`;
  $("#clrSess", el).onclick = () => {
    S.session = { records: [], jobs: [] }; saveSession();
    for (const k of [...S.byId.keys()]) if (k.endsWith("@s")) S.byId.delete(k);
    renderHistory(); toast("Session rows cleared");
  };
}

// ------------------------------------------------------------------ records -----------------------------------------
function recordTable(rows, { compact = false, q = "" } = {}) {
  if (!rows.length) return `<div class="empty"><h3>No records match</h3><p>Try removing a filter or clearing the search.</p></div>`;
  const hl = (t) => {
    t = esc(t);
    if (!q) return t;
    const re = new RegExp("(" + q.trim().split(/\s+/).map((w) => w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")).join("|") + ")", "gi");
    return t.replace(re, "<mark>$1</mark>");
  };
  const th = (key, label, cls = "") => compact ? `<th class="${cls}">${label}</th>`
    : `<th class="${cls}" aria-sort="${S.rec.sort === key ? (S.rec.dir > 0 ? "ascending" : "descending") : "none"}"><button data-sort="${key}">${label}${S.rec.sort === key ? (S.rec.dir > 0 ? " ↑" : " ↓") : ""}</button></th>`;
  return `<table class="data"><thead><tr>${th("uid", "Outbreak ID")}${th("state", "State / UT")}${th("district", "District")}${th("disease", "Disease (as printed)")}
    ${th("cases", "Cases", "num")}${th("deaths", "Deaths", "num")}${th("date_start", "Start")}${th("date_reported", "Reported")}${th("bulletin", "Bulletin")}<th>Quality</th></tr></thead><tbody>
    ${rows.map((r) => `<tr data-key="${esc(recKey(r))}" tabindex="0">
      <td class="uid">${hl(r.uid || r.uid_raw)}${r.dataset !== "corpus" ? " " + datasetBadge(r) : ""}</td>
      <td>${r.state ? hl(r.state) : '<span class="faint">unresolved</span>'}</td><td class="clip" title="${esc(r.district)}">${hl(r.district)}</td>
      <td class="clip" title="${esc(r.disease_raw)}">${hl(r.disease_raw)}</td>
      <td class="num">${r.cases == null ? '<span class="faint">—</span>' : fmt(r.cases)}</td><td class="num">${r.deaths == null ? '<span class="faint">—</span>' : fmt(r.deaths)}</td>
      <td class="mono">${r.date_start || '<span class="faint">—</span>'}</td><td class="mono">${r.date_reported || '<span class="faint">' + (r.section === "late_reported" ? "late table" : "—") + "</span>"}</td>
      <td class="muted" style="white-space:nowrap">${r.bulletin_year} ${wk(r)} · p.${r.page}</td>
      <td>${qualityBadge(r)}${r.section === "late_reported" ? " " + sectionBadge(r) : ""}</td></tr>`).join("")}</tbody></table>`;
}
function bindTableOpen(el) {
  el.addEventListener("click", (e) => { const tr = e.target.closest("tr[data-key]"); if (tr && !e.target.closest("a")) openRecord(tr.dataset.key); });
  el.addEventListener("keydown", (e) => { const tr = e.target.closest("tr[data-key]"); if (tr && e.key === "Enter") openRecord(tr.dataset.key); });
}
function filteredRecords() {
  const f = S.rec;
  const src = f.dataset === "session" ? S.session.records : S.records;
  const words = f.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  let out = src.filter((r) => (!f.year || String(r.bulletin_year) === f.year) && (!f.state || r.state === f.state)
    && (!f.disease || r.disease_raw === f.disease) && (!f.section || r.section === f.section) && (!f.quality || r.quality === f.quality)
    && (!f.flag || r.flags.includes(f.flag)) && (!f.sha || r.pdf_sha256 === f.sha)
    && (!words.length || words.every((w) => `${r.uid_raw} ${r.state || ""} ${r.district} ${r.disease_raw} ${r.action_text}`.toLowerCase().includes(w))));
  const key = { uid: (r) => r.uid || r.uid_raw, state: (r) => r.state || "", district: (r) => r.district, disease: (r) => r.disease_raw.toLowerCase(),
    cases: (r) => r.cases ?? -1, deaths: (r) => r.deaths ?? -1, date_start: (r) => r.date_start || "", date_reported: (r) => r.date_reported || "",
    bulletin: (r) => r.bulletin_year * 1e5 + r.epi_week_first * 1e3 + r.page }[f.sort] || ((r) => 0);
  out.sort((a, b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * f.dir; });
  return out;
}
async function viewRecords(v, params) {
  await loadSummary(); await loadRecords();
  for (const k of ["q", "year", "state", "disease", "section", "quality", "flag", "sha", "dataset"]) if (params.has(k)) { S.rec[k] = params.get(k); S.rec.page = 0; }
  if (S.rec.dataset === "session" && !S.session.records.length) S.rec.dataset = "corpus";
  const F = S.facets;
  const opt = (val, label, cur) => `<option value="${esc(val)}" ${String(cur) === String(val) ? "selected" : ""}>${esc(label)}</option>`;
  v.innerHTML = `
  <div class="page-head"><div><div class="eyebrow">Records</div><h1>Outbreak records</h1>
    <p>One row for each outbreak listing in the bulletins, as printed. Counts are bulletin listings and are not de-duplicated. Click a row to see its source page, flags and normalisation.</p></div>
    <div class="tabs" role="tablist" aria-label="Dataset">
      <button role="tab" data-ds="corpus" aria-selected="${S.rec.dataset === "corpus"}">Corpus · ${fmt(S.records.length)}</button>
      <button role="tab" data-ds="session" aria-selected="${S.rec.dataset === "session"}" ${S.session.records.length ? "" : 'disabled title="Process a bulletin first"'}>This session · ${S.session.records.length}</button>
    </div></div>
  ${S.rec.dataset === "session" ? `<div class="callout warn" style="margin-bottom:14px">${icon.warn}<div><b>Session rows.</b> These came from PDFs processed in this tab: the synthetic demo bulletin (invented data) and/or uploads that aren't in the corpus. They're kept separate from the committed corpus.</div></div>` : ""}
  <div class="toolbar">
    <div class="search">${icon.search}<input class="input" id="rq" placeholder="Search ID, place, disease or action text…" value="${esc(S.rec.q)}" aria-label="Search records"></div>
    <select class="select" id="fyear" aria-label="Year"><option value="">All years</option>${F.years.map((y) => opt(y, y, S.rec.year)).join("")}</select>
    <select class="select" id="fstate" aria-label="State or UT"><option value="">All 36 States/UTs</option>${F.states.map((s) => opt(s, s, S.rec.state)).join("")}</select>
    <select class="select" id="fdis" aria-label="Disease" style="max-width:220px"><option value="">All diseases</option>${F.diseases.slice(0, 80).map(([d, c]) => opt(d, `${d} (${c})`, S.rec.disease)).join("")}</select>
    <select class="select" id="fsec" aria-label="Section"><option value="">Any section</option>${opt("current_week", "Current week", S.rec.section)}${opt("late_reported", "Late listing", S.rec.section)}</select>
    <select class="select" id="fqual" aria-label="Quality"><option value="">Any quality</option>${opt("clean", "Clean", S.rec.quality)}${opt("flagged", "Flagged", S.rec.quality)}</select>
    <select class="select" id="fflag" aria-label="Flag"><option value="">Any flag</option>${F.flags.map(([f, c]) => opt(f, `${f} (${c})`, S.rec.flag)).join("")}</select>
  </div>
  <div class="chips" id="chips"></div>
  <div class="toolbar"><span class="muted" id="rcount"></span><span class="spacer"></span>
    <button class="btn sm" id="expCsv">${icon.dl}Export CSV</button><button class="btn sm" id="expJson">${icon.dl}Export JSON</button></div>
  <div class="table-wrap" id="rtable"></div>
  <div class="pager" id="pager"></div>`;
  const draw = () => {
    const rows = filteredRecords();
    const pages = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
    S.rec.page = Math.min(S.rec.page, pages - 1);
    const slice = rows.slice(S.rec.page * PAGE_SIZE, (S.rec.page + 1) * PAGE_SIZE);
    $("#rtable", v).innerHTML = recordTable(slice, { q: S.rec.q });
    const src = S.rec.dataset === "session" ? S.session.records : S.records;
    $("#rcount", v).textContent = `${fmt(rows.length)} of ${fmt(src.length)} records`;
    const chips = [];
    const names = { q: "Search", year: "Year", state: "State/UT", disease: "Disease", section: "Section", quality: "Quality", flag: "Flag", sha: "Bulletin" };
    for (const k of Object.keys(names)) if (S.rec[k]) {
      let val = S.rec[k];
      if (k === "sha") { const b = (S.bulletins || []).find((x) => x.sha256 === val); const r0 = src.find((r) => r.pdf_sha256 === val); val = b ? `${b.bulletin_year} wk ${b.epi_week_first}` : r0 ? `${r0.bulletin_year} ${wk(r0)}` : val.slice(0, 10) + "…"; }
      chips.push(`<button class="chip" data-clear="${k}" aria-label="Remove filter ${names[k]}">${names[k]}: ${esc(val)} ${icon.x}</button>`);
    }
    if (chips.length > 1) chips.push('<button class="chip" data-clear="*" style="background:none;color:var(--text-2)">Clear all</button>');
    $("#chips", v).innerHTML = chips.join("");
    $("#pager", v).innerHTML = `<span>Page ${S.rec.page + 1} of ${pages}</span><div class="btns">
      <button class="btn sm" data-pg="0" ${S.rec.page === 0 ? "disabled" : ""}>First</button>
      <button class="btn sm" data-pg="${S.rec.page - 1}" ${S.rec.page === 0 ? "disabled" : ""}>Previous</button>
      <button class="btn sm" data-pg="${S.rec.page + 1}" ${S.rec.page >= pages - 1 ? "disabled" : ""}>Next</button>
      <button class="btn sm" data-pg="${pages - 1}" ${S.rec.page >= pages - 1 ? "disabled" : ""}>Last</button></div>`;
  };
  const bindSel = (id, key) => ($(id, v).onchange = (e) => { S.rec[key] = e.target.value; S.rec.page = 0; draw(); });
  bindSel("#fyear", "year"); bindSel("#fstate", "state"); bindSel("#fdis", "disease"); bindSel("#fsec", "section"); bindSel("#fqual", "quality"); bindSel("#fflag", "flag");
  $("#rq", v).oninput = debounce((e) => { S.rec.q = e.target.value; S.rec.page = 0; draw(); }, 160);
  $$('[data-ds]', v).forEach((b) => (b.onclick = () => { if (b.disabled) return; S.rec.dataset = b.dataset.ds; S.rec.page = 0; S.rec.sha = ""; history.replaceState(null, "", "#/records"); render(); }));
  $("#chips", v).onclick = (e) => {
    const c = e.target.closest("[data-clear]"); if (!c) return;
    const keys = c.dataset.clear === "*" ? ["q", "year", "state", "disease", "section", "quality", "flag", "sha"] : [c.dataset.clear];
    keys.forEach((k) => (S.rec[k] = "")); S.rec.page = 0;
    history.replaceState(null, "", "#/records"); render();
  };
  $("#pager", v).onclick = (e) => { const b = e.target.closest("[data-pg]"); if (b && !b.disabled) { S.rec.page = +b.dataset.pg; draw(); $("#rtable", v).scrollTop = 0; window.scrollTo({ top: 0, behavior: "smooth" }); } };
  $("#rtable", v).addEventListener("click", (e) => { const s = e.target.closest("[data-sort]"); if (!s) return; e.stopPropagation(); S.rec.dir = S.rec.sort === s.dataset.sort ? -S.rec.dir : 1; S.rec.sort = s.dataset.sort; draw(); }, true);
  bindTableOpen($("#rtable", v));
  $("#expCsv", v).onclick = () => { const r = filteredRecords(); download(`silentstates_records_${r.length}.csv`, toCSV(r, EXPORT_COLS)); };
  $("#expJson", v).onclick = () => { const r = filteredRecords(); download(`silentstates_records_${r.length}.json`, JSON.stringify(r, null, 1), "application/json"); };
  draw();
  if (params.get("open")) openRecord(params.get("open"));
}

// ------------------------------------------------------------------ record drawer -------------------------------------
function openRecord(key) {
  const r = getRecord(key);
  if (!r) { toast("Record not found in this session"); return; }
  const blocking = r.flags.filter((f) => BLOCKING.has(f));
  const official = isOfficial(r.page_anchor);
  const pdfLocal = r.dataset !== "corpus" || (S.bulletins || []).some((b) => b.sha256 === r.pdf_sha256 && b.pdf_local);
  const cite = `${r.uid || r.uid_raw}, ${r.state || "state unresolved"}, ${r.district}: ${r.disease_raw}. IDSP weekly outbreak bulletin ${r.bulletin_year} ${wk(r)}, page ${r.page}. ${r.page_anchor} (sha256 ${r.pdf_sha256})`;
  $("#drawerBody").innerHTML = `
    <div class="dh"><div><div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">${qualityBadge(r)}${sectionBadge(r)}${datasetBadge(r)}</div>
      <h2>${esc(r.uid || r.uid_raw)}</h2><div class="muted" style="margin-top:4px">${esc(r.disease_raw)} · ${esc(r.district)}, ${esc(r.state || "state unresolved")}</div></div>
      <button class="btn ghost sm" id="dClose" aria-label="Close">${icon.x}</button></div>
    ${r.dataset === "demo" ? `<div class="callout warn">${icon.warn}<div><b>Synthetic demo row.</b> Invented data from the demo bulletin. Do not cite it.</div></div>` : ""}
    <section><h4>Evidence</h4>
      <div style="display:flex;gap:8px;flex-wrap:wrap">
        ${official ? `<a class="btn primary" href="${esc(r.page_anchor)}" target="_blank" rel="noopener noreferrer">${icon.ext}Open page ${r.page} of the source PDF</a>` : ""}
        <button class="btn" id="dCite">${icon.copy}Copy citation</button></div>
      ${official ? `<p class="small faint" style="margin-top:8px">Opens the official copy on ${esc(hostOf(r.page_anchor))} in a new tab.${r.page_anchor.includes("drive.google.com") ? " Google Drive's viewer may ignore the page number, so scroll to page " + r.page + "." : ""}</p>` : `<p class="small faint" style="margin-top:8px">This file isn't from an official host, so there is no public link.</p>`}
      <div id="dPage" style="margin-top:12px">${pdfLocal ? `<img class="ev-img" alt="Page ${r.page} of the source PDF" src="/api/page.png?sha=${r.pdf_sha256}&page=${r.page}" loading="lazy">` : `<div class="callout">${icon.info}<div>To see the page inline here, the source PDF has to be on this machine. Run <code>make fetch</code>, then reload.</div></div>`}</div>
    </section>
    <section><h4>Record</h4><dl class="kv">
      <dt>State / UT</dt><dd>${esc(r.state || "unresolved")}</dd><dt>District</dt><dd>${esc(r.district)}</dd>
      <dt>Disease (as printed)</dt><dd>${esc(r.disease_raw)}</dd><dt>Cases · deaths</dt><dd>${fmt(r.cases)} · ${fmt(r.deaths)}</dd>
      <dt>Status (as printed)</dt><dd>${esc(r.status)}</dd><dt>Bulletin</dt><dd>${r.bulletin_year} ${wk(r)} · page ${r.page}</dd>
      <dt>Start→report</dt><dd>${r.interval_days_proxy == null ? "—" : `${r.interval_days_proxy} day${Math.abs(r.interval_days_proxy) === 1 ? "" : "s"}`} <span class="faint small">(proxy; not the 7-1-7 detection or notification interval)</span></dd></dl></section>
    <section><h4>Printed text → normalised</h4>
      ${[["Outbreak ID", r.uid_raw, r.uid || "— (not a valid ID shape)"], ["Start date", r.date_start_raw, r.date_start || "—"], ["Reporting date", r.date_reported_raw || (r.section === "late_reported" ? "(no column in late table)" : ""), r.date_reported || "—"]]
        .map(([k, a, b]) => `<div style="margin-bottom:10px"><div class="small faint" style="margin-bottom:4px">${k}</div><div class="raw-pair"><span class="r">${esc(a || "∅")}</span><span class="faint">→</span><span class="r">${esc(b)}</span></div></div>`).join("")}</section>
    <section><h4>Flags (${r.flags.length})</h4>
      ${r.flags.length ? r.flags.map((f) => `<div class="flag-item"><span class="badge ${BLOCKING.has(f) ? "warn" : ""}">${BLOCKING.has(f) ? "blocking" : "info"}</span><div><b>${esc(f)}</b><div class="muted">${esc(FLAG_INFO[f] || "")}</div></div></div>`).join("")
        : '<p class="muted small">No flags. A clean row should still be checked against its page before you rely on it.</p>'}
      ${blocking.length ? '<p class="small muted" style="margin-top:6px">Blocking flags keep this row out of the headline numbers. It stays in the data.</p>' : ""}</section>
    <section><h4>Comments / action taken (as printed)</h4><div class="actext">${esc(r.action_text) || '<span class="faint">empty</span>'}</div></section>
    <section><h4>Dated evidence in the notes</h4><div id="dEv">${r.dataset === "corpus" ? '<p class="muted small">Loading…</p>' : timelineHTML(null, r)}</div></section>
    <section><h4>Provenance</h4><dl class="kv"><dt>PDF SHA-256</dt><dd class="mono">${r.pdf_sha256}</dd><dt>Row ID</dt><dd class="mono">${r.row_id}</dd>
      <dt>Produced by</dt><dd>${r.dataset === "corpus" ? `committed <code>outputs/outbreaks.csv</code>${S.summary && S.summary.commit ? ` at commit <code>${S.summary.commit.slice(0, 7)}</code>` : ""}` : "a/parse.py, run in this session"}</dd></dl></section>
    <section style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn" href="#/review?id=${esc(recKey(r))}">Draft 7-1-7 review</a>
      <button class="btn" id="dJson">${icon.dl}Download JSON</button>
      ${r.dataset === "corpus" ? `<a class="btn ghost" href="#/records?sha=${r.pdf_sha256}">All rows in this bulletin</a>` : ""}</section>`;
  if (r.dataset === "corpus") loadEvidence(r.row_id).then((ev) => { const el = $("#dEv"); if (el) el.innerHTML = timelineHTML(ev, r); })
    .catch(() => { const el = $("#dEv"); if (el) el.innerHTML = '<p class="muted small">Evidence not available.</p>'; });
  const img = $("#dPage img");
  if (img) img.onerror = () => { $("#dPage").innerHTML = `<div class="callout">${icon.info}<div>The page image isn't available on this machine.</div></div>`; };
  $("#dClose").onclick = closeDrawer;
  $("#dCite").onclick = () => copyText(cite, "Citation copied");
  $("#dJson").onclick = () => download(`silentstates_${r.row_id}.json`, JSON.stringify(r, null, 2), "application/json");
  $$("#drawerBody a").forEach((a) => a.addEventListener("click", () => { if (a.getAttribute("href").startsWith("#")) closeDrawer(); }));
  const d = $("#drawer");
  $("#scrim").hidden = false; d.classList.add("open"); d.setAttribute("aria-hidden", "false");
  S.lastFocus = document.activeElement; setTimeout(() => $("#dClose").focus(), 50);
}
function closeDrawer() {
  const d = $("#drawer");
  d.classList.remove("open"); d.setAttribute("aria-hidden", "true"); $("#scrim").hidden = true;
  if (S.lastFocus && S.lastFocus.focus) S.lastFocus.focus();
}

// ------------------------------------------------------------------ matrix ------------------------------------------
async function viewMatrix(v, params) {
  const [mx] = await Promise.all([loadMatrix(), loadRecords()]);
  if (params.get("sha")) { S.mx.year = ""; S.mx.sel = { sha: params.get("sha"), j: null }; }
  const years = [...new Set(mx.bulletins.map((b) => b.year))];
  v.innerHTML = `
  <div class="page-head"><div><div class="eyebrow">Filing matrix</div><h1>Which jurisdictions have a listing in each bulletin</h1>
    <p>One row per State/UT and one column per weekly bulletin. A cell is coloured when the bulletin lists at least one outbreak for that jurisdiction. An empty cell means <b>no outbreak listed</b>. That is not proof that no outbreak happened, and it doesn't say whether a NIL report was submitted.</p></div></div>
  <div class="toolbar">
    <div class="tabs" role="tablist" aria-label="Year"><button role="tab" data-y="" aria-selected="${!S.mx.year}">All</button>${years.map((y) => `<button role="tab" data-y="${y}" aria-selected="${String(S.mx.year) === String(y)}">${y}</button>`).join("")}</div>
    <select class="select" id="mxSort" aria-label="Order rows"><option value="canonical" ${S.mx.sort === "canonical" ? "selected" : ""}>Schema order (States, then UTs)</option><option value="most" ${S.mx.sort === "most" ? "selected" : ""}>Most bulletins with a listing</option><option value="alpha" ${S.mx.sort === "alpha" ? "selected" : ""}>A–Z</option></select>
    <div class="search" style="flex:0 1 240px">${icon.search}<input class="input" id="mxQ" placeholder="Find a State/UT" value="${esc(S.mx.q)}" aria-label="Find a jurisdiction"></div>
    <span class="spacer"></span>
    <button class="btn sm" id="mxExp">${icon.dl}Export visible CSV</button>
  </div>
  <div class="legend" style="margin:6px 0 14px">
    <span><i></i>No outbreak listed</span><span><i class="c1"></i>Late listing only</span>
    <span><i class="c2a"></i>1 current-week listing</span><span><i class="c2b"></i>2–3</span><span><i class="c2c"></i>4 or more</span>
    <span class="faint">Hover for details · click a cell to see its records</span></div>
  <div class="matrix-wrap" id="mxWrap"></div>
  <div class="cell-panel" id="cellPanel"></div>`;
  const draw = () => {
    const cols = mx.bulletins.map((b, k) => ({ ...b, k })).filter((b) => !S.mx.year || String(b.year) === String(S.mx.year));
    let rows = mx.jurisdictions.map((j, i) => ({ j, i, n: cols.reduce((s, c) => s + (mx.cell[i][c.k] > 0 ? 1 : 0), 0) }));
    if (S.mx.q) rows = rows.filter((r) => r.j.toLowerCase().includes(S.mx.q.toLowerCase()));
    if (S.mx.sort === "most") rows.sort((a, b) => b.n - a.n || a.i - b.i);
    if (S.mx.sort === "alpha") rows.sort((a, b) => a.j.localeCompare(b.j));
    const selSha = S.mx.sel && S.mx.sel.sha;
    let html = `<div class="matrix" style="grid-template-columns:auto repeat(${cols.length},16px) auto">`;
    html += `<div class="corner">State / UT</div>` + cols.map((c, idx) => `<div class="wk ${idx === 0 || cols[idx - 1].year !== c.year ? "yr" : ""}" title="${c.year} wk ${c.wk1}">${idx === 0 || cols[idx - 1].year !== c.year ? c.year + " · " : ""}${c.wk1}</div>`).join("")
      + `<div class="wk" style="writing-mode:horizontal-tb;transform:none;padding:0 10px 6px;align-items:flex-end">Weeks listed</div>`;
    for (const r of rows) {
      html += `<div class="jl" data-row="${r.i}">${esc(r.j)}</div>`;
      html += cols.map((c) => {
        const code = mx.cell[r.i][c.k], nc = mx.n_current[r.i][c.k];
        const cls = code === 2 ? `c2${nc >= 4 ? " n4" : nc >= 2 ? " n2" : ""}` : code === 1 ? "c1" : "";
        const sel = S.mx.sel && S.mx.sel.sha === c.sha && S.mx.sel.j === r.i ? " sel" : "";
        const dim = selSha && S.mx.sel.j == null && c.sha !== selSha ? " dim" : "";
        return `<button class="c ${cls}${sel}${dim}" data-i="${r.i}" data-k="${c.k}" aria-label="${esc(r.j)}, ${c.year} week ${c.wk1}: ${code === 2 ? nc + " current-week listings" : code === 1 ? "late listing only" : "no outbreak listed"}"></button>`;
      }).join("");
      html += `<div class="jl" style="position:static;border:0;justify-content:flex-end;font-variant-numeric:tabular-nums">${r.n}/${cols.length}</div>`;
    }
    html += "</div>";
    $("#mxWrap", v).innerHTML = rows.length ? html : `<div class="empty"><h3>No jurisdiction matches</h3></div>`;
    S.mx.visible = { rows, cols };
  };
  const tip = $("#tip");
  $("#mxWrap", v).addEventListener("mousemove", (e) => {
    const c = e.target.closest(".c");
    if (!c) { tip.hidden = true; return; }
    const i = +c.dataset.i, k = +c.dataset.k, b = mx.bulletins[k], code = mx.cell[i][k];
    tip.innerHTML = `<b>${esc(mx.jurisdictions[i])}</b><br>${b.year} week ${b.wk1}${b.wk2 !== b.wk1 ? "–" + b.wk2 : ""}<br>
      ${code === 2 ? `${mx.n_current[i][k]} current-week listing${mx.n_current[i][k] > 1 ? "s" : ""}` : code === 1 ? "Late listing only" : "No outbreak listed"}${mx.n_late[i][k] && code === 2 ? ` · ${mx.n_late[i][k]} late` : ""}
      <br><span class="faint">Page-1 header: ${b.header_submitted_incl_nil == null ? "not found" : b.header_submitted_incl_nil + " States/UTs submitted incl. NIL"}</span>`;
    tip.hidden = false;
    const x = Math.min(e.clientX + 14, innerWidth - 300), y = Math.min(e.clientY + 14, innerHeight - 120);
    tip.style.left = x + "px"; tip.style.top = y + "px";
    $$(".jl.hl", v).forEach((el) => el.classList.remove("hl"));
    const jl = $(`.jl[data-row="${i}"]`, v); if (jl) jl.classList.add("hl");
  });
  $("#mxWrap", v).addEventListener("mouseleave", () => { tip.hidden = true; });
  $("#mxWrap", v).addEventListener("click", (e) => {
    const c = e.target.closest(".c"); if (!c) return;
    S.mx.sel = { sha: mx.bulletins[+c.dataset.k].sha, j: +c.dataset.i, k: +c.dataset.k };
    draw(); showCell();
  });
  const showCell = () => {
    const p = $("#cellPanel", v); const s = S.mx.sel;
    if (!s) { p.innerHTML = ""; return; }
    const b = mx.bulletins.find((x) => x.sha === s.sha);
    if (s.j == null) {
      const rows = S.records.filter((r) => r.pdf_sha256 === s.sha);
      p.innerHTML = `<div class="card card-pad"><div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap"><div><h3>Bulletin ${b.year} week ${b.wk1}</h3>
        <p class="muted small">Highlighted column · ${rows.length} rows · page-1 header: ${b.header_submitted_incl_nil ?? "not found"} States/UTs submitted incl. NIL (${b.header_nil ?? "—"} NIL). The header count and the matrix count are separate sources and are never added together.</p></div>
        <div style="display:flex;gap:8px"><a class="btn sm" href="#/records?sha=${s.sha}">View rows</a><button class="btn sm ghost" id="cpX">Clear</button></div></div></div>`;
      $("#cpX", v).onclick = () => { S.mx.sel = null; draw(); showCell(); };
      return;
    }
    const j = mx.jurisdictions[s.j];
    const recs = S.records.filter((r) => r.pdf_sha256 === s.sha && r.state === j);
    const code = mx.cell[s.j][mx.bulletins.findIndex((x) => x.sha === s.sha)];
    p.innerHTML = `<div class="card card-pad">
      <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;margin-bottom:12px"><div><h3>${esc(j)} · ${b.year} week ${b.wk1}</h3>
        <p class="muted small">${code === 2 ? "Listed in the current-week table." : code === 1 ? "Listed only in the late-reported table." : "No outbreak is listed for this jurisdiction in this bulletin. That doesn't establish that none occurred, and it doesn't show whether a NIL report was submitted."} Page-1 header: ${b.header_submitted_incl_nil ?? "not found"} States/UTs submitted incl. NIL.</p></div>
        <div style="display:flex;gap:8px;flex-wrap:wrap"><a class="btn sm" href="#/records?sha=${s.sha}&state=${encodeURIComponent(j)}">Open in Records</a><button class="btn sm ghost" id="cpX">Clear</button></div></div>
      ${recs.length ? `<div class="table-wrap">${recordTable(recs, { compact: true })}</div>` : ""}</div>`;
    $("#cpX", v).onclick = () => { S.mx.sel = null; draw(); showCell(); };
    bindTableOpen(p);
    p.scrollIntoView({ behavior: "smooth", block: "nearest" });
  };
  $$("[data-y]", v).forEach((b) => (b.onclick = () => { S.mx.year = b.dataset.y; $$("[data-y]", v).forEach((x) => x.setAttribute("aria-selected", x === b)); draw(); }));
  $("#mxSort", v).onchange = (e) => { S.mx.sort = e.target.value; draw(); };
  $("#mxQ", v).oninput = debounce((e) => { S.mx.q = e.target.value; draw(); }, 120);
  $("#mxExp", v).onclick = () => {
    const { rows, cols } = S.mx.visible; const name = { 2: "current_listed", 1: "late_only", 0: "no_outbreak_listed" };
    const out = []; for (const r of rows) for (const c of cols) out.push({ bulletin_year: c.year, epi_week_first: c.wk1, epi_week_last: c.wk2, jurisdiction: r.j,
      cell: name[mx.cell[r.i][c.k]], n_current: mx.n_current[r.i][c.k], n_late: mx.n_late[r.i][c.k], pdf_sha256: c.sha });
    download(`silentstates_filing_matrix_${S.mx.year || "all"}.csv`, toCSV(out, ["bulletin_year", "epi_week_first", "epi_week_last", "jurisdiction", "cell", "n_current", "n_late", "pdf_sha256"]));
  };
  draw(); showCell();
}

// ------------------------------------------------------------------ 7-1-7 review ---------------------------------------
function highlightActions(text) {
  const marks = [];
  ACTIONS.forEach((a) => { a.re.lastIndex = 0; let m; while ((m = a.re.exec(text))) marks.push({ s: m.index, e: m.index + m[0].length, a }); });
  marks.sort((x, y) => x.s - y.s || y.e - x.e);
  let out = "", pos = 0;
  for (const m of marks) { if (m.s < pos) continue; out += esc(text.slice(pos, m.s)) + `<span class="hl" style="--hc:${m.a.color}" title="Text cue for action ${m.a.n}: ${esc(m.a.name)}">${esc(text.slice(m.s, m.e))}</span>`; pos = m.e; }
  return out + esc(text.slice(pos));
}
function cuesFor(text) {
  return ACTIONS.map((a) => { a.re.lastIndex = 0; return [...new Set((text.match(a.re) || []).map((s) => s.toLowerCase()))]; });
}
async function viewReview(v, params) {
  await loadSummary(); await loadRecords();
  if (params.get("id")) S.review.id = params.get("id");
  if (!S.review.id) S.review.id = FEATURED.nipah;
  v.innerHTML = `
  <div class="page-head"><div><div class="eyebrow">7-1-7 review</div><h1>Draft a 7-1-7 review from a bulletin row</h1>
    <p>A pre-fill for human review. The bulletin gives a start date, a reporting date and free-text actions. Detection and notification dates can't be told apart, so they stay blank. Every action needs a reviewer's decision.</p></div></div>
  <div class="callout" style="margin-bottom:20px">${icon.info}<div><b>A draft for human review, not the official form.</b> For corpus rows, the A9 rules pre-fill from <code>outputs/records_717.csv</code> is shown when the row has one, with the dated evidence from the notes. Text cues are keyword highlights from the annotation guide's examples, not a classifier. Your choices are saved only in this browser. <b>Don't use this screen to make evaluation labels.</b></div></div>
  <div class="review">
    <div class="picker card card-pad">
      <div class="search">${icon.search}<input class="input" id="pq" placeholder="Find by ID, place or disease" value="${esc(S.review.q)}" aria-label="Find a record"></div>
      <label class="small muted" style="display:flex;gap:8px;align-items:center;margin-top:10px"><input type="checkbox" id="ponly" ${S.review.onlyReviewed ? "checked" : ""}>Show drafts I've started (${Object.keys(S.reviews).length})</label>
      <div class="list" id="plist" role="list"></div>
      <div style="display:flex;gap:8px;margin-top:12px;flex-wrap:wrap"><button class="btn sm" id="expAll">${icon.dl}Export all drafts (CSV)</button></div>
    </div>
    <div id="draft"></div>
  </div>`;
  const pool = () => S.records.concat(S.session.records);
  const drawList = () => {
    const q = S.review.q.trim().toLowerCase();
    let items;
    if (S.review.onlyReviewed) items = Object.keys(S.reviews).map(getRecord).filter(Boolean);
    else if (!q) items = [getRecord(FEATURED.nipah), getRecord(FEATURED.kurnool), ...S.session.records.slice(0, 20), ...S.records.slice(-30).reverse()].filter(Boolean);
    else items = pool().filter((r) => `${r.uid_raw} ${r.state} ${r.district} ${r.disease_raw}`.toLowerCase().includes(q)).slice(0, 100);
    const seen = new Set();
    items = items.filter((r) => !seen.has(recKey(r)) && seen.add(recKey(r)));
    $("#plist", v).innerHTML = items.length ? items.map((r) => `<button role="listitem" data-id="${esc(recKey(r))}" aria-current="${recKey(r) === S.review.id}">
      <div class="uid">${esc(r.uid || r.uid_raw)} ${S.reviews[recKey(r)] ? '<span class="badge accent">draft</span>' : ""} ${r.dataset === "demo" ? '<span class="badge demo">DEMO</span>' : ""}</div>
      <div class="small muted">${esc(r.disease_raw)} · ${esc(r.state || "?")} · ${r.bulletin_year} ${wk(r)}</div></button>`).join("")
      : `<div class="empty small">Nothing found.</div>`;
  };
  const drawDraft = () => {
    const r = getRecord(S.review.id);
    const el = $("#draft", v);
    if (!r) { el.innerHTML = `<div class="card empty"><h3>Pick a record</h3><p>Search on the left, or open one from Records.</p></div>`; return; }
    const key = recKey(r);
    const rv = S.reviews[key] || { actions: {}, reviewer: "", notes: "", completion: "" };
    const cues = cuesFor(r.action_text || "");
    const decided = ACTIONS.filter((a) => rv.actions[a.n]).length;
    el.innerHTML = `
      <div class="card card-pad">
        <div style="display:flex;justify-content:space-between;gap:12px;flex-wrap:wrap;align-items:flex-start">
          <div><div style="display:flex;gap:6px;flex-wrap:wrap;margin-bottom:8px">${qualityBadge(r)}${sectionBadge(r)}${datasetBadge(r)}<span class="badge ${decided === 7 ? "good" : decided ? "accent" : ""}" id="rvCount">${decided}/7 actions reviewed</span></div>
            <h2 class="mono" style="font-size:18px">${esc(r.uid || r.uid_raw)}</h2>
            <div class="muted">${esc(r.disease_raw)} · ${esc(r.district)}, ${esc(r.state || "state unresolved")} · ${fmt(r.cases)} cases, ${fmt(r.deaths)} deaths</div></div>
          <div style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn sm" data-open="${esc(key)}">Inspect evidence</button>
            <button class="btn sm" id="dlMd">${icon.dl}Markdown</button><button class="btn sm" id="dlJs">${icon.dl}JSON</button></div>
        </div>
        <hr class="sep">
        <h3 style="margin-bottom:12px">Milestones</h3>
        <div class="miles">
          <div class="mile"><div class="k">Emergence (bulletin "date of start")</div><div class="v">${r.date_start || "—"}</div><div class="small faint">proxy · printed "${esc(r.date_start_raw)}"</div></div>
          <div class="mile blank"><div class="k">Detection</div><div class="v">Human entry required</div><div class="small faint">not separable in the bulletin</div></div>
          <div class="mile blank"><div class="k">Notification</div><div class="v">Human entry required</div><div class="small faint">not separable in the bulletin</div></div>
          <div class="mile"><div class="k">Listed in bulletin (date of reporting)</div><div class="v">${r.date_reported || "—"}</div><div class="small faint">${r.interval_days_proxy == null ? "" : `start→report ${r.interval_days_proxy} d (proxy)`}</div></div>
        </div>
        <label class="field" style="margin-top:14px">Early response completion date (not in the bulletin; reviewer entry)<input class="input" id="rvComp" type="date" value="${esc(rv.completion || "")}"></label>
        <hr class="sep">
        <h3>Early response actions</h3>
        <p class="small muted" style="margin:4px 0 12px">Decide from the action text below, and check the source page. Cues only point at words worth reading.</p>
        <div class="actions">${ACTIONS.map((a, i) => `<div class="act"><span class="no" style="background:${a.color}">${a.n}</span>
          <div><div style="font-weight:600">${esc(a.name)}</div><div class="cue">${cues[i].length ? "Text cues: " + cues[i].map(esc).join(", ") : "No text cues found"}</div></div>
          <div class="seg" role="group" aria-label="Decision for action ${a.n}">${REVIEW_CHOICES.map(([val, lab]) => `<button type="button" class="v-${val || "none"}" data-act="${a.n}" data-val="${val}" aria-pressed="${(rv.actions[a.n] || "") === val}">${lab}</button>`).join("")}</div></div>`).join("")}</div>
        <hr class="sep">
        <h3 style="margin-bottom:10px">Dated evidence in the notes</h3>
        <div id="rvTL">${r.dataset === "corpus" ? '<p class="muted small">Loading…</p>' : timelineHTML(null, r)}</div>
        <hr class="sep">
        <h3 style="margin-bottom:10px">A9 rules pre-fill (<code>outputs/records_717.csv</code>)</h3>
        <div id="rvA9"><p class="muted small">${r.dataset === "corpus" ? "Loading…" : "Only corpus rows have A9 pre-fills."}</p></div>
        <hr class="sep">
        <h3 style="margin-bottom:10px">Action text (as printed)</h3>
        <div class="actext">${highlightActions(r.action_text || "") || '<span class="faint">empty</span>'}</div>
        <div class="legend" style="margin-top:10px">${ACTIONS.map((a) => `<span><i style="background:${a.color};border:0"></i>${a.n}</span>`).join("")}<span class="faint">underline colour = which action a cue relates to</span></div>
        <hr class="sep">
        <div class="grid g2"><label class="field">Reviewer<input class="input" id="rvName" value="${esc(rv.reviewer)}" placeholder="Your name or initials"></label>
          <div class="field">Saved<div class="muted small" id="rvSaved" style="height:36px;display:flex;align-items:center">${rv.updated ? "Saved in this browser · " + new Date(rv.updated).toLocaleString() : "Not saved yet: changes save automatically"}</div></div></div>
        <label class="field" style="margin-top:12px">Reviewer notes<textarea class="input" id="rvNotes" placeholder="What you checked on the source page, open questions…">${esc(rv.notes)}</textarea></label>
        <div style="display:flex;gap:8px;margin-top:14px;flex-wrap:wrap"><button class="btn ghost sm" id="rvReset">Discard this draft</button></div>
      </div>`;
    if (r.dataset === "corpus") loadEvidence(r.row_id).then((ev) => {
      const tl = $("#rvTL", el), a9 = $("#rvA9", el);
      if (tl) tl.innerHTML = timelineHTML(ev, r);
      if (!a9) return;
      if (!ev.form) { a9.innerHTML = '<p class="muted small">No A9 pre-fill for this row. A9 drafts forms for rows with deaths or a triage disease (STATE.md A9).</p>'; return; }
      a9.innerHTML = `<div class="actions">${ev.form.early_response_actions.map((x, i) => `<div class="act"><span class="no" style="background:${ACTIONS[i] ? ACTIONS[i].color : "#888"}">${i + 1}</span>
        <div><div style="font-weight:600">${esc(ACTIONS[i] ? ACTIONS[i].name : x.action_id)}</div><div class="cue">${x.evidence_span ? "“" + esc(x.evidence_span) + "”" : "No supporting span in the notes"}</div></div>
        <span class="badge ${x.status === "evidenced_in_text" ? "good" : ""}">${x.status === "evidenced_in_text" ? "evidenced in text" : "not evidenced"}</span></div>`).join("")}</div>
        <p class="small faint" style="margin-top:6px">Machine pre-fill by deterministic rules (method: ${esc(ev.form.method)}). Detection and notification are blank by design. Human review required.</p>`;
    }).catch(() => {});
    const persist = () => {
      const cur = S.reviews[key] || { actions: {}, reviewer: "", notes: "", completion: "" };
      cur.reviewer = $("#rvName", el).value; cur.notes = $("#rvNotes", el).value; cur.completion = $("#rvComp", el).value; cur.updated = Date.now();
      S.reviews[key] = cur; saveReviews();
      $("#rvSaved", el).textContent = "Saved in this browser · " + new Date(cur.updated).toLocaleString();
      drawList();
    };
    el.onclick = (e) => {
      const b = e.target.closest("[data-act]");
      if (b) {
        const cur = S.reviews[key] || { actions: {}, reviewer: "", notes: "", completion: "" };
        cur.actions[b.dataset.act] = b.dataset.val; S.reviews[key] = cur;
        $$(`[data-act="${b.dataset.act}"]`, el).forEach((x) => x.setAttribute("aria-pressed", x === b));
        persist();
        const n = ACTIONS.filter((a) => (S.reviews[key].actions[a.n] || "")).length;
        const badge = $("#rvCount", el);
        if (badge) { badge.textContent = `${n}/7 actions reviewed`; badge.className = "badge " + (n === 7 ? "good" : n ? "accent" : ""); }
        return;
      }
      const o = e.target.closest("[data-open]"); if (o) openRecord(o.dataset.open);
    };
    $("#rvName", el).oninput = debounce(persist, 300); $("#rvNotes", el).oninput = debounce(persist, 300); $("#rvComp", el).onchange = persist;
    $("#rvReset", el).onclick = () => { delete S.reviews[key]; saveReviews(); drawDraft(); drawList(); toast("Draft discarded"); };
    $("#dlJs", el).onclick = () => download(`silentstates_717_draft_${r.row_id}.json`, JSON.stringify(draftObject(r), null, 2), "application/json");
    $("#dlMd", el).onclick = () => download(`silentstates_717_draft_${r.row_id}.md`, draftMarkdown(r), "text/markdown");
  };
  $("#plist", v).onclick = (e) => { const b = e.target.closest("[data-id]"); if (b) { S.review.id = b.dataset.id; history.replaceState(null, "", "#/review?id=" + encodeURIComponent(b.dataset.id)); drawList(); drawDraft(); } };
  $("#pq", v).oninput = debounce((e) => { S.review.q = e.target.value; S.review.onlyReviewed = false; $("#ponly", v).checked = false; drawList(); }, 150);
  $("#ponly", v).onchange = (e) => { S.review.onlyReviewed = e.target.checked; drawList(); };
  $("#expAll", v).onclick = () => {
    const rows = Object.keys(S.reviews).map(getRecord).filter(Boolean).map(draftObject).map((d) => ({ ...d.record_ref, ...d.milestones_flat, ...d.actions_flat, reviewer: d.reviewer, notes: d.notes, updated: d.updated, status: d.status }));
    if (!rows.length) { toast("No drafts yet"); return; }
    download(`silentstates_717_drafts_${rows.length}.csv`, toCSV(rows, Object.keys(rows[0])));
  };
  drawList(); drawDraft();
}
function draftObject(r) {
  const rv = S.reviews[recKey(r)] || { actions: {}, reviewer: "", notes: "", completion: "" };
  const lab = Object.fromEntries(REVIEW_CHOICES);
  const actions = ACTIONS.map((a) => ({ n: a.n, action: a.name, decision: rv.actions[a.n] || "", decision_label: lab[rv.actions[a.n] || ""] }));
  return {
    status: "DRAFT, human review required. Not the official 7-1-7 Assessment Tool. Generated by the SilentStates Lane B preview.",
    dataset: r.dataset,
    record_ref: { row_id: r.row_id, uid: r.uid || r.uid_raw, state: r.state, district: r.district, disease_raw: r.disease_raw, bulletin: `${r.bulletin_year} ${wk(r)}`, page_anchor: r.page_anchor, pdf_sha256: r.pdf_sha256, dataset: r.dataset },
    milestones: { emergence_proxy_date_start: r.date_start, detection: null, notification: null, bulletin_date_reported: r.date_reported, early_response_completion: rv.completion || null,
      start_to_report_days_proxy: r.interval_days_proxy, note: "Detection and notification are not separable in the bulletin and are left blank." },
    milestones_flat: { date_start: r.date_start, detection: "", notification: "", date_reported: r.date_reported, early_response_completion: rv.completion || "" },
    actions, actions_flat: Object.fromEntries(actions.map((a) => [`ERA${a.n}`, a.decision_label])),
    action_text: r.action_text, reviewer: rv.reviewer, notes: rv.notes, updated: rv.updated ? new Date(rv.updated).toISOString() : "",
  };
}
function draftMarkdown(r) {
  const d = draftObject(r);
  return `# 7-1-7 review draft: ${d.record_ref.uid}\n\n> ${d.status}${r.dataset === "demo" ? "\n> SYNTHETIC DEMO DATA: invented, do not cite." : ""}\n\n` +
    `- **Jurisdiction:** ${r.state || "unresolved"} · ${r.district}\n- **Disease (as printed):** ${r.disease_raw}\n- **Bulletin:** ${d.record_ref.bulletin}, page ${r.page}\n- **Source page:** ${r.page_anchor}\n- **PDF sha256:** ${r.pdf_sha256}\n\n` +
    `## Milestones\n| Milestone | Value | Note |\n|---|---|---|\n| Emergence (proxy: bulletin date of start) | ${r.date_start || "—"} | printed "${r.date_start_raw}" |\n| Detection | _human entry required_ | not separable in the bulletin |\n| Notification | _human entry required_ | not separable in the bulletin |\n| Listed in bulletin (date of reporting) | ${r.date_reported || "—"} | start→report ${r.interval_days_proxy ?? "—"} d (proxy) |\n| Early response completion | ${d.milestones.early_response_completion || "_reviewer entry_"} | not in the bulletin |\n\n` +
    `## Early response actions\n| # | Action | Reviewer decision |\n|---|---|---|\n${d.actions.map((a) => `| ${a.n} | ${a.action} | ${a.decision_label} |`).join("\n")}\n\n` +
    `## Action text (as printed)\n${r.action_text}\n\n## Reviewer\n${d.reviewer || "_not set_"}${d.updated ? ` · ${d.updated}` : ""}\n\n${d.notes || ""}\n`;
}

// ------------------------------------------------------------------ quality -------------------------------------------
async function viewQuality(v) {
  const [q, sum] = await Promise.all([loadQuality(), loadSummary()]);
  await loadRecords();
  const k4 = q.k4, k2 = q.k2, ev = q.eval_status;
  const maxF = Math.max(...q.flag_counts.map((x) => x[1]), 1);
  v.innerHTML = `
  <div class="page-head"><div><div class="eyebrow">Quality &amp; evaluation</div><h1>What has been checked, and what hasn't</h1>
    <p>Accuracy claims are pre-registered in <code>eval/PREREG.md</code> and are scored once, on held-out human labels, at a frozen release. Until then this page shows the evaluation as pending and gives no accuracy figure.</p></div></div>
  <h2 style="margin-bottom:12px">Evaluation status</h2>
  <div class="pend">
    <div class="card card-pad"><div style="display:flex;justify-content:space-between"><h3>K1 · Extraction accuracy</h3><span class="badge warn">Not yet measured</span></div>
      <p class="small muted" style="margin-top:8px">The parser is compared with two pdfplumber baselines on 15 held-out rows (120 field decisions). This needs the human labels, the source PDFs and the <code>v1.0-freeze</code> tag. None of the three exist yet.</p></div>
    <div class="card card-pad"><div style="display:flex;justify-content:space-between"><h3>K3 · Early-response actions</h3><span class="badge warn">Not yet measured</span></div>
      <p class="small muted" style="margin-top:8px">The rules and LLM classifiers are compared on 105 held-out decisions, with inter-rater agreement (κ) measured on 10 rows. It needs the human labels and the freeze tag.</p></div>
    <div class="card card-pad"><div style="display:flex;justify-content:space-between"><h3>K2 · Page-1 header</h3><span class="badge ${k2.k2_header_present_pct === 100 ? "good" : "warn"}">Automated check</span></div>
      <p class="small muted" style="margin-top:8px">Header found in ${k2.k2_header_present_pct ?? "—"}% of bulletins. Consistent with the listings in ${k2.k2_consistent_pct ?? "—"}%. ${k2.k2_errata_n ?? "—"} header errata. A hand check of 10 bulletins is still pending.</p></div>
  </div>
  <div class="grid g2" style="margin-top:16px">
    <div class="card card-pad"><h3>K4 · Start→report interval <span class="badge" style="margin-left:6px">proxy</span></h3>
      <p class="small muted" style="margin:6px 0 12px">Covers clean current-week rows with both dates. This is a bulletin proxy. It is not the 7-1-7 detection or notification interval.</p>
      <dl class="kv"><dt>Rows</dt><dd>${fmt(k4.k4_n)}</dd><dt>Median · IQR</dt><dd>${k4.k4_median ?? "—"} d · ${k4.k4_iqr ? k4.k4_iqr.join("–") : "—"} d</dd>
        <dt>Share ≤ 7 days</dt><dd>${pct(k4.k4_le7_share)} (95% CI ${k4.k4_le7_ci ? pct(k4.k4_le7_ci[0]) + "–" + pct(k4.k4_le7_ci[1]) : "—"})</dd>
        <dt>Excluded</dt><dd>${k4.k4_excluded ? Object.entries(k4.k4_excluded).map(([k, n]) => `${n} ${k.replace(/_/g, " ")}`).join(" · ") : "—"}</dd>
        <dt>Late-listing share</dt><dd>${pct(k4.k4b_late_share)} of all rows</dd></dl></div>
    <div class="card card-pad"><h3>Row quality flags</h3><p class="small muted" style="margin:6px 0 12px">${fmt(sum.n_clean)} clean and ${fmt(sum.n_records - sum.n_clean)} flagged out of ${fmt(sum.n_records)} rows. Click a flag to see its rows.</p>
      <div class="bars">${q.flag_counts.map(([f, c]) => `<a class="bar" href="#/records?flag=${f}" title="${esc(FLAG_INFO[f] || "")}" style="color:inherit;text-decoration:none">
        <span class="mono small">${esc(f)}${BLOCKING.has(f) ? ' <span class="badge warn" style="height:18px">blocking</span>' : ""}</span>
        <span class="track"><span class="fill ${BLOCKING.has(f) ? "block" : ""}" style="width:${Math.max(1, (100 * c) / maxF)}%"></span></span><span class="num">${fmt(c)}</span></a>`).join("")}</div></div>
  </div>
  <section class="section" style="margin-top:40px"><div class="section-head"><h2>Interval outliers (${q.outliers.length})</h2><p>Rows where the start→report interval is negative or longer than 60 days. They stay in the data and are listed here to be checked against their pages.</p></div>
    <div class="table-wrap" id="outl"><table class="data"><thead><tr><th>Outbreak ID</th><th>State / UT</th><th>Disease</th><th>Start</th><th>Reported</th><th class="num">Days</th><th>Bulletin</th></tr></thead><tbody>
    ${q.outliers.map((o) => `<tr data-key="${esc(o.row_id)}" tabindex="0"><td class="uid">${esc(o.uid || o.uid_raw)}</td><td>${esc(o.state)}</td><td>${esc(o.disease_raw)}</td><td class="mono">${esc(o.date_start)}</td><td class="mono">${esc(o.date_reported)}</td><td class="num">${esc(o.interval_days_proxy)}</td><td class="muted nw">${esc(o.bulletin_year)} wk ${esc(o.epi_week_first)}</td></tr>`).join("")}</tbody></table></div></section>
  <section class="section" style="margin-top:40px"><div class="section-head"><h2>Errata (${q.errata.length})</h2><p>Rows or bulletins that couldn't be placed in the filing matrix, with the reason.</p></div>
    <div class="table-wrap" id="errt"><table class="data"><thead><tr><th>Kind</th><th>Bulletin</th><th>ID as printed</th><th>Reason</th></tr></thead><tbody>
    ${q.errata.map((e) => `<tr ${e.row_id ? `data-key="${esc(e.row_id)}" tabindex="0"` : ""}><td class="mono small">${esc(e.kind)}</td><td class="muted nw">${esc(e.bulletin_year)} wk ${esc(e.epi_week_first)}</td><td class="uid">${esc(e.uid_raw)}</td><td class="small">${esc(e.reason)}</td></tr>`).join("")}</tbody></table></div></section>`;
  bindTableOpen($("#outl", v)); bindTableOpen($("#errt", v));
}

// ------------------------------------------------------------------ exports -------------------------------------------
async function viewExports(v) {
  await loadSummary(); await loadRecords();
  const nDraft = Object.keys(S.reviews).length;
  const filt = filteredRecords();
  const files = [["outbreaks.csv", "All 7,006 outbreak rows with provenance, flags and quality (schema v1.2.1)."],
    ["filing_matrix.csv", "36 jurisdictions × 145 bulletins: current_listed / late_only / no_outbreak_listed."],
    ["week_headers.csv", "Page-1 'Reporting Status of States/UTs' counts per bulletin, as printed."],
    ["interval_outliers.csv", "Rows with a negative interval or one over 60 days, with page links."],
    ["errata.csv", "Rows or bulletins excluded from the matrix, with the reason."],
    ["numbers.json", "The single source for every number quoted in the README and demo."]];
  v.innerHTML = `
  <div class="page-head"><div><div class="eyebrow">Exports</div><h1>Take the data with you</h1>
    <p>Committed outputs are served byte-for-byte from <code>outputs/</code>. Filtered views and review drafts are generated in your browser from the same data.</p></div></div>
  <h2 style="margin-bottom:12px">Committed pipeline outputs</h2>
  <div class="grid g3">${files.map(([f, d]) => `<div class="card card-pad" style="display:flex;flex-direction:column;gap:8px"><h3 class="mono" style="font-size:13.5px">${f}</h3><p class="small muted">${d}</p>
    <div style="margin-top:auto"><a class="btn sm" href="/api/download/${f}" download>${icon.dl}Download</a></div></div>`).join("")}</div>
  <h2 style="margin:36px 0 12px">From this browser</h2>
  <div class="grid g3">
    <div class="card card-pad" style="display:flex;flex-direction:column;gap:8px"><h3>Current Records view</h3><p class="small muted">${fmt(filt.length)} rows matching your filters on the Records page (${S.rec.dataset === "session" ? "session rows" : "corpus"}).</p>
      <div style="margin-top:auto;display:flex;gap:8px"><button class="btn sm" id="xf">${icon.dl}CSV</button><button class="btn sm" id="xfj">${icon.dl}JSON</button><a class="btn sm ghost" href="#/records">Change filters</a></div></div>
    <div class="card card-pad" style="display:flex;flex-direction:column;gap:8px"><h3>Session rows</h3><p class="small muted">${S.session.records.length} rows parsed in this tab (demo or uploads). Labelled by dataset.</p>
      <div style="margin-top:auto"><button class="btn sm" id="xs" ${S.session.records.length ? "" : "disabled"}>${icon.dl}CSV</button></div></div>
    <div class="card card-pad" style="display:flex;flex-direction:column;gap:8px"><h3>7-1-7 review drafts</h3><p class="small muted">${nDraft} draft${nDraft === 1 ? "" : "s"} saved in this browser. Exported as drafts that still need human review.</p>
      <div style="margin-top:auto;display:flex;gap:8px"><button class="btn sm" id="xd" ${nDraft ? "" : "disabled"}>${icon.dl}CSV</button><button class="btn sm" id="xdj" ${nDraft ? "" : "disabled"}>${icon.dl}JSON</button></div></div>
  </div>`;
  $("#xf", v).onclick = () => download(`silentstates_records_${filt.length}.csv`, toCSV(filt, EXPORT_COLS));
  $("#xfj", v).onclick = () => download(`silentstates_records_${filt.length}.json`, JSON.stringify(filt, null, 1), "application/json");
  $("#xs", v).onclick = () => download(`silentstates_session_${S.session.records.length}.csv`, toCSV(S.session.records, EXPORT_COLS));
  const drafts = () => Object.keys(S.reviews).map(getRecord).filter(Boolean).map(draftObject);
  $("#xd", v).onclick = () => { const rows = drafts().map((d) => ({ ...d.record_ref, ...d.milestones_flat, ...d.actions_flat, reviewer: d.reviewer, notes: d.notes, updated: d.updated, status: d.status })); if (rows.length) download(`silentstates_717_drafts_${rows.length}.csv`, toCSV(rows, Object.keys(rows[0]))); };
  $("#xdj", v).onclick = () => download(`silentstates_717_drafts_${nDraft}.json`, JSON.stringify(drafts(), null, 2), "application/json");
}

// ------------------------------------------------------------------ method -------------------------------------------
async function viewMethod(v) {
  const sum = await loadSummary();
  v.innerHTML = `
  <div class="page-head"><div><div class="eyebrow">Method &amp; limits</div><h1>How SilentStates works, and what it can't tell you</h1></div></div>
  <div class="grid g2">
    <div class="card card-pad"><h3>Pipeline</h3><ol class="muted" style="padding-left:18px;margin:10px 0 0;display:flex;flex-direction:column;gap:8px">
      <li><b>Fetch</b> (<code>make fetch</code>): downloads the ${sum.n_bulletins} bulletins in <code>data/manifest.csv</code> and checks each SHA-256 hash. This is the only step that uses the network.</li>
      <li><b>Parse</b> (<code>a/parse.py</code>): classifies pages, finds the table header, anchors rows on printed outbreak IDs, splits ruled bands, repairs split dates and IDs, resolves the state from the State column only, and flags anything it is unsure about.</li>
      <li><b>Matrix</b> (<code>a/matrix.py</code>): one cell per jurisdiction and bulletin, and errata for rows that can't be placed.</li>
      <li><b>Numbers</b> (<code>a/numbers.py</code>): <code>numbers.json</code> is the only source for any number quoted.</li>
      <li><b>Evaluate</b> (<code>eval/</code>): pre-registered K1–K5. The held-out data is scored once, at the freeze tag.</li></ol></div>
    <div class="card card-pad"><h3>This app</h3><dl class="kv" style="margin-top:10px">
      <dt>Server</dt><dd><code>explorer/serve.py</code>: Python standard library only, loopback only. It never calls the network.</dd>
      <dt>Corpus data</dt><dd>The committed <code>outputs/</code>${sum.commit ? ` at <code>${sum.commit.slice(0, 7)}</code>` : ""}${sum.outputs_clean === false ? ' <span class="badge warn">outputs modified since commit</span>' : sum.outputs_clean ? ' <span class="badge good">matches commit</span>' : ""}</dd>
      <dt>Processing</dt><dd>The real <code>a/parse.py</code> and <code>a/matrix.py</code>, unmodified, run in a subprocess with <code>SILENTSTATES_OFFLINE=1</code>.</dd>
      <dt>Demo data</dt><dd>A synthetic bulletin (<code>explorer/demo_bulletin.py</code>), year 2099, labelled on every page and row.</dd>
      <dt>Source PDFs here</dt><dd>${sum.n_pdfs_local} of ${sum.n_bulletins}${sum.n_pdfs_local ? "" : ". Run <code>make fetch</code> to enable page previews and re-parsing."}</dd>
      <dt>Schema</dt><dd>v${esc(sum.schema_version || "1.2.1")}, frozen</dd></dl></div>
  </div>
  <section class="section" style="margin-top:40px"><div class="section-head"><h2>Limitations, stated up front</h2></div>
    <div class="grid g2">
      <div class="card card-pad"><h3>1 · The bulletin is not IHIP</h3><p class="small muted" style="margin-top:6px">India has run IHIP since April 2021. Having no filing in the public bulletin is not the same as not reporting to IHIP. NCDC publishes aggregate reporting-unit completeness separately (78.31% S / 82.01% P / 83.40% L, 1 Apr 2025–31 Mar 2026), and this tool doesn't measure that.</p></div>
      <div class="card card-pad"><h3>2 · Dates are proxies</h3><p class="small muted" style="margin-top:6px">The bulletin gives only a "date of start" and a "date of reporting". Detection and notification can't be separated, and response completion dates are absent. The 7-1-7 drafts are machine pre-fills that need human review.</p></div>
      <div class="card card-pad"><h3>3 · Survivorship</h3><p class="small muted" style="margin-top:6px">Only outbreaks that reached the national bulletin are visible, so undetected outbreaks can't be seen. No claim is made about how quickly bulletins are published.</p></div>
      <div class="card card-pad"><h3>4 · Small blinded evaluation</h3><p class="small muted" style="margin-top:6px">There are 15 held-out rows and 105 action decisions, labelled by one or two annotators, so confidence intervals will be wide. They will be reported. No accuracy figure is shown until the evaluation has run.</p></div>
      <div class="card card-pad"><h3>5 · Counts are listings</h3><p class="small muted" style="margin-top:6px">A row is a bulletin listing. The same outbreak ID can appear more than once, for example in a follow-up, and listings are not de-duplicated.</p></div>
      <div class="card card-pad"><h3>6 · Header and matrix counts are separate</h3><p class="small muted" style="margin-top:6px">The page-1 "States/UTs submitted" count and the matrix's listing count come from different parts of the bulletin. They are quoted separately and never added together.</p></div>
    </div></section>
  <section class="section" style="margin-top:40px"><div class="section-head"><h2>Connect the full corpus</h2><p>On a machine with internet access, run these from the repository root:</p></div>
    <div class="card card-pad mono small" style="white-space:pre-wrap;line-height:1.8">make fetch        # downloads and verifies the 145 PDFs into data/raw/ (gitignored)
make test-golden  # 32 page-level parser tests on the real PDFs
python explorer/serve.py   # restart the app: page previews and "Re-parse and compare" turn on</div></section>`;
}

// ------------------------------------------------------------------ boot ---------------------------------------------
function initTheme() {
  const btn = $("#themeBtn");
  const label = () => ($(".theme-label").textContent = document.documentElement.dataset.theme === "dark" ? "Light theme" : "Dark theme");
  label();
  btn.onclick = () => {
    const t = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = t; localStorage.setItem("ss-theme", t); label();
  };
}
async function boot() {
  initTheme();
  $("#scrim").onclick = closeDrawer;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("#drawer").classList.contains("open")) closeDrawer();
    if (e.key === "/" && !/input|textarea|select/i.test(document.activeElement.tagName)) { const s = $(".search input"); if (s) { e.preventDefault(); s.focus(); } }
  });
  window.addEventListener("hashchange", () => { closeDrawer(); render(); });
  if (location.protocol === "file:") {
    $("#view").innerHTML = `<div class="empty"><h3>Start the local server</h3><p>This app needs <code>python explorer/serve.py</code>. Then open <code>http://127.0.0.1:8717</code>.</p></div>`;
    return;
  }
  render();
  try {
    const s = await loadSummary();
    loadBulletins().catch(() => {});
    $("#dataPill").innerHTML = `<span class="dot"></span><b>Committed outputs</b><br>${fmt(s.n_records)} records · ${s.n_bulletins} bulletins${s.commit ? `<br>commit <span class="mono">${s.commit.slice(0, 7)}</span>${s.outputs_clean === false ? " · modified" : ""}` : ""}<br>${s.n_pdfs_local}/${s.n_bulletins} source PDFs on this machine`;
  } catch (e) {
    $("#dataPill").textContent = "Server not reachable";
  }
}
boot();
