import { load, pageImage } from "./data.js";
import { draftHTML } from "./views.js";
import { lens } from "./lens.js";
import { $, $$, esc, fmtInt, fmtDate, weekLabel, coverLabel, flagInfo, reviewReasons, STATUS, SECTION, tip, toast, initNav, copyText, drawMatrix, hitMatrix, CELL_TEXT, BRAND_SVG, reduceMotion } from "./shared.js";

$$("[data-brand]").forEach((el) => (el.outerHTML = BRAND_SVG));
initNav();

// copy buttons
$$("[data-copy]").forEach((b) => b.addEventListener("click", async () => {
  const ok = await copyText($("#" + b.dataset.copy).textContent);
  toast(ok ? "Copied to clipboard" : "Copy failed. Select the text instead.");
}));

// ---------- walkthrough (static content, works before data loads) ----------
const W = 1268, H = 980;
const BAND = { x: 36, y: 172, w: 1196, h: 388 };
const COLS = [ // x ranges on the page image for the 10 printed columns
  ["uid", 36, 254], ["state", 254, 363], ["district", 363, 485], ["disease", 485, 614], ["cases", 614, 675],
  ["deaths", 675, 729], ["start", 729, 804], ["reported", 804, 872], ["status", 872, 980], ["comments", 980, 1232]];
const pct = (v, t) => (100 * v / t).toFixed(3) + "%";
const band = $("#paper-band");
Object.assign(band.style, { left: pct(BAND.x, W), top: pct(BAND.y, H), width: pct(BAND.w, W), height: pct(BAND.h, H) });
$("#paper-cols").innerHTML = COLS.map(([k, a, b]) => `<i data-col="${k}" style="left:${pct(a + 2, W)};top:${pct(BAND.y + 2, H)};width:${pct(b - a - 4, W)};height:${pct(BAND.h - 4, H)}"></i>`).join("");

// The demo record. Values are the committed parser output for row 6ca7e9f5d37ed650 (development split).
const DEMO = {
  id: "6ca7e9f5d37ed650", uid: "AP/PAP/2026/3/56", state: "Arunachal Pradesh", district: "Papum Pare", disease: "Measles",
  cases: 4, deaths: 0, dateStart: "2026-01-13", dateStartRaw: "13-01- 2026", dateReported: "2026-01-13", dateReportedRaw: "13-01- 2026",
  statusRaw: "Under Control", section: "current_week", flags: ["date_split_repaired"], quality: "clean", page: 3,
  pdfSha: "7706df3ded43b5971c3ccbb72ffb7f7e241c632c1547d27c9a6e4fd9f813f2eb",
};
const FIELDS = [
  ["uid", "Unique ID", DEMO.uid, null], ["state", "State / UT", DEMO.state, null], ["district", "District", DEMO.district, null],
  ["disease", "Disease", DEMO.disease, null], ["cases", "Cases", DEMO.cases, null], ["deaths", "Deaths", DEMO.deaths, null],
  ["start", "Start date", DEMO.dateStart, `printed “${DEMO.dateStartRaw}”`], ["reported", "Reported", DEMO.dateReported, `printed “${DEMO.dateReportedRaw}”`],
  ["status", "Status", DEMO.statusRaw, null], ["comments", "Action text", "Kept verbatim", "543 characters"]];

function renderRec(step) {
  const rec = $("#walk-rec");
  if (step === 1) {
    rec.innerHTML = `<div class="fadein"><div class="rec-head"><span class="rec-title">Source</span><span class="chip">PDF text layer</span></div>
      <div class="rec-anchor"><span>IDSP weekly bulletin</span><span class="mono">2026 · week 3</span><span>12–18 Jan 2026</span><span>17 pages</span></div>
      <p class="rec-note">Fingerprint <span class="mono">sha256 7706df3d…f813f2eb</span>. Every record from this file carries it.</p></div>`;
  } else if (step === 2) {
    rec.innerHTML = `<div class="fadein"><div class="rec-head"><span class="rec-title">Row anchored</span><span class="chip"><span class="dot" style="color:var(--mark)"></span>UID found in column 1</span></div>
      <div class="rec-anchor"><span class="mono">${DEMO.uid}</span><span>state · district · year · week · serial</span></div>
      <p class="rec-note">The row band runs from this ID down to the next one, so wrapped comment text stays with its own outbreak.</p></div>`;
  } else {
    const cells = FIELDS.map(([k, label, v, p]) => `<button class="rf" data-col="${k}" type="button"><span class="rf-k">${label}</span><span class="rf-v">${esc(typeof v === "string" && /^\d{4}-\d\d-\d\d$/.test(v) ? v : v)}</span>${p ? `<span class="rf-p">${esc(p)}</span>` : ""}</button>`).join("");
    const extra = step === 4
      ? `<div class="rec-flags"><div class="rec-flag"><span class="tag tag-flag">${flagInfo("date_split_repaired").label}</span><span>${esc(flagInfo("date_split_repaired").text)}</span></div>
         <div class="rec-flag"><span class="tag tag-ok">Clean</span><span>No blocking flag, so this row does not enter the review queue. It is not selected for a 7-1-7 draft: no deaths, and measles is not on the triage list.</span></div></div>`
      : `<p class="rec-note">Hover or focus a field to see where it was printed.</p>`;
    rec.innerHTML = `<div class="fadein"><div class="rec-head"><span class="rec-title">Record <span class="mono faint">${DEMO.id}</span></span><span class="chip">page 3 · current week</span></div><div class="rec-grid">${cells}</div>${extra}</div>`;
    $$(".rf", rec).forEach((b) => {
      const on = (v) => { $$(`#paper-cols i[data-col="${b.dataset.col}"]`).forEach((i) => i.classList.toggle("on", v)); b.classList.toggle("on", v); };
      b.addEventListener("mouseenter", () => on(true)); b.addEventListener("mouseleave", () => on(false));
      b.addEventListener("focus", () => on(true)); b.addEventListener("blur", () => on(false));
    });
  }
}

const tabs = $$(".walk-steps [role=tab]");
function setStep(n, focus) {
  const stage = $("#walk-stage");
  stage.dataset.step = n;
  stage.setAttribute("aria-labelledby", "ws-" + n);
  tabs.forEach((t) => { const on = +t.dataset.step === n; t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1; if (on && focus) t.focus(); });
  renderRec(n);
}
tabs.forEach((t) => {
  t.addEventListener("click", () => setStep(+t.dataset.step));
  t.addEventListener("keydown", (e) => {
    const i = tabs.indexOf(t);
    const k = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (k) { e.preventDefault(); setStep(((i + k + 4) % 4) + 1, true); }
    if (e.key === "Home") { e.preventDefault(); setStep(1, true); }
    if (e.key === "End") { e.preventDefault(); setStep(4, true); }
  });
});
setStep(1);
// step cards jump to the matching step of the walkthrough stage below
$$("[data-go]").forEach((b) => b.addEventListener("click", () => {
  setStep(+b.dataset.go);
  $("#walkstage").scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });
}));
$$("[data-jump]").forEach((b) => b.addEventListener("click", () => {
  $(b.dataset.jump).scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });
}));

// ---------- data-driven sections ----------
const EV_IDS = ["6ca7e9f5d37ed650", "e42c3d855a49172d", "19148dc37a6ca07e", "8fdb5666d4db4000", "9111f258961d349d", "fc54ade4c76ee49f"];

load().then((ds) => {
  heroMatrix(ds);
  evidence(ds);
  draft(ds);
  reviewStats(ds);
  lens(ds);
}).catch((e) => {
  $("#hero-state").innerHTML = `Couldn't load the sample data. ${esc(e.message)}. Serve this folder over HTTP (see “Run it yourself”), since browsers block data files opened directly from disk.`;
  $("#ev-view").innerHTML = `<div class="ev-empty">Sample data unavailable.</div>`;
  $("#draft-demo").innerHTML = `<div class="ev-empty">Sample data unavailable.</div>`;
  $("#review-stats").innerHTML = `<li>Sample data unavailable.</li>`;
});

function heroMatrix(ds) {
  const host = $("#hero-matrix"), canvas = $("#hero-canvas");
  const rows = ds.meta.jurisdictions, cols = ds.weeks;
  const o = { rows, cols, cells: ds.cells, gap: 1, cw: 6, ch: 7 };
  const size = () => {
    const avail = host.clientWidth;
    o.cw = Math.max(4, avail / cols.length - o.gap);
    o.ch = Math.max(6, Math.min(9, Math.round(o.cw + 1)));
  };
  size();
  $("#hero-state").hidden = true;
  canvas.setAttribute("aria-label", `Matrix of ${rows.length} states and union territories by ${cols.length} weekly bulletins. ${ds.meta.nWeeksSample} weeks are in this sample and ${cols.length - ds.meta.nWeeksSample} are hidden for evaluation. Open the workspace for an accessible table.`);
  const years = () => {
    let html = "", last = null;
    cols.forEach((w, i) => { if (w.year !== last) { html += `<span style="left:${i * (o.cw + o.gap)}px">${w.year}</span>`; last = w.year; } });
    $("#hm-years").innerHTML = html;
  };
  years();
  let hover = null;
  const S = window.__ssStory || { live: false };
  let upto = S.live && S.matrixInStory ? 0 : cols.length;
  const draw = () => drawMatrix(canvas, { ...o, upto, highlight: hover });
  window.__ssMatrix = { n: cols.length, setUpto: (n) => { n = Math.max(0, Math.min(cols.length, n)); if (n !== upto) { upto = n; draw(); } } };
  if (S.live && S.matrixInStory) { draw(); S.update && S.update(); }
  else if (reduceMotion()) draw();
  else {
    upto = 0;
    const step = () => { upto = Math.min(cols.length, upto + 3); draw(); if (upto < cols.length) requestAnimationFrame(step); };
    const io = new IntersectionObserver((es) => { if (es[0].isIntersecting) { io.disconnect(); requestAnimationFrame(step); } });
    draw(); io.observe(canvas);
  }
  addEventListener("resize", () => { size(); years(); draw(); });
  canvas.addEventListener("mousemove", (e) => {
    const r = canvas.getBoundingClientRect();
    const h = hitMatrix(o, e.clientX - r.left, e.clientY - r.top);
    if (!h) { hover = null; tip(null); draw(); return; }
    if (h.col >= upto) { hover = null; tip(null); draw(); return; }
    hover = h; draw();
    const w = cols[h.col], j = rows[h.row], c = ds.cells.get(w.key + "|" + j);
    const body = !w.inSample ? `<div class="tip-row">Held back for evaluation</div>`
      : c ? `<div class="tip-row">${CELL_TEXT[c.cell]}</div><div class="tip-row">Current week <b>${c.nCur}</b></div><div class="tip-row">Late reported <b>${c.nLate}</b></div>`
      : `<div class="tip-row">No cell</div>`;
    tip(`<div class="tip-title">${esc(j)}</div><div class="tip-row" style="margin-bottom:6px">${esc(weekLabel(w))} · ${esc(coverLabel(w))}</div>${body}`, e.clientX, e.clientY);
  });
  canvas.addEventListener("mouseleave", () => { hover = null; tip(null); draw(); });
  canvas.addEventListener("click", (e) => {
    const r = canvas.getBoundingClientRect();
    const h = hitMatrix(o, e.clientX - r.left, e.clientY - r.top);
    if (h && h.col < upto && cols[h.col].inSample) location.href = `app.html#/matrix?week=${cols[h.col].key}&j=${encodeURIComponent(rows[h.row])}`;
  });
}

function evidence(ds) {
  const recs = EV_IDS.map((id) => ds.recordsById.get(id)).filter(Boolean);
  const list = $("#ev-list");
  list.innerHTML = recs.map((r, i) => {
    const rs = reviewReasons(r, ds.formsById.get(r.id));
    return `<button class="ev-item" role="option" id="ev-${r.id}" aria-selected="${i === 0}" data-id="${r.id}" tabindex="${i === 0 ? 0 : -1}">
      <span class="t">${esc(r.disease)}</span>
      <span class="m"><span>${esc(r.district)}, ${esc(r.state)}</span></span>
      <span class="m"><span class="mono faint">p.${r.page}</span>${rs.length ? rs.slice(0, 2).map((x) => `<span class="tag ${x.kind === "form" ? "tag-review" : "tag-flag"}">${esc(x.label)}</span>`).join("") : `<span class="tag tag-ok">Clean</span>`}</span></button>`;
  }).join("");
  const items = $$(".ev-item", list);
  const show = (id, focus) => {
    items.forEach((b) => { const on = b.dataset.id === id; b.setAttribute("aria-selected", on); b.tabIndex = on ? 0 : -1; if (on && focus) b.focus(); });
    const r = ds.recordsById.get(id), w = ds.weeksByKey.get(r.week), img = pageImage(ds, r);
    const flags = r.flags.map((f) => `<div class="rec-flag"><span class="tag ${flagInfo(f).review ? "tag-flag" : ""}">${esc(flagInfo(f).label)}</span><span>${esc(flagInfo(f).text)}</span></div>`).join("");
    $("#ev-view").innerHTML = `
      <figure class="ev-page"><span class="ev-chip">${esc(r.disease)} · page ${r.page}</span>${img ? `<div class="ev-obj"><img src="${img}" alt="Page ${r.page} of the ${esc(weekLabel(w))} bulletin" width="1268" height="980"></div>` : ""}<figcaption class="plate-cap"><span class="plate-k">Source page · as published</span><span class="plate-v">${esc(w.file)} · p.${r.page}</span></figcaption></figure>
      <div class="ev-detail fadein">
        <div><p class="eyebrow" style="margin:0 0 8px">${esc(weekLabel(w))} · ${SECTION[r.section]}</p><h3>${esc(r.disease)} in ${esc(r.district)}</h3></div>
        <dl class="kv">
          <dt>UID</dt><dd class="mono">${esc(r.uid || r.uidRaw || "—")}</dd>
          <dt>Cases · deaths</dt><dd class="num">${fmtInt(r.cases)} · ${fmtInt(r.deaths)}</dd>
          <dt>Start</dt><dd>${fmtDate(r.dateStart)} <span class="faint mono">“${esc(r.dateStartRaw)}”</span></dd>
          <dt>Reported</dt><dd>${fmtDate(r.dateReported)} <span class="faint mono">“${esc(r.dateReportedRaw)}”</span></dd>
          <dt>Status</dt><dd>${esc(r.statusRaw)}</dd>
          <dt>Source</dt><dd><a href="${esc(r.pageAnchor)}" target="_blank" rel="noopener">Official PDF, page ${r.page} ↗</a></dd>
        </dl>
        <blockquote class="quote">${esc(r.action)}</blockquote>
        ${flags ? `<div class="rec-flags">${flags}</div>` : ""}
        <a class="link-arrow" href="app.html#/record/${r.id}">Open in workspace →</a>
      </div>`;
  };
  items.forEach((b, i) => {
    b.addEventListener("click", () => show(b.dataset.id));
    b.addEventListener("keydown", (e) => {
      const k = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
      if (k) { e.preventDefault(); show(items[(i + k + items.length) % items.length].dataset.id, true); }
    });
  });
  if (recs[0]) show(recs[0].id);
}

function draft(ds) {
  const f = ds.formsById.get("e42c3d855a49172d"), r = ds.recordsById.get("e42c3d855a49172d");
  if (!f) { $("#draft-demo").innerHTML = `<div class="ev-empty">Draft not in sample.</div>`; return; }
  $("#draft-demo").innerHTML = draftHTML(ds, f, r);
}

function reviewStats(ds) {
  let flagged = 0, needsLook = 0;
  const byFlag = new Map();
  for (const r of ds.records) {
    if (r.quality === "flagged") flagged++;
    const rs = reviewReasons(r, null);
    if (rs.length) needsLook++;
    for (const f of r.flags) byFlag.set(f, (byFlag.get(f) || 0) + 1);
  }
  const top = [...byFlag].filter(([f]) => flagInfo(f).review).sort((a, b) => b[1] - a[1]).slice(0, 3);
  $("#review-stats").innerHTML = `
    <li><span>Rows in this sample</span><b>${fmtInt(ds.records.length)}</b></li>
    <li><span>Rows with a review flag</span><b>${fmtInt(needsLook)}</b></li>
    ${top.map(([f, n]) => `<li><span>${esc(flagInfo(f).label)}</span><b>${fmtInt(n)}</b></li>`).join("")}
    <li><span>7-1-7 drafts awaiting review</span><b>${fmtInt(ds.forms.length)}</b></li>`;
  const q = (id, v) => { const el = document.getElementById(id); if (el) el.textContent = fmtInt(v); };
  q("q-rows", ds.records.length); q("q-flag", needsLook); q("q-drafts", ds.forms.length);
}
