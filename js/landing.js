import { load, pageImage } from "./data.js?v=cinema3";
import { draftHTML } from "./views.js?v=cinema3";
import { lens } from "./lens.js?v=cinema3";
import { $, $$, esc, fmtInt, fmtDate, weekLabel, coverLabel, flagInfo, reviewReasons, STATUS, SECTION, tip, toast, initNav, copyText, drawMatrix, hitMatrix, CELL_TEXT, BRAND_SVG, reduceMotion } from "./shared.js?v=cinema3";

$$("[data-brand]").forEach((el) => (el.outerHTML = BRAND_SVG));
initNav();

// Copy buttons: label flips to "Copied" in place (plus a toast); on failure the text is selected for Ctrl/⌘+C.
function selectNode(el) {
  const r = document.createRange(); r.selectNodeContents(el);
  const s = getSelection(); s.removeAllRanges(); s.addRange(r);
}
async function copyFrom(src, btn, okMsg) {
  const ok = await copyText(src.textContent.trim());
  if (!ok) selectNode(src);
  toast(ok ? okMsg : "Couldn't copy automatically. Text is selected: press Ctrl+C or ⌘C.");
  if (!btn) return;
  btn.dataset.label ??= btn.innerHTML;
  btn.textContent = ok ? "Copied ✓" : "Selected";
  btn.classList.toggle("is-copied", ok);
  clearTimeout(btn._copyT);
  btn._copyT = setTimeout(() => { btn.innerHTML = btn.dataset.label; btn.classList.remove("is-copied"); }, 1600);
}
$$("[data-copy]").forEach((b) => b.addEventListener("click", (e) => {
  e.stopPropagation();
  const src = $("#" + b.dataset.copy);
  if (src) copyFrom(src, b, src.id === "cmd-schema" ? "Export columns copied" : "Copied to clipboard");
}));
$("#cmd-schema")?.addEventListener("click", () => copyFrom($("#cmd-schema"), $('[data-copy="cmd-schema"]'), "Export columns copied"));

// ---------------- PDF Scan Lightbox ----------------
const lb = $("#lightbox"), lbImg = $("#lb-img"), lbCap = $("#lb-cap"), lbClose = $("#lb-close"), lbScrim = $("#lb-scrim");
let lbOpener = null;
function openLightbox(src, caption, opener) {
  if (!lb || !src) return;
  lbOpener = opener || document.activeElement;
  lbImg.src = src; lbImg.alt = caption; lbCap.textContent = caption;
  lb.hidden = false; lbClose.focus();
}
function closeLightbox() {
  if (!lb || lb.hidden) return;
  lb.hidden = true; lbImg.src = ""; lbOpener?.focus?.();
}
lbClose?.addEventListener("click", closeLightbox);
lbScrim?.addEventListener("click", closeLightbox);
addEventListener("keydown", (e) => { if (e.key === "Escape" && lb && !lb.hidden) closeLightbox(); });

// ---------- Slide 02: interactive laser-scan walkthrough + 8s Auto-Tour ----------
const W = 1268, H = 980;
const BAND = { x: 36, y: 172, w: 1196, h: 388 };
const COLS = [
  ["uid", 36, 254], ["state", 254, 363], ["district", 363, 485], ["disease", 485, 614], ["cases", 614, 675],
  ["deaths", 675, 729], ["start", 729, 804], ["reported", 804, 872], ["status", 872, 980], ["comments", 980, 1232]];
const pct = (v, t) => (100 * v / t).toFixed(3) + "%";
const band = $("#paper-band");
Object.assign(band.style, { left: pct(BAND.x, W), top: pct(BAND.y, H), width: pct(BAND.w, W), height: pct(BAND.h, H) });
$("#paper-cols").innerHTML = COLS.map(([k, a, b]) => `<i data-col="${k}" style="left:${pct(a + 2, W)};top:${pct(BAND.y + 2, H)};width:${pct(b - a - 4, W)};height:${pct(BAND.h - 4, H)}"></i>`).join("");

const paperEl = $("#paper"), beamEl = $("#scan-beam");
const openWalkPaper = () => openLightbox("assets/pages/7706df3ded43-p3.jpg", "24052485791772688905.pdf · 2026 week 3 · page 3", paperEl);
paperEl?.addEventListener("click", openWalkPaper);
paperEl?.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openWalkPaper(); } });

function pulseScan() {
  if (!beamEl || reduceMotion()) return;
  beamEl.classList.remove("sweeping");
  void beamEl.offsetWidth;
  beamEl.classList.add("sweeping");
}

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

let pinnedCol = null;
function applyColHighlight(hoverCol) {
  const active = hoverCol || pinnedCol;
  $$("#paper-cols i").forEach((i) => i.classList.toggle("on", !!active && i.dataset.col === active));
  $$("#walk-rec .rf").forEach((b) => {
    b.classList.toggle("on", !!active && b.dataset.col === active);
    b.classList.toggle("pinned", !!pinnedCol && b.dataset.col === pinnedCol);
  });
}

function renderRec(step) {
  pinnedCol = null;
  applyColHighlight(null);
  const rec = $("#walk-rec");
  if (step === 1) {
    rec.innerHTML = `<div class="fadein"><div class="rec-head"><span class="rec-title">Source bulletin</span><span class="chip">PDF text layer</span></div>
      <div class="rec-anchor"><span>IDSP weekly bulletin</span><span class="mono">2026 · week 3</span><span>12–18 Jan 2026</span><span>17 pages</span></div>
      <p class="rec-note">Fingerprint <span class="mono">sha256 7706df3d…f813f2eb</span>. Every record extracted from this file carries it.</p></div>`;
  } else if (step === 2) {
    rec.innerHTML = `<div class="fadein"><div class="rec-head"><span class="rec-title">Row anchored</span><span class="chip"><span class="dot" style="color:var(--mark)"></span>UID found in column 1</span></div>
      <div class="rec-anchor"><span class="mono">${DEMO.uid}</span><span>state · district · year · week · serial</span></div>
      <p class="rec-note">The row band runs from this ID down to the next one, so wrapped comment text stays with its own outbreak.</p></div>`;
  } else {
    const cells = FIELDS.map(([k, label, v, p]) => `<button class="rf" data-col="${k}" type="button"><span class="rf-k">${label}</span><span class="rf-v">${esc(v)}</span>${p ? `<span class="rf-p">${esc(p)}</span>` : ""}</button>`).join("");
    const extra = step === 4
      ? `<div class="rec-flags"><div class="rec-flag"><span class="tag tag-flag">${flagInfo("date_split_repaired").label}</span><span>${esc(flagInfo("date_split_repaired").text)}</span></div>
         <div class="rec-flag"><span class="tag tag-ok">Clean</span><span>No blocking flag, so this row stays clean. Click any field above to pin its column highlight on the page scan.</span></div></div>`
      : `<p class="rec-note">Hover or click any field above to illuminate its exact printed column on the bulletin scan.</p>`;
    rec.innerHTML = `<div class="fadein"><div class="rec-head"><span class="rec-title">Record <span class="mono faint">${DEMO.id}</span></span><span class="chip">page 3 · current week</span></div><div class="rec-grid">${cells}</div>${extra}</div>`;
    $$(".rf", rec).forEach((b) => {
      b.addEventListener("mouseenter", () => applyColHighlight(b.dataset.col));
      b.addEventListener("mouseleave", () => applyColHighlight(null));
      b.addEventListener("focus", () => applyColHighlight(b.dataset.col));
      b.addEventListener("blur", () => applyColHighlight(null));
      b.addEventListener("click", () => {
        pinnedCol = pinnedCol === b.dataset.col ? null : b.dataset.col;
        applyColHighlight(null);
      });
    });
  }
}

const tabs = $$(".walk-steps [role=tab]");
const tourBtn = $("#tour-btn");
let tourTimer = 0;
function stopTour() {
  if (tourTimer) { clearInterval(tourTimer); tourTimer = 0; }
  if (tourBtn) { tourBtn.setAttribute("aria-pressed", "false"); tourBtn.textContent = "▶ Auto-play 8s trace"; }
}
function setStep(n, focus, sweep = true) {
  const stage = $("#walk-stage");
  stage.dataset.step = n;
  stage.setAttribute("aria-labelledby", "ws-" + n);
  tabs.forEach((t) => { const on = +t.dataset.step === n; t.setAttribute("aria-selected", on); t.tabIndex = on ? 0 : -1; if (on && focus) t.focus(); });
  renderRec(n);
  if (sweep && n > 1) pulseScan();
}
tourBtn?.addEventListener("click", () => {
  if (tourTimer) { stopTour(); return; }
  tourBtn.setAttribute("aria-pressed", "true");
  tourBtn.textContent = "■ Stop trace";
  let cur = 1;
  setStep(1, false, false);
  tourTimer = setInterval(() => {
    cur++;
    if (cur > 4) { stopTour(); return; }
    setStep(cur, false, true);
    if (cur === 3) setTimeout(() => { pinnedCol = "disease"; applyColHighlight(null); }, 450);
  }, 2000);
});
tabs.forEach((t) => {
  t.addEventListener("click", () => { stopTour(); setStep(+t.dataset.step); });
  t.addEventListener("keydown", (e) => {
    const i = tabs.indexOf(t);
    const k = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
    if (k) { e.preventDefault(); stopTour(); setStep(((i + k + 4) % 4) + 1, true); }
    if (e.key === "Home") { e.preventDefault(); stopTour(); setStep(1, true); }
    if (e.key === "End") { e.preventDefault(); stopTour(); setStep(4, true); }
  });
});
setStep(1, false, false);

$$("[data-go]").forEach((b) => b.addEventListener("click", () => {
  stopTour();
  setStep(+b.dataset.go);
  $("#walkstage").scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });
}));
$$("[data-jump]").forEach((b) => b.addEventListener("click", () => {
  $(b.dataset.jump)?.scrollIntoView({ behavior: reduceMotion() ? "auto" : "smooth", block: "start" });
}));

// ---------- data-driven sections ----------
const EV_IDS = ["6ca7e9f5d37ed650", "e42c3d855a49172d", "19148dc37a6ca07e", "8fdb5666d4db4000", "9111f258961d349d", "fc54ade4c76ee49f"];

// Each section renders independently: one failing section shows its own "unavailable" note and the
// others still render. A failed download shows a retry button; a slow one says it is still loading.
const SPIN = `<span class="spinner" aria-hidden="true"></span>`;
const SECTIONS = [
  [heroMatrix, "#hero-state", `${SPIN}Loading sample data…`, (m) => m],
  [evidence, "#ev-view", `<div class="ev-empty">Loading records…</div>`, (m) => `<div class="ev-empty">${m}</div>`],
  [draft, "#draft-demo", `<div class="ev-empty">Loading draft…</div>`, (m) => `<div class="ev-empty">${m}</div>`],
  [reviewStats, "#review-stats", `<li>Loading…</li>`, (m) => `<li>${m}</li>`],
  [lens, null, "", null],
];
let slowT;
function bootData() {
  for (const [, sel, loading] of SECTIONS) if (sel) $(sel).innerHTML = loading;
  $("#hero-state").hidden = false;
  clearTimeout(slowT);
  slowT = setTimeout(() => { $("#hero-state").innerHTML = `${SPIN}Still loading sample data. Slow connection?`; }, 4000);
  load().then((ds) => {
    clearTimeout(slowT);
    for (const [fn, sel, , fail] of SECTIONS) {
      try { fn(ds); } catch (err) {
        console.error(`landing: ${fn.name} failed`, err);
        if (sel) { $(sel).hidden = false; $(sel).innerHTML = fail("This section couldn't render."); }
      }
    }
  }, (e) => {
    clearTimeout(slowT);
    $("#hero-state").innerHTML = `<span>Couldn't load the sample data. ${esc(e.message)}.${location.protocol === "file:" ? " Serve this folder over HTTP (see “Run it offline”)." : ""}</span> <button type="button" class="btn btn-ghost btn-sm" id="data-retry">Try again</button>`;
    for (const [, sel, , fail] of SECTIONS.slice(1)) if (sel) $(sel).innerHTML = fail("Sample data unavailable.");
    $("#data-retry").addEventListener("click", bootData);
  });
}
bootData();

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
  canvas.setAttribute("aria-label", `Matrix of ${rows.length} states and union territories by ${cols.length} weekly bulletins. ${ds.meta.nWeeksSample} weeks are in this sample and ${cols.length - ds.meta.nWeeksSample} are held back for evaluation.`);
  const years = () => {
    let html = "", last = null;
    cols.forEach((w, i) => { if (w.year !== last) { html += `<span style="left:${i * (o.cw + o.gap)}px">${w.year}</span>`; last = w.year; } });
    $("#hm-years").innerHTML = html;
  };
  years();
  let hover = null, upto = cols.length;
  const draw = () => drawMatrix(canvas, { ...o, upto, highlight: hover });
  if (reduceMotion()) draw();
  else {
    upto = 0;
    const step = () => { upto = Math.min(cols.length, upto + 5); draw(); if (upto < cols.length) requestAnimationFrame(step); };
    const io = new IntersectionObserver((es) => { if (es[0].isIntersecting) { io.disconnect(); requestAnimationFrame(step); } });
    draw(); io.observe(canvas);
  }
  addEventListener("resize", () => { size(); years(); draw(); });
  canvas.addEventListener("mousemove", (e) => {
    const r = canvas.getBoundingClientRect();
    const h = hitMatrix(o, e.clientX - r.left, e.clientY - r.top);
    if (!h || h.col >= upto) { hover = null; tip(null); draw(); return; }
    hover = h; draw();
    const w = cols[h.col], j = rows[h.row], c = ds.cells.get(w.key + "|" + j);
    const body = !w.inSample ? `<div class="tip-row">Held back for evaluation</div>`
      : c ? `<div class="tip-row">${CELL_TEXT[c.cell]}</div><div class="tip-row">Current week <b>${c.nCur}</b></div><div class="tip-row">Late reported <b>${c.nLate}</b></div><div class="tip-row" style="margin-top:4px;color:#8cc8ff"><b>Click to open in workspace →</b></div>`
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
      <figure class="ev-page"><span class="ev-chip">${esc(r.disease)} · page ${r.page}</span>${img ? `<div class="ev-obj" role="button" tabindex="0" aria-label="Zoom source page ${r.page}" data-lb-src="${esc(img)}" data-lb-cap="${esc(w.file)} · ${esc(weekLabel(w))} · page ${r.page}"><span class="zoom-pill">Click to zoom</span><img src="${img}" alt="Page ${r.page} of the ${esc(weekLabel(w))} bulletin" width="1268" height="980"></div>` : ""}<figcaption class="plate-cap"><span class="plate-k">Source page · illuminated as published</span><span class="plate-v">${esc(w.file)} · p.${r.page}</span></figcaption></figure>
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
    const evObj = $("[data-lb-src]", $("#ev-view"));
    if (evObj) {
      const open = () => openLightbox(evObj.dataset.lbSrc, evObj.dataset.lbCap, evObj);
      evObj.addEventListener("click", open);
      evObj.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); open(); } });
    }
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
  const picker = $("#draft-picker"), host = $("#draft-demo");
  const primary = ds.formsById.get("e42c3d855a49172d");
  const others = ds.forms
    .filter((f) => f.id !== "e42c3d855a49172d")
    .sort((a, b) => {
      const evA = a.actions.filter((x) => x.status === "evidenced_in_text").length;
      const evB = b.actions.filter((x) => x.status === "evidenced_in_text").length;
      const rA = ds.recordsById.get(a.id), rB = ds.recordsById.get(b.id);
      return (evB + ((rB?.deaths || 0) > 0 ? 1 : 0)) - (evA + ((rA?.deaths || 0) > 0 ? 1 : 0));
    });
  const picks = [];
  if (primary) picks.push(primary);
  const seenDis = new Set(primary ? [primary.disease.toLowerCase()] : []);
  for (const f of others) {
    if (picks.length >= 4) break;
    const key = f.disease.toLowerCase();
    if (!seenDis.has(key)) { seenDis.add(key); picks.push(f); }
  }
  if (!picks.length) { host.innerHTML = `<div class="ev-empty">Draft not in sample.</div>`; return; }

  const showDraft = (id) => {
    const f = ds.formsById.get(id), r = ds.recordsById.get(id);
    $$(".draft-tab", picker).forEach((b) => b.setAttribute("aria-selected", String(b.dataset.fid === id)));
    host.innerHTML = draftHTML(ds, f, r);
    const left = $(".draft-l", host);
    if (left) {
      const ws = document.createElement("a");
      ws.className = "link-arrow";
      ws.href = `app.html#/drafts/${f.id}`;
      ws.textContent = "Inspect in workspace →";
      left.appendChild(ws);
    }
  };

  picker.innerHTML = picks.map((f, i) => {
    const r = ds.recordsById.get(f.id);
    const ev = f.actions.filter((a) => a.status === "evidenced_in_text").length;
    return `<button type="button" role="tab" class="draft-tab" data-fid="${f.id}" aria-selected="${i === 0}">${esc(f.disease)} · ${esc(r ? r.district : f.jurisdiction)} <em>${ev}/7 quoted</em></button>`;
  }).join("");
  $$(".draft-tab", picker).forEach((b) => b.addEventListener("click", () => showDraft(b.dataset.fid)));
  showDraft(picks[0].id);
}

function reviewStats(ds) {
  let needsLook = 0;
  const byFlag = new Map();
  for (const r of ds.records) {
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
