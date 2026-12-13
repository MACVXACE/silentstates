// The glass lens in the hero holds the real sample matrix: 36 jurisdictions x 145 weekly bulletins, wrapped onto a
// sphere (weeks run around it, jurisdictions run pole to pole). Held-back weeks stay pale. Colours come from the same
// cellFill() the matrix uses, so the lens shows real data, not decoration. Drawn into a small canvas; it turns slowly
// only while visible and never under reduced motion.
import { cellFill } from "./shared.js";

const hex = (s) => {
  const m = s.trim().match(/^#?([0-9a-f]{6})$/i);
  if (!m) return [236, 236, 236];
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};

export function lens(ds) {
  const host = document.querySelector(".lens-cells");
  if (!host) return;
  const N = 220;
  const cv = document.createElement("canvas");
  cv.width = N; cv.height = N; cv.setAttribute("aria-hidden", "true");
  host.appendChild(cv);
  const ctx = cv.getContext("2d");
  const rows = ds.meta.jurisdictions, cols = ds.weeks, R = rows.length, C = cols.length;
  // colour table per cell
  const tab = new Array(R * C);
  for (let ci = 0; ci < C; ci++) {
    const w = cols[ci];
    for (let ri = 0; ri < R; ri++) {
      const f = cellFill(ds.cells.get(w.key + "|" + rows[ri]), w.inSample);
      tab[ri * C + ci] = f === "out" ? [238, 238, 236] : hex(f);
    }
  }
  const img = ctx.createImageData(N, N), d = img.data;
  const TILT = -0.32, ct = Math.cos(TILT), st = Math.sin(TILT);
  function draw(off) {
    for (let y = 0; y < N; y++) {
      const v = (y + 0.5) / N * 2 - 1;
      for (let x = 0; x < N; x++) {
        const u = (x + 0.5) / N * 2 - 1, r2 = u * u + v * v, o = (y * N + x) * 4;
        if (r2 > 1) { d[o + 3] = 0; continue; }
        const z = Math.sqrt(1 - r2);
        // tilt the sphere toward the viewer so the top cap shows
        const yy = v * ct - z * st, zz = v * st + z * ct;
        const lat = Math.asin(Math.max(-1, Math.min(1, yy))), lon = Math.atan2(u, zz) + off;
        let fc = ((lon / (Math.PI * 2)) % 1 + 1) % 1 * C, fr = (lat / Math.PI + 0.5) * R;
        const ci = Math.min(C - 1, fc | 0), ri = Math.min(R - 1, Math.max(0, fr | 0));
        const gx = fc - ci, gy = fr - ri;
        const gap = gx < 0.14 || gy < 0.12;
        const c = tab[ri * C + ci], lit = 0.62 + 0.38 * z;
        if (gap) { d[o] = d[o + 1] = d[o + 2] = 255; d[o + 3] = 120; continue; }
        d[o] = c[0] * lit + 255 * (1 - lit) * 0.4; d[o + 1] = c[1] * lit + 255 * (1 - lit) * 0.4; d[o + 2] = c[2] * lit + 255 * (1 - lit) * 0.4;
        d[o + 3] = 255 * (0.35 + 0.65 * z);
      }
    }
    ctx.putImageData(img, 0, 0);
  }
  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.classList.contains("low-power");
  let off = 0, last = 0, visible = false, raf = 0;
  draw(off);
  if (still) return;
  const story = document.getElementById("story");
  const shown = () => {
    if (!visible) return false;
    const l = story && story.classList.contains("is-live") ? parseFloat(getComputedStyle(story).getPropertyValue("--l")) || 0 : 1;
    return l > 0.02;
  };
  const tick = (t) => {
    raf = 0;
    if (!shown()) { setTimeout(() => { if (!raf) raf = requestAnimationFrame(tick); }, 250); return; }
    if (t - last > 40) { off += 0.012; draw(off); last = t; }
    raf = requestAnimationFrame(tick);
  };
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; if (visible && !raf) raf = requestAnimationFrame(tick); }).observe(host);
}
