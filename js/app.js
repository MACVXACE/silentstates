import { load, pageImage, SOURCE } from "./data.js?v=cinema3";
import { $, $$, esc, fmtInt, fmtDate, weekLabel, coverLabel, flagInfo, reviewReasons, STATUS, SECTION, tip, toast, copyText, drawMatrix, hitMatrix, CELL_TEXT, BRAND_SVG, FLAGS, shortJur } from "./shared.js?v=cinema3";
import { draftHTML } from "./views.js?v=cinema3";
import { toCSV, toXLSX, download } from "./export.js?v=cinema3";

$$("[data-brand]").forEach((el) => (el.outerHTML = BRAND_SVG));

let ds = null;
const view = $("#view");
const S = { // UI state (in memory only; nothing is persisted)
  q: "",
  matrix: { year: "all", show: { current_listed: true, late_only: true, no_outbreak_listed: true }, sampleOnly: false, jur: "", sel: null },
  records: { state: "", disease: "", section: "", quality: "", status: "", form: false, sort: ["week", -1], page: 0, sel: null },
  review: { tab: "rows", idx: 0, done: new Map() }, // done: id -> "reviewed" | "followup" (session only)
  drafts: { q: "", jur: "", fatal: false, idx: 0 },
  drawer: { list: [], i: -1, opener: null },
};
const PAGE = 50;

// ---------------- boot ----------------
function boot() {
  view.innerHTML = $("#loading")?.outerHTML || `<div class="loading" role="status"><div class="skel skel-h"></div><div class="skel skel-bar"></div><div class="skel skel-grid"></div></div>`;
  load().then((d) => {
    ds = d;
    ds.reviewRows = ds.records.filter((r) => reviewReasons(r, null).length);
    ds.diseases = [...countBy(ds.records, (r) => r.disease)].sort((a, b) => b[1] - a[1]);
    ds.statesPresent = [...new Set(ds.records.map((r) => r.state))].sort();
    $("#c-records").textContent = fmtInt(ds.records.length);
    $("#c-review").textContent = fmtInt(ds.reviewRows.length + ds.forms.length);
    $("#c-drafts").textContent = fmtInt(ds.forms.length);
    $("#dataset-meta").textContent = `${ds.meta.nWeeksSample}/${ds.meta.nWeeksTotal} weeks · ${String(ds.meta.sourceCommit || "").slice(0, 7)}`;
    route();
  }).catch((e) => {
    view.innerHTML = stateHTML("Couldn't load the sample data", `${esc(e.message)}. If you opened this file directly from disk, serve the folder over HTTP instead: python3 -m http.server 8080`, `<button class="btn btn-ghost btn-sm" id="retry">Try again</button>`, ICON_ALERT);
    $("#retry").addEventListener("click", boot);
  });
}

const ICON_ALERT = `<svg class="state-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3 22 20H2z" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round"/><path d="M12 9v5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/><circle cx="12" cy="17" r="1" fill="currentColor"/></svg>`;
const ICON_EMPTY = `<svg class="state-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="11" cy="11" r="6.5" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="m16 16 4.5 4.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>`;
const ICON_DONE = `<svg class="state-icon" viewBox="0 0 24 24" aria-hidden="true"><circle cx="12" cy="12" r="9" fill="none" stroke="currentColor" stroke-width="1.4"/><path d="m8 12.5 3 3 5-6" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
function stateHTML(title, body, action = "", icon = ICON_EMPTY) {
  return `<div class="state" role="status"><div>${icon}<h2>${title}</h2><p>${body}</p>${action}</div></div>`;
}
function countBy(arr, f) { const m = new Map(); for (const x of arr) { const k = f(x); m.set(k, (m.get(k) || 0) + 1); } return m; }

// ---------------- routing ----------------
function parseHash() {
  const h = location.hash.replace(/^#\/?/, "") || "matrix";
  const [path, qs] = h.split("?");
  const parts = path.split("/");
  return { parts, params: new URLSearchParams(qs || "") };
}
let currentView = null;
function route() {
  if (!ds) return;
  const { parts, params } = parseHash();
  let name = parts[0];
  if (name === "record") {
    const r = ds.recordsById.get(parts[1]);
    if (currentView !== "records") renderView("records");
    if (r) openDrawer(r.id, filteredRecords().map((x) => x.id));
    else toast("That record is not in this sample.");
    return;
  }
  if (!["matrix", "records", "review", "drafts", "exports"].includes(name)) name = "matrix";
  if (name === "matrix" && params.get("week")) S.matrix.sel = { week: params.get("week"), jur: params.get("j") || "" };
  if (name === "drafts" && parts[1]) { const i = draftList().findIndex((f) => f.id === parts[1]); if (i >= 0) S.drafts.idx = i; }
  renderView(name);
}
function renderView(name) {
  currentView = name;
  $$(".rail a").forEach((a) => a.toggleAttribute("aria-current", false));
  $(`.rail a[data-view="${name}"]`)?.setAttribute("aria-current", "page");
  document.title = `${{ matrix: "Matrix", records: "Records", review: "Review queue", drafts: "7-1-7 drafts", exports: "Exports" }[name]} · SilentStates`;
  ({ matrix: renderMatrix, records: renderRecords, review: renderReview, drafts: renderDrafts, exports: renderExports })[name]();
}
addEventListener("hashchange", () => { if (!/^#\/record\//.test(location.hash)) closeDrawer(true); route(); });

// global search
const qInput = $("#q");
let qT;
qInput.addEventListener("input", () => {
  clearTimeout(qT);
  qT = setTimeout(() => {
    S.q = qInput.value.trim();
    S.records.page = 0;
    S.records.sortClicked = false; // a new search ranks by relevance until a column header is clicked
    if (currentView !== "records") location.hash = "#/records";
    else renderRecords();
    view.scrollTop = 0;
  }, 140);
});
qInput.addEventListener("keydown", (e) => { if (e.key === "Escape") { qInput.value = ""; qInput.dispatchEvent(new Event("input")); qInput.blur(); } if (e.key === "Enter") { const first = $("table.grid tbody tr"); first?.focus(); } });
addEventListener("keydown", (e) => {
  const typing = /INPUT|SELECT|TEXTAREA/.test(document.activeElement?.tagName);
  if (e.key === "/" && !typing) { e.preventDefault(); qInput.focus(); qInput.select(); }
  if (!$("#drawer").hidden) {
    if (e.key === "Escape") closeDrawer();
    if (!typing && (e.key === "j" || e.key === "ArrowDown" && e.altKey)) stepDrawer(1);
    if (!typing && (e.key === "k" || e.key === "ArrowUp" && e.altKey)) stepDrawer(-1);
    if (e.key === "Tab") trapFocus(e, $(".drawer-panel"));
  } else if (!$("#about").hidden) {
    if (e.key === "Escape") closeAbout();
    if (e.key === "Tab") trapFocus(e, $(".modal-panel"));
  } else if (currentView === "review" && !typing) reviewKeys(e);
});
function trapFocus(e, root) {
  const f = $$("a[href], button:not([disabled]), input, select, [tabindex]:not([tabindex='-1'])", root).filter((x) => x.offsetParent !== null);
  if (!f.length) return;
  const first = f[0], last = f[f.length - 1];
  if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
  else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
}

function matchesQ(r, q) {
  if (!q) return true;
  const hay = (r.disease + " " + r.district + " " + r.state + " " + (r.uid || r.uidRaw || "") + " " + r.action + " " + r.id).toLowerCase();
  return q.toLowerCase().split(/\s+/).every((t) => hay.includes(t));
}
// Relevance tier for one search term: 0 district/state exact or prefix, 1 disease/UID exact or prefix,
// 2 substring in district/state/disease/UID, 3 only in the comment text or record id.
function termTier(r, t) {
  const place = [r.district, r.state].map((x) => (x || "").toLowerCase());
  const code = [r.disease, r.uid || r.uidRaw || ""].map((x) => (x || "").toLowerCase());
  if (place.some((x) => x.startsWith(t))) return 0;
  if (code.some((x) => x.startsWith(t))) return 1;
  if (place.concat(code).some((x) => x.includes(t))) return 2;
  return 3;
}
function relevance(r, q) { return q.toLowerCase().split(/\s+/).filter(Boolean).reduce((n, t) => n + termTier(r, t), 0); }
function hl(text, q) {
  const s = esc(text);
  if (!q) return s;
  const terms = q.split(/\s+/).filter((t) => t.length > 1).map((t) => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
  if (!terms.length) return s;
  return s.replace(new RegExp(`(${terms.map(esc).join("|")})`, "gi"), "<mark>$1</mark>");
}

// ---------------- MATRIX ----------------
let mx = null;
function renderMatrix() {
  const M = S.matrix;
  const years = [...new Set(ds.weeks.map((w) => w.year))];
  view.innerHTML = `
    <div class="view-head"><div><h1>Jurisdiction × week</h1><p>What each weekly bulletin lists for each of the ${ds.meta.jurisdictions.length} states and union territories. A cell says what the bulletin lists, nothing more.</p></div></div>
    <div class="toolbar" role="toolbar" aria-label="Matrix filters">
      <div class="seg" role="group" aria-label="Year">${["all", ...years].map((y) => `<button aria-pressed="${M.year == y}" data-year="${y}">${y === "all" ? "All years" : y}</button>`).join("")}</div>
      <span class="sep" aria-hidden="true"></span>
      <button class="toggle" data-show="current_listed" aria-pressed="${M.show.current_listed}"><i class="sw sw-current"></i>Outbreaks listed</button>
      <button class="toggle" data-show="late_only" aria-pressed="${M.show.late_only}"><i class="sw sw-late"></i>Late only</button>
      <button class="toggle" data-show="no_outbreak_listed" aria-pressed="${M.show.no_outbreak_listed}"><i class="sw sw-none"></i>None listed</button>
      <span class="sep" aria-hidden="true"></span>
      <button class="toggle" id="mx-sample" aria-pressed="${M.sampleOnly}"><i class="sw sw-out"></i>Hide weeks not in sample</button>
      <input class="input" id="mx-jur" type="search" placeholder="Filter jurisdictions" aria-label="Filter jurisdictions" value="${esc(M.jur)}">
    </div>
    <div class="mx-wrap">
      <div class="mx-main">
        <div class="mx-legend">
          <span class="mx-scale" aria-hidden="true">Listings in week <i style="background:var(--seq-1)"></i><i style="background:var(--seq-2)"></i><i style="background:var(--seq-3)"></i><i style="background:var(--seq-4)"></i><i style="background:var(--seq-5)"></i> 1 → 10+</span>
          <span class="result-count" id="mx-count"></span>
        </div>
        <div class="mx-grid">
          <div></div><div class="mx-years" id="mx-years" aria-hidden="true"></div>
          <div class="mx-rows" id="mx-rows"></div>
          <div class="mx-canvas-wrap"><canvas id="mx-canvas" tabindex="0" role="grid" aria-label="Matrix. Use arrow keys to move between cells and Enter to open the cell's records." aria-describedby="mx-live"></canvas></div>
        </div>
        <p class="mx-help">Click a cell, or focus the grid and use the arrow keys. Enter opens the first record for that cell.</p>
        <p class="sr-only" id="mx-live" aria-live="polite"></p>
      </div>
      <aside class="mx-side" id="mx-side" aria-live="polite"></aside>
    </div>`;
  $$("[data-year]").forEach((b) => b.addEventListener("click", () => { M.year = b.dataset.year === "all" ? "all" : +b.dataset.year; renderMatrix(); }));
  $$("[data-show]").forEach((b) => b.addEventListener("click", () => { M.show[b.dataset.show] = !M.show[b.dataset.show]; b.setAttribute("aria-pressed", M.show[b.dataset.show]); drawMx(); }));
  $("#mx-sample").addEventListener("click", (e) => { M.sampleOnly = !M.sampleOnly; renderMatrix(); });
  $("#mx-jur").addEventListener("input", (e) => { M.jur = e.target.value; layoutMx(); drawMx(); });
  layoutMx();
  bindMx();
  drawMx();
  renderMxSide();
}
function mxCols() {
  return ds.weeks.filter((w) => (S.matrix.year === "all" || w.year === S.matrix.year) && (!S.matrix.sampleOnly || w.inSample));
}
function mxRows() {
  const q = S.matrix.jur.trim().toLowerCase();
  return q ? ds.meta.jurisdictions.filter((j) => j.toLowerCase().includes(q)) : ds.meta.jurisdictions;
}
function layoutMx() {
  const cols = mxCols(), rows = mxRows();
  const wrap = $(".mx-canvas-wrap");
  const avail = Math.max(200, wrap.clientWidth - 2);
  const cw = Math.max(3, Math.min(22, avail / cols.length - 1));
  const ch = Math.max(12, Math.min(16, Math.round(cw * 1.4)));
  mx = { cols, rows, cells: ds.cells, cw, ch, gap: 1, cursor: mx?.cursor || null };
  $("#mx-rows").style.gridTemplateRows = `repeat(${rows.length}, ${ch + 1}px)`;
  $("#mx-rows").style.lineHeight = `${ch}px`;
  $("#mx-rows").innerHTML = rows.map((j, i) => `<button data-row="${i}" title="${esc(j)}" tabindex="-1">${esc(shortJur(j))}</button>`).join("") || mxNoRowHTML();
  let html = "", last = null;
  cols.forEach((w, i) => { if (w.year !== last) { html += `<span style="left:${i * (cw + 1)}px">${w.year}</span>`; last = w.year; } });
  $("#mx-years").innerHTML = html;
  const inS = cols.filter((w) => w.inSample).length;
  $("#mx-count").textContent = `${rows.length} jurisdictions · ${cols.length} weeks (${inS} in sample)`;
  $("#mx-to-records")?.addEventListener("click", () => {
    S.q = S.matrix.jur.trim(); qInput.value = S.q;
    Object.assign(S.records, { page: 0, sortClicked: false });
    location.hash = "#/records";
    view.scrollTop = 0;
  });
  $$("#mx-rows button[data-row]").forEach((b) => b.addEventListener("click", () => {
    const sel = S.matrix.sel, j = rows[+b.dataset.row];
    const w = sel && cols.find((c) => c.key === sel.week) || cols.find((c) => c.inSample);
    if (w) selectCell(w.key, j);
  }));
}
// No State/UT matches the filter: offer a search of the records (e.g. a district such as "Chennai") instead of a dead end.
function mxNoRowHTML() {
  const q = S.matrix.jur.trim();
  const n = q ? ds.records.filter((r) => matchesQ(r, q)).length : 0;
  if (!n) return `<span class="faint" style="font-size:12px">No match</span>`;
  return `<div style="font-size:11px;line-height:1.4;text-align:right;color:var(--text-3)">Not a State/UT.
    <button id="mx-to-records" style="white-space:normal;text-align:right;line-height:1.4;padding:4px 2px;color:var(--text);text-decoration:underline">Search ${fmtInt(n)} record${n === 1 ? "" : "s"} for “${esc(q)}” →</button></div>`;
}
function drawMx() {
  if (!mx) return;
  const sel = S.matrix.sel;
  const hiCol = sel ? mx.cols.findIndex((w) => w.key === sel.week) : -1, hiRow = sel ? mx.rows.indexOf(sel.jur) : -1;
  drawMatrix($("#mx-canvas"), { ...mx, crosshair: true, highlight: hiCol >= 0 && hiRow >= 0 ? { row: hiRow, col: hiCol } : null,
    dim: (ri, ci, c) => !!c && !S.matrix.show[c.cell] });
  $$("#mx-rows button").forEach((b, i) => b.classList.toggle("on", i === hiRow));
}
function bindMx() {
  const cv = $("#mx-canvas");
  const at = (e) => { const r = cv.getBoundingClientRect(); return hitMatrix(mx, e.clientX - r.left, e.clientY - r.top); };
  cv.addEventListener("mousemove", (e) => {
    const h = at(e);
    if (!h) return tip(null);
    const w = mx.cols[h.col], j = mx.rows[h.row], c = ds.cells.get(w.key + "|" + j);
    tip(`<div class="tip-title">${esc(j)}</div><div class="tip-row" style="margin-bottom:6px">${esc(weekLabel(w))} · ${esc(coverLabel(w))}</div>${cellTipBody(w, c)}`, e.clientX, e.clientY);
  });
  cv.addEventListener("mouseleave", () => tip(null));
  cv.addEventListener("click", (e) => { const h = at(e); if (h) selectCell(mx.cols[h.col].key, mx.rows[h.row]); });
  cv.addEventListener("keydown", (e) => {
    const d = { ArrowLeft: [0, -1], ArrowRight: [0, 1], ArrowUp: [-1, 0], ArrowDown: [1, 0] }[e.key];
    let sel = S.matrix.sel;
    let ci = sel ? mx.cols.findIndex((w) => w.key === sel.week) : -1, ri = sel ? mx.rows.indexOf(sel.jur) : -1;
    if (d) {
      e.preventDefault();
      if (ci < 0 || ri < 0) { ci = Math.max(0, mx.cols.findIndex((w) => w.inSample)); ri = 0; }
      else { ri = Math.min(mx.rows.length - 1, Math.max(0, ri + d[0])); ci = Math.min(mx.cols.length - 1, Math.max(0, ci + d[1] * (e.shiftKey ? 4 : 1))); }
      selectCell(mx.cols[ci].key, mx.rows[ri], true);
    }
    if (e.key === "Enter" && sel) {
      const recs = ds.recordsByCell.get(sel.week + "|" + sel.jur) || [];
      if (recs.length) openDrawer(recs[0].id, recs.map((r) => r.id), cv);
    }
  });
  addEventListener("resize", onMxResize);
}
function onMxResize() { if (currentView === "matrix" && $("#mx-canvas")) { layoutMx(); drawMx(); } else removeEventListener("resize", onMxResize); }
function cellTipBody(w, c) {
  if (!w.inSample) return `<div class="tip-row">Held back for evaluation. Not shown in this sample.</div>`;
  if (!c) return `<div class="tip-row">No cell recorded</div>`;
  return `<div class="tip-row">${CELL_TEXT[c.cell]}</div><div class="tip-row">Current week <b>${c.nCur}</b></div><div class="tip-row">Late reported <b>${c.nLate}</b></div>`;
}
function selectCell(week, jur, fromKey) {
  S.matrix.sel = { week, jur };
  drawMx();
  renderMxSide();
  const w = ds.weeksByKey.get(week), c = ds.cells.get(week + "|" + jur);
  if (fromKey) $("#mx-live").textContent = `${jur}, ${weekLabel(w)}: ${!w.inSample ? "not in sample" : c ? CELL_TEXT[c.cell] : "no cell"}`;
}
function renderMxSide() {
  const side = $("#mx-side"), sel = S.matrix.sel;
  if (!sel) {
    const inS = ds.weeks.filter((w) => w.inSample).length;
    const counts = countBy(ds.matrix, (m) => m[2]);
    side.innerHTML = `<div><p class="eyebrow" style="margin:0 0 8px">Nothing selected</p><h2>Pick a cell</h2></div>
      <p class="cell-note">Select any square to see what that week's bulletin lists for that jurisdiction, with links to each record and its source page.</p>
      <dl class="kv"><dt>Weeks in sample</dt><dd>${inS} of ${ds.weeks.length}</dd>
      <dt>Cells: outbreaks listed</dt><dd>${fmtInt(counts.get("current_listed"))}</dd>
      <dt>Cells: late reports only</dt><dd>${fmtInt(counts.get("late_only"))}</dd>
      <dt>Cells: none listed</dt><dd>${fmtInt(counts.get("no_outbreak_listed"))}</dd></dl>
      <p class="cell-note">“None listed” means the bulletin lists no outbreak for that place in that week. It is not evidence that no outbreak occurred or that one went undetected.</p>`;
    return;
  }
  const w = ds.weeksByKey.get(sel.week), c = ds.cells.get(sel.week + "|" + sel.jur), h = ds.headers[sel.week];
  const recs = (ds.recordsByCell.get(sel.week + "|" + sel.jur) || []).slice().sort((a, b) => (a.section > b.section ? 1 : -1));
  const sw = !w.inSample ? "sw-out" : !c ? "sw-none" : c.cell === "late_only" ? "sw-late" : c.cell === "no_outbreak_listed" ? "sw-none" : "sw-current";
  side.innerHTML = `<div><p class="eyebrow" style="margin:0 0 8px">${esc(weekLabel(w))} · ${esc(coverLabel(w))}</p><h2>${esc(sel.jur)}</h2></div>
    <span class="cell-badge"><i class="sw ${sw}"></i>${!w.inSample ? "Not in this sample" : c ? CELL_TEXT[c.cell] : "No cell recorded"}</span>
    ${!w.inSample ? `<p class="cell-note">This week is held back so it stays untouched for evaluation. Its data exists but is not shown in the demo.</p>` : `
    <dl class="kv"><dt>Current-week listings</dt><dd>${c ? c.nCur : 0}</dd><dt>Late-reported listings</dt><dd>${c ? c.nLate : 0}</dd>
    ${h ? `<dt>Bulletin header</dt><dd>${h.present ? "present" : "absent"}${h.consistency ? ", " + esc(h.consistency) : ""}</dd>` : ""}
    <dt>Source file</dt><dd class="mono" style="font-size:11px">${esc(w.file.slice(0, 22))}${w.file.length > 22 ? "…" : ""}</dd></dl>
    ${c && c.cell === "no_outbreak_listed" ? `<p class="cell-note">The bulletin lists no outbreak here this week. That alone does not show whether one occurred.</p>` : ""}
    ${recs.length ? `<div class="mini-list">${recs.map((r) => `<button class="mini" data-id="${r.id}"><span class="t">${esc(r.disease)}</span><span class="m"><span>${esc(r.district)}</span><span class="num">${fmtInt(r.cases)} cases</span>${r.section === "late_reported" ? `<span class="tag tag-late">late</span>` : ""}${reviewReasons(r, null).length ? `<span class="tag tag-flag">flag</span>` : ""}</span></button>`).join("")}</div>` : ""}
    <a class="link-arrow" href="${esc(w.pdfUrl)}" target="_blank" rel="noopener" style="font-size:12px">Open this week's official PDF ↗</a>`}`;
  $$(".mini", side).forEach((b) => b.addEventListener("click", () => openDrawer(b.dataset.id, recs.map((r) => r.id), b)));
}

// ---------------- RECORDS ----------------
function filteredRecords() {
  const F = S.records;
  let rs = ds.records.filter((r) => (!F.state || r.state === F.state) && (!F.disease || r.disease === F.disease) && (!F.section || r.section === F.section)
    && (!F.quality || r.quality === F.quality) && (!F.status || r.status === F.status) && (!F.form || ds.formsById.has(r.id)) && matchesQ(r, S.q));
  const [k, dir] = F.sort;
  const key = { week: (r) => ds.weeksByKey.get(r.week).i * 1000 + r.page, place: (r) => r.state + r.district, disease: (r) => r.disease.toLowerCase(),
    cases: (r) => r.cases ?? -1, deaths: (r) => r.deaths ?? -1, start: (r) => r.dateStart || "" }[k];
  const bySort = (a, b) => { const x = key(a), y = key(b); return (x < y ? -1 : x > y ? 1 : 0) * dir; };
  if (S.q && !F.sortClicked) {
    const rel = new Map(rs.map((r) => [r.id, relevance(r, S.q)]));
    rs.sort((a, b) => rel.get(a.id) - rel.get(b.id) || bySort(a, b));
  } else rs.sort(bySort);
  return rs;
}
function renderRecords() {
  const F = S.records;
  const rs = filteredRecords();
  const pages = Math.max(1, Math.ceil(rs.length / PAGE));
  F.page = Math.min(F.page, pages - 1);
  const slice = rs.slice(F.page * PAGE, F.page * PAGE + PAGE);
  const active = [F.state, F.disease, F.section, F.quality, F.status, F.form, S.q].filter(Boolean).length;
  const th = (k, label, cls = "") => `<th class="${cls}" aria-sort="${F.sort[0] === k ? (F.sort[1] > 0 ? "ascending" : "descending") : "none"}"><button data-sort="${k}">${label}</button></th>`;
  view.innerHTML = `
    <div class="view-head"><div><h1>Records</h1><p>One row per outbreak line in the sample bulletins. Search covers disease, place, UID and the printed comments.</p></div></div>
    <div class="toolbar" role="toolbar" aria-label="Record filters">
      <div class="select"><select id="f-state" aria-label="State or UT"><option value="">All states / UTs</option>${ds.statesPresent.map((s) => `<option ${F.state === s ? "selected" : ""}>${esc(s)}</option>`).join("")}</select></div>
      <div class="select"><select id="f-disease" aria-label="Disease as printed"><option value="">All diseases (as printed)</option>${ds.diseases.map(([d, n]) => `<option value="${esc(d)}" ${F.disease === d ? "selected" : ""}>${esc(d)} (${n})</option>`).join("")}</select></div>
      <div class="seg" role="group" aria-label="Section">${[["", "All"], ["current_week", "Current"], ["late_reported", "Late"]].map(([v, l]) => `<button data-section="${v}" aria-pressed="${F.section === v}">${l}</button>`).join("")}</div>
      <div class="seg" role="group" aria-label="Quality">${[["", "Any quality"], ["clean", "Clean"], ["flagged", "Flagged"]].map(([v, l]) => `<button data-quality="${v}" aria-pressed="${F.quality === v}">${l}</button>`).join("")}</div>
      <div class="select"><select id="f-status" aria-label="Status"><option value="">Any status</option>${Object.entries(STATUS).map(([k, l]) => `<option value="${k}" ${F.status === k ? "selected" : ""}>${l}</option>`).join("")}</select></div>
      <button class="toggle" id="f-form" aria-pressed="${F.form}">Has 7-1-7 draft</button>
      <span class="grow"></span>
      <span class="result-count" aria-live="polite">${fmtInt(rs.length)} of ${fmtInt(ds.records.length)}</span>
      ${active ? `<button class="btn btn-ghost btn-tiny" id="f-clear">Clear ${active > 1 ? "filters" : "filter"}</button>` : ""}
    </div>
    <div class="table-wrap">${rs.length ? `
      <table class="grid" aria-label="Records">
        <thead><tr>${th("week", "Week · page")}${th("place", "Place")}${th("disease", "Disease")}${th("cases", "Cases", "n")}${th("deaths", "Deaths", "n")}${th("start", "Start (as printed)", "col-hide-sm")}<th class="col-hide-sm"><span class="th">Section</span></th><th><span class="th">Flags</span></th></tr></thead>
        <tbody>${slice.map((r) => {
          const w = ds.weeksByKey.get(r.week), rs2 = reviewReasons(r, ds.formsById.get(r.id));
          return `<tr tabindex="0" data-id="${r.id}" class="${F.sel === r.id ? "sel" : ""}">
            <td><div class="cell-main mono">${esc(weekLabel(w))}</div><div class="cell-sub">p.${r.page}</div></td>
            <td><div class="cell-main">${hl(r.district, S.q)}</div><div class="cell-sub">${hl(r.state, S.q)}</div></td>
            <td><div class="cell-main">${hl(r.disease, S.q)}</div><div class="cell-sub mono">${hl(r.uid || r.uidRaw || "UID unparsed", S.q)}</div></td>
            <td class="n">${fmtInt(r.cases)}</td><td class="n">${fmtInt(r.deaths)}</td>
            <td class="col-hide-sm"><div>${fmtDate(r.dateStart)}</div><div class="cell-sub mono">“${esc(r.dateStartRaw)}”</div></td>
            <td class="col-hide-sm">${r.section === "late_reported" ? `<span class="tag tag-late">Late</span>` : `<span class="tag tag-current">Current</span>`}</td>
            <td><div class="tags">${rs2.length ? rs2.map((x) => `<span class="tag ${x.kind === "form" ? "tag-review" : "tag-flag"}">${esc(x.label)}</span>`).join("") : `<span class="faint" style="font-size:12px">—</span>`}</div></td></tr>`;
        }).join("")}</tbody></table>
      <div class="pager"><span>Showing ${fmtInt(F.page * PAGE + 1)}–${fmtInt(Math.min(rs.length, F.page * PAGE + PAGE))} of ${fmtInt(rs.length)}</span>
        <div class="btns"><button class="btn btn-ghost btn-tiny" id="pg-prev" ${F.page === 0 ? "disabled" : ""}>Previous</button><button class="btn btn-ghost btn-tiny" id="pg-next" ${F.page >= pages - 1 ? "disabled" : ""}>Next</button></div></div>`
      : stateHTML("No records match", `Nothing in the sample matches ${S.q ? `“${esc(S.q)}”` : "these filters"}. The sample covers 63 of 145 weeks, so a record may exist in weeks not shown here.`, `<button class="btn btn-ghost btn-sm" id="f-clear2">Clear search and filters</button>`)}
    </div>`;
  const rerender = () => { F.page = 0; renderRecords(); };
  $("#f-state").addEventListener("change", (e) => { F.state = e.target.value; rerender(); });
  $("#f-disease").addEventListener("change", (e) => { F.disease = e.target.value; rerender(); });
  $("#f-status").addEventListener("change", (e) => { F.status = e.target.value; rerender(); });
  $$("[data-section]").forEach((b) => b.addEventListener("click", () => { F.section = b.dataset.section; rerender(); }));
  $$("[data-quality]").forEach((b) => b.addEventListener("click", () => { F.quality = b.dataset.quality; rerender(); }));
  $("#f-form").addEventListener("click", () => { F.form = !F.form; rerender(); });
  const clear = () => { Object.assign(F, { state: "", disease: "", section: "", quality: "", status: "", form: false, page: 0 }); S.q = ""; qInput.value = ""; renderRecords(); };
  $("#f-clear")?.addEventListener("click", clear); $("#f-clear2")?.addEventListener("click", clear);
  $$("[data-sort]").forEach((b) => b.addEventListener("click", () => { const k = b.dataset.sort; F.sort = [k, F.sort[0] === k ? -F.sort[1] : (k === "place" || k === "disease" ? 1 : -1)]; F.sortClicked = true; renderRecords(); $(`[data-sort="${k}"]`)?.focus(); }));
  $("#pg-prev")?.addEventListener("click", () => { F.page--; renderRecords(); view.scrollTop = 0; });
  $("#pg-next")?.addEventListener("click", () => { F.page++; renderRecords(); view.scrollTop = 0; });
  const ids = rs.map((r) => r.id);
  $$("table.grid tbody tr").forEach((tr) => {
    const open = () => { F.sel = tr.dataset.id; openDrawer(tr.dataset.id, ids, tr); };
    tr.addEventListener("click", open);
    tr.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); }
      if (e.key === "ArrowDown") { e.preventDefault(); tr.nextElementSibling?.focus(); }
      if (e.key === "ArrowUp") { e.preventDefault(); tr.previousElementSibling?.focus(); }
    });
  });
}

// ---------------- RECORD DETAIL ----------------
function recordHTML(r, { inline = false } = {}) {
  const w = ds.weeksByKey.get(r.week), f = ds.formsById.get(r.id), img = pageImage(ds, r);
  const reasons = reviewReasons(r, f);
  const fld = (k, v, p) => `<div class="fld"><div class="k">${k}</div><div class="v">${v}</div>${p ? `<div class="p">${p}</div>` : ""}</div>`;
  return `<div class="rd">
    <div class="rd-head"><p class="eyebrow">${esc(weekLabel(w))} · ${SECTION[r.section]} · page ${r.page}</p>
      <h2 id="${inline ? "" : "drawer-title"}">${esc(r.disease)}</h2>
      <p class="sub">${esc(r.district)}, ${esc(r.state)}</p>
      <div class="rd-tags">${r.quality === "flagged" ? `<span class="tag tag-flag">Flagged row</span>` : `<span class="tag tag-ok">Clean</span>`}${f ? `<span class="tag tag-review">7-1-7 draft</span>` : ""}<span class="tag">${esc(STATUS[r.status])}</span></div></div>
    <section class="rd-sec"><h3>Source page <a href="${esc(r.pageAnchor)}" target="_blank" rel="noopener">Official PDF, page ${r.page} ↗</a></h3>
      ${img ? `<button class="page-view" aria-label="Expand source page" data-zoom><img src="${img}" alt="Page ${r.page} of ${esc(w.file)}" width="1268" height="980" loading="lazy"><span class="paper-tag">${esc(w.file)} · p.${r.page}</span></button>`
        : `<div class="page-missing"><b>Page image not bundled with this sample.</b><span>Only two development bulletins have rendered page images here. The link above opens page ${r.page} of the official PDF on the IDSP site.</span></div>`}</section>
    <section class="rd-sec"><h3>Quoted evidence <span class="faint" style="font-family:var(--f-ui);letter-spacing:0;text-transform:none">“Comments / action taken”, as printed</span></h3>
      ${r.action ? `<blockquote class="quote">${hl(r.action, S.q)}</blockquote>` : `<p class="faint">No comment text printed.</p>`}</section>
    <section class="rd-sec"><h3>Structured fields</h3><div class="fields">
      ${fld("Unique ID", `<span class="mono">${esc(r.uid || "—")}</span>`, r.uidRaw && r.uidRaw !== r.uid ? `printed “${esc(r.uidRaw)}”` : "")}
      ${fld("State / UT", esc(r.state))}
      ${fld("District", esc(r.district))}
      ${fld("Disease (as printed)", esc(r.disease))}
      ${fld("Cases", `<span class="num">${fmtInt(r.cases)}</span>`, r.cases == null ? "blank: could not be read" : "")}
      ${fld("Deaths", `<span class="num">${fmtInt(r.deaths)}</span>`, r.deaths == null ? "blank: could not be read" : "")}
      ${fld("Start of outbreak", fmtDate(r.dateStart), `printed “${esc(r.dateStartRaw)}”`)}
      ${fld("Date of reporting", fmtDate(r.dateReported), `printed “${esc(r.dateReportedRaw)}”`)}
      ${fld("Printed interval", r.intervalDays == null ? "—" : `${r.intervalDays} day${Math.abs(r.intervalDays) === 1 ? "" : "s"}`, "reporting minus start, as printed")}
      ${fld("Status", esc(r.statusRaw || "—"))}
    </div></section>
    <section class="rd-sec"><h3>Flags and review</h3>
      ${r.flags.length ? `<div class="flags">${r.flags.map((x) => `<div class="flag"><span class="tag ${flagInfo(x).review ? "tag-flag" : ""}">${esc(flagInfo(x).label)}</span><span>${esc(flagInfo(x).text)}</span></div>`).join("")}</div>` : `<p class="faint" style="margin:0;font-size:13px">No parser flags.</p>`}
      ${reasons.length ? `<p style="margin:12px 0 0;font-size:13px;color:var(--text-2)">In the review queue for: ${reasons.map((x) => esc(x.label)).join(", ")}.</p>` : ""}
    </section>
    ${f ? `<section class="rd-sec"><h3>7-1-7 draft <a href="#/drafts/${r.id}">Open draft →</a></h3><div class="form-sum">
      <div class="row"><span class="faint">Emergence (proxy)</span><span class="mono">${fmtDate(f.emergenceProxy)}</span></div>
      <div class="row"><span class="faint">Detection · notification</span><span class="mono faint">left blank</span></div>
      <div class="row"><span class="faint">Response actions with quoted evidence</span><span class="num">${f.actions.filter((a) => a.status === "evidenced_in_text").length} of ${f.actions.length}</span></div>
      <span class="stamp">Machine pre-fill · human review required</span></div></section>` : ""}
    <section class="rd-sec"><h3>Provenance</h3><dl class="prov">
      <dt>Record</dt><dd>${r.id}</dd><dd><button class="copy-mini" data-copyv="${r.id}">Copy</button></dd>
      <dt>Bulletin</dt><dd>${esc(w.file)}</dd><dd></dd>
      <dt>sha256</dt><dd>${r.pdfSha}</dd><dd><button class="copy-mini" data-copyv="${r.pdfSha}">Copy</button></dd>
      <dt>Page link</dt><dd>${esc(r.pageAnchor)}</dd><dd><button class="copy-mini" data-copyv="${esc(r.pageAnchor)}">Copy</button></dd>
      <dt>Covers</dt><dd>${esc(coverLabel(w))}</dd><dd></dd>
    </dl></section>
  </div>`;
}
function bindRecord(root) {
  $$("[data-zoom]", root).forEach((b) => b.addEventListener("click", () => { b.classList.toggle("zoom"); b.setAttribute("aria-label", b.classList.contains("zoom") ? "Collapse source page" : "Expand source page"); }));
  $$("[data-copyv]", root).forEach((b) => b.addEventListener("click", async () => toast((await copyText(b.dataset.copyv)) ? "Copied" : "Copy failed")));
}
function openDrawer(id, list, opener) {
  const d = $("#drawer");
  S.drawer = { list: list && list.length ? list : [id], i: 0, opener: opener || document.activeElement };
  if (!S.drawer.list.includes(id)) S.drawer.list = [id];
  S.drawer.i = S.drawer.list.indexOf(id);
  d.hidden = false;
  fillDrawer();
  $(".drawer-panel").focus();
  if (location.hash !== `#/record/${id}`) history.replaceState(null, "", `#/record/${id}`);
}
function fillDrawer() {
  const { list, i } = S.drawer, id = list[i], r = ds.recordsById.get(id);
  $("#drawer-body").innerHTML = recordHTML(r);
  $("#drawer-body").scrollTop = 0;
  bindRecord($("#drawer-body"));
  $("#d-prev").disabled = i <= 0; $("#d-next").disabled = i >= list.length - 1;
  $("#d-pos").textContent = list.length > 1 ? `${i + 1} / ${list.length}` : "";
  S.records.sel = id;
  history.replaceState(null, "", `#/record/${id}`);
}
function stepDrawer(k) { const n = S.drawer.i + k; if (n >= 0 && n < S.drawer.list.length) { S.drawer.i = n; fillDrawer(); } }
function closeDrawer(silent) {
  const d = $("#drawer");
  if (d.hidden) return;
  d.hidden = true;
  if (!silent && /^#\/record\//.test(location.hash)) history.replaceState(null, "", `#/${currentView || "records"}`);
  if (currentView === "records" && !silent) $$("table.grid tbody tr").forEach((tr) => tr.classList.toggle("sel", tr.dataset.id === S.records.sel));
  S.drawer.opener?.focus?.();
}
$("#d-prev").addEventListener("click", () => stepDrawer(-1));
$("#d-next").addEventListener("click", () => stepDrawer(1));
$$("#drawer [data-close]").forEach((b) => b.addEventListener("click", () => closeDrawer()));

// ---------------- REVIEW QUEUE ----------------
function reviewList() { return S.review.tab === "rows" ? ds.reviewRows : ds.forms.map((f) => ds.recordsById.get(f.id)).filter(Boolean); }
function renderReview() {
  const R = S.review, list = reviewList();
  R.idx = Math.min(R.idx, Math.max(0, list.length - 1));
  const done = list.filter((r) => R.done.has(R.tab + ":" + r.id)).length;
  view.innerHTML = `
    <div class="view-head"><div><h1>Review queue</h1><p>Rows the parser could not settle on its own, and every 7-1-7 draft. Work through them with the source page beside each record.</p></div>
      <div class="progress"><span>${done} of ${list.length} reviewed this session</span><span class="progress-bar"><i style="width:${list.length ? (100 * done / list.length) : 0}%"></i></span></div></div>
    <div class="toolbar"><div class="seg" role="tablist" aria-label="Queue">
      <button role="tab" data-tab="rows" aria-pressed="${R.tab === "rows"}" aria-selected="${R.tab === "rows"}">Flagged rows (${ds.reviewRows.length})</button>
      <button role="tab" data-tab="forms" aria-pressed="${R.tab === "forms"}" aria-selected="${R.tab === "forms"}">7-1-7 drafts (${ds.forms.length})</button></div></div>
    <p class="banner">Demo mode. Decisions here stay in this browser tab and disappear on reload. They are not saved, not sent anywhere, and are not evaluation labels.</p>
    ${list.length ? `<div class="ld"><div class="ld-list" role="listbox" aria-label="Queue items" id="rv-list">${list.map((r, i) => {
      const st = R.done.get(R.tab + ":" + r.id), w = ds.weeksByKey.get(r.week);
      const reasons = reviewReasons(r, R.tab === "forms" ? ds.formsById.get(r.id) : null).filter((x) => R.tab === "forms" ? x.kind === "form" || x.kind === "flag" : x.kind !== "form");
      return `<button class="ld-item ${st ? "done" : ""}" role="option" aria-selected="${i === R.idx}" data-i="${i}" tabindex="${i === R.idx ? 0 : -1}" id="rv-${i}">
        <span class="t"><span>${esc(r.disease)}</span>${st ? `<span class="done-mark">${st === "reviewed" ? "✓ reviewed" : "follow-up"}</span>` : ""}</span>
        <span class="m"><span>${esc(r.district)}, ${esc(r.state)}</span><span class="mono faint">${esc(weekLabel(w))}</span></span>
        <span class="m">${reasons.map((x) => `<span class="tag ${x.kind === "form" ? "tag-review" : "tag-flag"}">${esc(x.label)}</span>`).join("")}</span></button>`;
    }).join("")}</div>
    <div class="ld-detail" id="rv-detail"></div></div>` : stateHTML("Queue is empty", "Nothing in this sample needs review in this queue.", "", ICON_DONE)}`;
  $$("[data-tab]").forEach((b) => b.addEventListener("click", () => { R.tab = b.dataset.tab; R.idx = 0; renderReview(); }));
  $$(".ld-item").forEach((b) => b.addEventListener("click", () => { R.idx = +b.dataset.i; showReviewItem(); }));
  if (list.length) showReviewItem(false);
}
function showReviewItem(focus = true) {
  const R = S.review, list = reviewList(), r = list[R.idx];
  $$(".ld-item").forEach((b, i) => { b.setAttribute("aria-selected", i === R.idx); b.tabIndex = i === R.idx ? 0 : -1; });
  const item = $("#rv-" + R.idx);
  item?.scrollIntoView({ block: "nearest" });
  if (focus) item?.focus();
  const key = R.tab + ":" + r.id, st = R.done.get(key);
  $("#rv-detail").innerHTML = `<div class="ld-actions">
      <button class="btn btn-primary btn-tiny" data-act="reviewed">${st === "reviewed" ? "Reviewed ✓" : "Mark reviewed"} <kbd class="mono faint" style="font-size:10px">r</kbd></button>
      <button class="btn btn-ghost btn-tiny" data-act="followup">${st === "followup" ? "Follow-up ✓" : "Needs follow-up"} <kbd class="mono faint" style="font-size:10px">f</kbd></button>
      ${st ? `<button class="btn btn-ghost btn-tiny" data-act="undo">Undo</button>` : ""}
      <span class="note">j / k to move · decisions are not saved</span></div>
    ${R.tab === "forms" ? `<div class="dv"><div class="draft-app">${draftHTML(ds, ds.formsById.get(r.id), r)}</div></div>` : recordHTML(r, { inline: true })}`;
  bindRecord($("#rv-detail"));
  $("#rv-detail").scrollTop = 0;
  $$("[data-act]", $("#rv-detail")).forEach((b) => b.addEventListener("click", () => decide(b.dataset.act)));
}
function decide(act) {
  const R = S.review, list = reviewList(), r = list[R.idx], key = R.tab + ":" + r.id;
  if (act === "undo") R.done.delete(key); else R.done.set(key, act);
  const done = list.filter((x) => R.done.has(R.tab + ":" + x.id)).length;
  if (act !== "undo") {
    const next = list.findIndex((x, i) => i > R.idx && !R.done.has(R.tab + ":" + x.id));
    if (next >= 0) R.idx = next;
  }
  renderReview();
  $("#rv-" + R.idx)?.focus();
  if (done === list.length && act !== "undo") toast("Queue cleared for this session");
}
function reviewKeys(e) {
  const list = reviewList(); if (!list.length) return;
  if (e.key === "j" || e.key === "ArrowDown") { e.preventDefault(); S.review.idx = Math.min(list.length - 1, S.review.idx + 1); showReviewItem(); }
  if (e.key === "k" || e.key === "ArrowUp") { e.preventDefault(); S.review.idx = Math.max(0, S.review.idx - 1); showReviewItem(); }
  if (e.key === "r") decide("reviewed");
  if (e.key === "f") decide("followup");
}

// ---------------- 7-1-7 DRAFTS ----------------
function draftList() {
  const D = S.drafts, q = D.q.toLowerCase();
  return ds.forms.filter((f) => { const r = ds.recordsById.get(f.id);
    return (!D.jur || f.jurisdiction === D.jur) && (!D.fatal || (r && r.deaths > 0)) && (!q || (f.disease + " " + f.jurisdiction + " " + (r ? r.district : "")).toLowerCase().includes(q)); })
    .sort((a, b) => ds.weeksByKey.get(ds.recordsById.get(b.id).week).i - ds.weeksByKey.get(ds.recordsById.get(a.id).week).i);
}
function renderDrafts() {
  const D = S.drafts, list = draftList();
  D.idx = Math.min(D.idx, Math.max(0, list.length - 1));
  const jurs = [...new Set(ds.forms.map((f) => f.jurisdiction))].sort();
  view.innerHTML = `
    <div class="view-head"><div><h1>7-1-7 assessment drafts</h1><p>Pre-filled for fatal outbreaks and diseases on SilentStates' triage list. Each draft fills only what the bulletin states and quotes its evidence. Every one needs human review before use.</p></div></div>
    <div class="toolbar">
      <input class="input" id="d-q" type="search" placeholder="Filter drafts" aria-label="Filter drafts" value="${esc(D.q)}">
      <div class="select"><select id="d-jur" aria-label="Jurisdiction"><option value="">All jurisdictions</option>${jurs.map((j) => `<option ${D.jur === j ? "selected" : ""}>${esc(j)}</option>`).join("")}</select></div>
      <button class="toggle" id="d-fatal" aria-pressed="${D.fatal}">Fatal only</button>
      <span class="grow"></span><span class="result-count">${fmtInt(list.length)} of ${fmtInt(ds.forms.length)} drafts</span>
    </div>
    ${list.length ? `<div class="ld"><div class="ld-list" role="listbox" aria-label="Drafts">${list.map((f, i) => {
      const r = ds.recordsById.get(f.id), w = ds.weeksByKey.get(r.week), ev = f.actions.filter((a) => a.status === "evidenced_in_text").length;
      return `<button class="ld-item" role="option" data-i="${i}" id="dr-${i}" aria-selected="${i === D.idx}" tabindex="${i === D.idx ? 0 : -1}">
        <span class="t"><span>${esc(f.disease)}</span><span class="mono faint" style="font-size:11px">${esc(weekLabel(w))}</span></span>
        <span class="m"><span>${esc(r.district)}, ${esc(f.jurisdiction)}</span></span>
        <span class="m">${r.deaths > 0 ? `<span class="tag tag-review">${r.deaths} death${r.deaths === 1 ? "" : "s"}</span>` : ""}<span class="tag">${ev}/7 actions quoted</span></span></button>`;
    }).join("")}</div><div class="ld-detail" id="dr-detail"></div></div>`
    : stateHTML("No drafts match", "Try a different filter. Drafts exist only for fatal outbreaks and triage-list diseases.", `<button class="btn btn-ghost btn-sm" id="d-clear">Clear filters</button>`)}`;
  let t;
  $("#d-q").addEventListener("input", (e) => { clearTimeout(t); t = setTimeout(() => { D.q = e.target.value; D.idx = 0; renderDrafts(); $("#d-q").focus(); const v = $("#d-q"); v.setSelectionRange(v.value.length, v.value.length); }, 160); });
  $("#d-jur").addEventListener("change", (e) => { D.jur = e.target.value; D.idx = 0; renderDrafts(); });
  $("#d-fatal").addEventListener("click", () => { D.fatal = !D.fatal; D.idx = 0; renderDrafts(); });
  $("#d-clear")?.addEventListener("click", () => { Object.assign(D, { q: "", jur: "", fatal: false, idx: 0 }); renderDrafts(); });
  const items = $$(".ld-item");
  items.forEach((b, i) => {
    b.addEventListener("click", () => { D.idx = i; showDraft(); });
    b.addEventListener("keydown", (e) => { const k = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (k) { e.preventDefault(); D.idx = Math.max(0, Math.min(items.length - 1, D.idx + k)); showDraft(true); } });
  });
  if (list.length) showDraft(false);
}
function showDraft(focus) {
  const D = S.drafts, list = draftList(), f = list[D.idx], r = ds.recordsById.get(f.id);
  $$(".ld-item").forEach((b, i) => { b.setAttribute("aria-selected", i === D.idx); b.tabIndex = i === D.idx ? 0 : -1; });
  const it = $("#dr-" + D.idx); it?.scrollIntoView({ block: "nearest" }); if (focus) it?.focus();
  $("#dr-detail").innerHTML = `<div class="ld-actions"><span class="note" style="margin-left:0">Draft for record <span class="mono">${f.id}</span>. Method: ${esc(f.method)} (text rules).</span><button class="btn btn-ghost btn-tiny" data-rec="${f.id}" style="margin-left:auto">Open record</button></div>
    <div class="dv"><div class="draft-app">${draftHTML(ds, f, r)}</div>
    <p class="banner" style="margin:0">Emergence uses the bulletin's printed start date as a proxy. Detection and notification are left blank because the bulletin does not state them separately. Action dates are never taken from the comments text.</p></div>`;
  $("[data-rec]", $("#dr-detail")).addEventListener("click", (e) => openDrawer(f.id, list.map((x) => x.id), e.currentTarget));
  $("#dr-detail").scrollTop = 0;
  history.replaceState(null, "", `#/drafts/${f.id}`);
}

// ---------------- EXPORTS ----------------
const REC_COLS = ["row_id", "uid", "uid_printed", "section", "state", "district", "disease_printed", "cases", "deaths", "date_start", "date_start_printed", "date_reported", "date_reported_printed", "interval_days_printed", "status_printed", "action_text", "flags", "quality", "bulletin_week", "page", "page_anchor", "pdf_sha256"];
const recRow = (r) => ({ row_id: r.id, uid: r.uid, uid_printed: r.uidRaw, section: r.section, state: r.state, district: r.district, disease_printed: r.disease, cases: r.cases, deaths: r.deaths,
  date_start: r.dateStart, date_start_printed: r.dateStartRaw, date_reported: r.dateReported, date_reported_printed: r.dateReportedRaw, interval_days_printed: r.intervalDays,
  status_printed: r.statusRaw, action_text: r.action, flags: r.flags, quality: r.quality, bulletin_week: r.week, page: r.page, page_anchor: r.pageAnchor, pdf_sha256: r.pdfSha });
const FORM_COLS = ["row_id", "disease_printed", "jurisdiction", "date_emergence_proxy", "date_detection", "date_notification", "date_reported_bulletin", ...[1, 2, 3, 4, 5, 6, 7].flatMap((i) => [`era${i}_status`, `era${i}_evidence`]), "method", "human_review_required", "page_anchor"];
const formRow = (f) => { const o = { row_id: f.id, disease_printed: f.disease, jurisdiction: f.jurisdiction, date_emergence_proxy: f.emergenceProxy, date_detection: f.detection, date_notification: f.notification, date_reported_bulletin: f.reportedBulletin, method: f.method, human_review_required: f.humanReview ? "true" : "false", page_anchor: f.pageAnchor };
  f.actions.forEach((a, i) => { o[`era${i + 1}_status`] = a.status; o[`era${i + 1}_evidence`] = a.evidence; }); return o; };
const CELL_COLS = ["bulletin_week", "cover_range", "jurisdiction", "cell", "n_current", "n_late", "pdf_sha256"];
const cellRows = () => ds.matrix.map(([week, jur, cell, nCur, nLate]) => { const w = ds.weeksByKey.get(week); return { bulletin_week: week, cover_range: w.coverRange, jurisdiction: jur, cell, n_current: nCur, n_late: nLate, pdf_sha256: w.sha256 }; });

function renderExports() {
  const filtered = filteredRecords();
  const anyFilter = filtered.length !== ds.records.length;
  const sets = [
    { id: "records", title: anyFilter ? "Records (your current filters)" : "Records", desc: `Every outbreak row${anyFilter ? " matching your Records filters and search" : " in the sample"}, with the printed values kept beside the normalised ones.`, cols: REC_COLS, rows: () => filtered.map(recRow), n: filtered.length },
    { id: "forms", title: "7-1-7 drafts", desc: "One row per draft, with each response action's status and quoted evidence. Every row is marked as needing human review.", cols: FORM_COLS, rows: () => ds.forms.map(formRow), n: ds.forms.length },
    { id: "matrix", title: "Jurisdiction × week matrix", desc: "One row per jurisdiction per sample week. “no_outbreak_listed” means the bulletin lists none, nothing more.", cols: CELL_COLS, rows: cellRows, n: ds.matrix.length },
  ];
  view.innerHTML = `
    <div class="view-head"><div><h1>Exports</h1><p>Files are generated in your browser from the sample dataset. Nothing is uploaded. Every row keeps the columns that lead back to its source (highlighted below).</p></div></div>
    <p class="banner">Sample export: development split only (${ds.meta.nWeeksSample} of ${ds.meta.nWeeksTotal} weeks). Unverified parser output. Field accuracy was scored once on 15 held-out rows outside this sample (100.0%, 120 of 120 fields, one annotator).</p>
    <div class="ex">${sets.map((s) => `<section class="ex-card" aria-labelledby="ex-${s.id}">
      <div><h2 id="ex-${s.id}">${s.title}</h2><p>${s.desc}</p>
        <div class="ex-meta"><span><b>${fmtInt(s.n)}</b> rows</span><span><b>${s.cols.length}</b> columns</span>${anyFilter && s.id === "records" ? `<a href="#/records" class="linkish">Edit filters</a>` : ""}</div></div>
      <div class="ex-actions"><button class="btn btn-ghost btn-sm" data-ex="${s.id}" data-fmt="csv" ${s.n ? "" : "disabled"}>CSV</button><button class="btn btn-primary btn-sm" data-ex="${s.id}" data-fmt="xlsx" ${s.n ? "" : "disabled"}>Excel (.xlsx)</button></div>
      <div class="ex-preview">${previewTable(s.cols, s.rows().slice(0, 4))}</div></section>`).join("")}</div>`;
  $$("[data-ex]").forEach((b) => b.addEventListener("click", () => {
    const s = sets.find((x) => x.id === b.dataset.ex), rows = s.rows();
    const stamp = `sample-${String(ds.meta.sourceCommit || "").slice(0, 7)}`;
    const name = `silentstates-${s.id}-${stamp}`;
    if (b.dataset.fmt === "csv") download(new Blob([toCSV(s.cols, rows)], { type: "text/csv;charset=utf-8" }), name + ".csv");
    else download(toXLSX([{ name: s.title.replace(/[^\w ×-]/g, "").slice(0, 31), columns: s.cols, rows }, { name: "About", columns: ["field", "value"], rows: aboutRows() }]), name + ".xlsx");
    toast(`Exported ${fmtInt(rows.length)} rows as ${b.dataset.fmt.toUpperCase()}`);
  }));
}
function previewTable(cols, rows) {
  const prov = new Set(["row_id", "page", "page_anchor", "pdf_sha256"]);
  return `<table><thead><tr>${cols.map((c) => `<th class="${prov.has(c) ? "prov-col" : ""}">${c}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr>${cols.map((c) => `<td>${esc(Array.isArray(r[c]) ? r[c].join(";") : r[c] ?? "")}</td>`).join("")}</tr>`).join("")}</tbody></table>`;
}
function aboutRows() {
  return [
    { field: "dataset", value: SOURCE.label },
    { field: "source_commit", value: ds.meta.sourceCommit },
    ...Object.entries(ds.meta.sourceSha256).map(([k, v]) => ({ field: `source_sha256:${k}`, value: v })),
    { field: "weeks_in_sample", value: `${ds.meta.nWeeksSample} of ${ds.meta.nWeeksTotal}` },
    { field: "note", value: "Unverified parser output. no_outbreak_listed means the bulletin lists none; it is not evidence that no outbreak occurred." },
    { field: "generated", value: new Date().toISOString() },
  ];
}

// ---------------- About modal ----------------
function openAbout() {
  const m = $("#about");
  $("#about-body").innerHTML = `
    <p>This workspace runs on a static sample file. No backend is connected, and nothing you do here is saved or sent anywhere.</p>
    <dl>
      <dt>Data</dt><dd>${esc(SOURCE.label)}</dd>
      <dt>Built from</dt><dd class="mono">SilentStates outputs at commit ${esc(String(ds?.meta.sourceCommit || "").slice(0, 12))}</dd>
      <dt>Weeks</dt><dd>${ds ? `${ds.meta.nWeeksSample} of ${ds.meta.nWeeksTotal}` : "…"} weekly bulletins (development split)</dd>
      <dt>Records</dt><dd>${ds ? fmtInt(ds.meta.nRecords) : "…"} rows · ${ds ? fmtInt(ds.meta.nForms) : "…"} 7-1-7 drafts</dd>
      <dt>Page images</dt><dd>2 bulletins (2025 W49, 2026 W3)</dd>
    </dl>
    <p><b style="color:var(--text)">What the sample leaves out, on purpose.</b> The other ${ds ? ds.meta.nWeeksTotal - ds.meta.nWeeksSample : 82} weeks are reserved for evaluating the parser and are not shown, so they stay untouched.</p>
    <ul>
      <li>Field accuracy was scored once on 15 held-out rows outside this sample: 100.0% of 120 field decisions (Wilson 95% CI 96.9–100.0%), one annotator, labels drafted by AI from page screenshots and checked by hand. Treat every value here as parser output.</li>
      <li>Dates are the bulletin's printed dates, normalised. They are not verified onset, detection or notification dates.</li>
      <li>“None listed” means the bulletin lists no outbreak for that place and week. It does not show that none occurred.</li>
    </ul>`;
  m.hidden = false;
  $(".modal-panel").focus();
}
function closeAbout() { $("#about").hidden = true; $("#dataset-btn").focus(); }
$("#dataset-btn").addEventListener("click", openAbout);
$("[data-open-about]").addEventListener("click", openAbout);
$$("[data-close-about]").forEach((b) => b.addEventListener("click", closeAbout));

boot();
