// Shared helpers: formatting, flags vocabulary, tooltip, toast, nav, and the matrix renderer.

export const $ = (s, el = document) => el.querySelector(s);
export const $$ = (s, el = document) => Array.from(el.querySelectorAll(s));
export const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const fmtInt = (n) => (n == null ? "—" : Number(n).toLocaleString("en-IN"));
export const reduceMotion = () => window.matchMedia("(prefers-reduced-motion: reduce)").matches;

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export function fmtDate(iso) {
  if (!iso) return "—";
  const [y, m, d] = iso.split("-").map(Number);
  return `${d} ${MONTHS[m - 1]} ${y}`;
}
export function weekLabel(w) {
  if (!w) return "";
  const wk = w.weekFirst === w.weekLast ? `W${w.weekFirst}` : `W${w.weekFirst}–${w.weekLast}`;
  return `${w.year} ${wk}`;
}
export function coverLabel(w) {
  if (!w || !w.coverRange) return "cover dates not printed";
  const [a, b] = w.coverRange.split("/");
  return `${fmtDate(a)} – ${fmtDate(b)}`;
}

// Parser flag vocabulary. Wording follows a/PARSE_SPEC.md semantics; "review" = shown in the review queue.
export const FLAGS = {
  date_split_repaired: { label: "Date rejoined", review: false, text: "The printed date was split across lines (for example “13-01- 2026”) and was rejoined before normalising." },
  date_format_slash: { label: "Slash date", review: false, text: "The date was printed with slashes instead of hyphens and was normalised." },
  office_line_stripped: { label: "Footer removed", review: false, text: "An office or footer line inside the cell was removed before structuring." },
  uid_split_repaired: { label: "UID rejoined", review: false, text: "The unique ID was split across lines and was rejoined." },
  uid_missing_week_segment: { label: "UID without week", review: false, text: "The printed unique ID has no week segment, a known format in some states. The ID is kept as printed." },
  uid_unparsed: { label: "UID unparsed", review: true, text: "The unique ID could not be parsed into its parts." },
  cases_unparsed: { label: "Cases unparsed", review: true, text: "The cases cell could not be read as a number. It is left blank, not zero." },
  deaths_unparsed: { label: "Deaths unparsed", review: true, text: "The deaths cell could not be read as a number. It is left blank, not zero." },
  interval_negative: { label: "Reported before start", review: true, text: "The printed reporting date is earlier than the printed start date. Both dates are kept exactly as printed." },
  interval_gt_60d: { label: "Interval over 60 days", review: true, text: "More than 60 days separate the printed start and reporting dates. Worth checking against the page." },
  section_ambiguous: { label: "Section unclear", review: true, text: "No section heading was found above this row, so current-week versus late-reported is uncertain." },
  state_fuzzy_matched: { label: "State matched fuzzily", review: true, text: "The state name did not match exactly and was matched to the closest official name." },
  state_unresolved: { label: "State unresolved", review: true, text: "The state name could not be matched to an official jurisdiction." },
};
export const flagInfo = (f) => FLAGS[f] || { label: f.replace(/_/g, " "), review: true, text: "Parser flag." };

export function reviewReasons(rec, form) {
  const out = [];
  if (rec.quality === "flagged") out.push({ kind: "quality", label: "Flagged row" });
  for (const f of rec.flags) if (flagInfo(f).review) out.push({ kind: "flag", label: flagInfo(f).label, flag: f });
  if (form && form.humanReview) out.push({ kind: "form", label: "7-1-7 draft" });
  return out;
}

const SHORT = { "Andaman and Nicobar Islands": "Andaman & Nicobar", "Dadra and Nagar Haveli and Daman and Diu": "DNH & Daman Diu", "Jammu and Kashmir": "Jammu & Kashmir" };
export const shortJur = (j) => SHORT[j] || j;

export const STATUS = { control: "Under control", surveillance: "Under surveillance", other: "Other (as printed)" };
export const SECTION = { current_week: "Current week", late_reported: "Late reported" };

// tooltip
let tipEl;
export function tip(html, x, y) {
  if (!tipEl) { tipEl = document.createElement("div"); tipEl.className = "tip"; tipEl.setAttribute("role", "tooltip"); document.body.appendChild(tipEl); }
  if (html == null) { tipEl.classList.remove("show"); return; }
  tipEl.innerHTML = html;
  const r = tipEl.getBoundingClientRect();
  let left = x + 14, top = y + 14;
  if (left + r.width > innerWidth - 8) left = x - r.width - 14;
  if (top + r.height > innerHeight - 8) top = y - r.height - 14;
  tipEl.style.left = Math.max(8, left) + "px";
  tipEl.style.top = Math.max(8, top) + "px";
  tipEl.classList.add("show");
}

let toastEl, toastT;
export function toast(msg) {
  if (!toastEl) { toastEl = document.createElement("div"); toastEl.className = "toast"; toastEl.setAttribute("role", "status"); document.body.appendChild(toastEl); }
  toastEl.textContent = msg;
  toastEl.classList.add("show");
  clearTimeout(toastT);
  toastT = setTimeout(() => toastEl.classList.remove("show"), 2200);
}

export function initNav() {
  const nav = $(".nav");
  if (!nav) return;
  const onScroll = () => nav.classList.toggle("scrolled", scrollY > 4);
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();
  const t = $(".nav-toggle", nav);
  t?.addEventListener("click", () => {
    const open = nav.classList.toggle("open");
    t.setAttribute("aria-expanded", String(open));
  });
  $$(".nav-links a", nav).forEach((a) => a.addEventListener("click", () => { nav.classList.remove("open"); t?.setAttribute("aria-expanded", "false"); }));
}

// Clipboard API needs a secure context (https or localhost) and a focused document; it can reject in
// private windows, embedded frames or on plain-http LAN addresses. Fall back to a hidden textarea + execCommand.
export async function copyText(text) {
  if (navigator.clipboard?.writeText && window.isSecureContext) {
    try { await navigator.clipboard.writeText(text); return true; } catch { /* fall through */ }
  }
  return legacyCopy(text);
}
function legacyCopy(text) {
  const prev = document.activeElement;
  const ta = document.createElement("textarea");
  ta.value = text;
  ta.setAttribute("readonly", "");
  ta.setAttribute("aria-hidden", "true");
  Object.assign(ta.style, { position: "fixed", top: "0", left: "0", width: "1px", height: "1px", padding: "0", border: "0", opacity: "0", pointerEvents: "none", fontSize: "16px" });
  document.body.appendChild(ta);
  ta.focus({ preventScroll: true });
  ta.select();
  ta.setSelectionRange(0, text.length);
  let ok = false;
  try { ok = document.execCommand("copy"); } catch { ok = false; }
  ta.remove();
  prev?.focus?.({ preventScroll: true });
  return ok;
}

// ---------------- Matrix renderer (canvas) ----------------
// cell value -> fill. current_listed is shaded by how many outbreaks the bulletin lists for that jurisdiction.
const css = (v) => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
export function cellFill(c, inSample) {
  if (!inSample) return "out";
  if (!c) return css("--data-empty");
  if (c.cell === "late_only") return css("--data-late");
  if (c.cell === "no_outbreak_listed") return css("--data-none");
  const n = c.nCur;
  return css(n >= 10 ? "--seq-5" : n >= 5 ? "--seq-4" : n >= 3 ? "--seq-3" : n >= 2 ? "--seq-2" : "--seq-1");
}
export const CELL_TEXT = {
  current_listed: "Outbreaks listed this week",
  late_only: "Only late-reported outbreaks listed",
  no_outbreak_listed: "No outbreak listed in this bulletin",
};

let hatch;
function hatchPattern(ctx) {
  if (hatch) return hatch;
  const c = document.createElement("canvas"); c.width = c.height = 6;
  const x = c.getContext("2d");
  x.strokeStyle = "rgba(236,240,248,0.12)"; x.lineWidth = 1;
  x.beginPath(); x.moveTo(0, 6); x.lineTo(6, 0); x.stroke();
  hatch = ctx.createPattern(c, "repeat");
  return hatch;
}

/**
 * Draw the jurisdiction x week grid.
 * opts: { cols: weeks[], rows: jurisdictions[], cells: Map, cw, ch, gap, upto (column count to draw), highlight: {row, col}, dim: fn(row,col)->bool }
 */
export function drawMatrix(canvas, o) {
  const dpr = Math.min(2, window.devicePixelRatio || 1);
  const W = o.cols.length * (o.cw + o.gap), H = o.rows.length * (o.ch + o.gap);
  if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    canvas.style.width = W + "px"; canvas.style.height = H + "px";
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, W, H);
  const upto = o.upto ?? o.cols.length;
  const pat = hatchPattern(ctx);
  for (let ci = 0; ci < upto; ci++) {
    const w = o.cols[ci];
    for (let ri = 0; ri < o.rows.length; ri++) {
      const c = o.cells.get(w.key + "|" + o.rows[ri]);
      const f = cellFill(c, w.inSample);
      const x = ci * (o.cw + o.gap), y = ri * (o.ch + o.gap);
      ctx.globalAlpha = o.dim && o.dim(ri, ci, c, w) ? 0.18 : 1;
      if (f === "out") { ctx.fillStyle = "#0d121c"; ctx.fillRect(x, y, o.cw, o.ch); ctx.fillStyle = pat; ctx.fillRect(x, y, o.cw, o.ch); }
      else { ctx.fillStyle = f; ctx.fillRect(x, y, o.cw, o.ch); }
    }
  }
  ctx.globalAlpha = 1;
  if (o.highlight) {
    const { row, col } = o.highlight, x = col * (o.cw + o.gap), y = row * (o.ch + o.gap);
    if (o.crosshair) {
      ctx.fillStyle = "rgba(59,158,255,0.12)";
      ctx.fillRect(0, y - 0.5, W, o.ch + 1); ctx.fillRect(x - 0.5, 0, o.cw + 1, H);
    }
    ctx.lineWidth = 2; ctx.strokeStyle = "#07090e"; ctx.strokeRect(x - 1, y - 1, o.cw + 2, o.ch + 2);
    ctx.lineWidth = 1.6; ctx.strokeStyle = "#f5a623"; ctx.strokeRect(x - 2.25, y - 2.25, o.cw + 4.5, o.ch + 4.5);
  }
  return { W, H };
}

export function hitMatrix(o, x, y) {
  const col = Math.floor(x / (o.cw + o.gap)), row = Math.floor(y / (o.ch + o.gap));
  if (col < 0 || row < 0 || col >= o.cols.length || row >= o.rows.length) return null;
  return { row, col };
}

export const BRAND_SVG = `<svg class="brand-mark" viewBox="0 0 24 24" aria-hidden="true"><rect x="1" y="1" width="22" height="22" rx="5" fill="none" stroke="currentColor" stroke-opacity=".35"/><rect x="5" y="6" width="3" height="3" rx=".6" fill="#338ced"/><rect x="10.5" y="6" width="3" height="3" rx=".6" fill="#338ced" fill-opacity=".55"/><rect x="16" y="6" width="3" height="3" rx=".6" fill="currentColor" fill-opacity=".18"/><rect x="5" y="10.5" width="3" height="3" rx=".6" fill="currentColor" fill-opacity=".18"/><rect x="10.5" y="10.5" width="3" height="3" rx=".6" fill="#e76624"/><rect x="16" y="10.5" width="3" height="3" rx=".6" fill="#338ced"/><rect x="5" y="15" width="14" height="3" rx="1" fill="#f5c451"/></svg>`;
