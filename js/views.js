import { esc, fmtInt, fmtDate, STATUS } from "./shared.js?v=cinema1\";

const ICON_YES = `<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M2.5 6.2 5 8.5l4.5-5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const ICON_NO = `<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 6h6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round"/></svg>`;

export function draftHTML(ds, f, r) {
  const miles = [
    ["Emergence", "Proxy: the bulletin's printed start date", f.emergenceProxy],
    ["Detection", "Not separable from the bulletin", f.detection],
    ["Notification", "Not separable from the bulletin", f.notification],
    ["Listed in bulletin", "The bulletin's printed reporting date", f.reportedBulletin]];
  return `<div class="draft-l">
      <span class="stamp">Machine pre-fill · human review required</span>
      <div><p class="eyebrow" style="margin:0 0 8px">${esc(f.jurisdiction)} · ${esc(r ? r.district : "")}</p><h3>${esc(f.disease)}</h3>
      ${r ? `<p class="muted" style="margin:8px 0 0;font-size:var(--t-sm)">${fmtInt(r.cases)} case${r.cases === 1 ? "" : "s"}, ${fmtInt(r.deaths)} death${r.deaths === 1 ? "" : "s"}, as printed. ${esc(STATUS[r.status])}.</p>` : ""}</div>
      <ol class="miles">${miles.map(([k, n, v]) => `<li class="mile ${v ? "filled" : "blank"}"><span class="pin" aria-hidden="true"></span><span class="mk">${k}<span class="mn">${n}</span></span><span class="mv">${v ? fmtDate(v) : "Left blank"}</span></li>`).join("")}</ol>
      <a class="link-arrow" href="${esc(f.pageAnchor)}" target="_blank" rel="noopener">Source: official PDF, page ${r ? r.page : ""} ↗</a>
    </div>
    <div class="draft-r">
      <p class="eyebrow" style="margin:0 0 4px">Early response actions · evidence from the bulletin text</p>
      ${f.actions.map((a, i) => {
        const yes = a.status === "evidenced_in_text";
        return `<div class="era ${yes ? "era-yes" : "era-no"}"><span class="era-i" aria-hidden="true">${yes ? ICON_YES : ICON_NO}</span><div>
          <div class="era-n">${i + 1}. ${esc(ds.meta.eraNames[a.id] || a.id)}</div>
          ${yes ? `<div class="era-s">“${esc(a.evidence)}”</div><div class="era-m">Matched by text rules. Date left blank for a reviewer.</div>` : `<div class="era-m">Not mentioned in the bulletin text. That says nothing about whether it happened.</div>`}
        </div></div>`;
      }).join("")}
    </div>`;
}

