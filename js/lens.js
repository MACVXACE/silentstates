// High-FPS glass lens holding the real sample matrix (36 jurisdictions x 145 weeks) wrapped onto a sphere.
// Uses a precomputed spherical LUT so animation frames do zero Math.sqrt / Math.asin / Math.atan2 and zero getComputedStyle().
import { cellFill } from "./shared.js";

const hex = (s) => {
  const m = s.trim().match(/^#?([0-9a-f]{6})$/i);
  if (!m) return [236, 234, 228];
  const n = parseInt(m[1], 16);
  return [(n >> 16) & 255, (n >> 8) & 255, n & 255];
};

export function lens(ds) {
  const host = document.querySelector(".lens-cells");
  if (!host) return;
  const N = 180;
  const cv = document.createElement("canvas");
  cv.width = N; cv.height = N; cv.setAttribute("aria-hidden", "true");
  host.appendChild(cv);
  const ctx = cv.getContext("2d");

  const rows = ds.meta.jurisdictions, cols = ds.weeks, R = rows.length, C = cols.length;
  const tabR = new Uint8Array(R * C), tabG = new Uint8Array(R * C), tabB = new Uint8Array(R * C);
  for (let ci = 0; ci < C; ci++) {
    const w = cols[ci];
    for (let ri = 0; ri < R; ri++) {
      const f = cellFill(ds.cells.get(w.key + "|" + rows[ri]), w.inSample);
      const rgb = f === "out" ? [236, 233, 226] : hex(f);
      const idx = ri * C + ci;
      tabR[idx] = rgb[0]; tabG[idx] = rgb[1]; tabB[idx] = rgb[2];
    }
  }

  // Precompute spherical projection LUT once for inside-circle pixels only
  const maxPix = N * N;
  const pixO = new Int32Array(maxPix);
  const baseLonC = new Float32Array(maxPix);
  const riBase = new Int32Array(maxPix);
  const rowGap = new Uint8Array(maxPix);
  const litArr = new Float32Array(maxPix);
  const alphaArr = new Uint8Array(maxPix);

  const TILT = -0.32, ct = Math.cos(TILT), st = Math.sin(TILT);
  let count = 0;
  for (let y = 0; y < N; y++) {
    const v = (y + 0.5) / N * 2 - 1;
    for (let x = 0; x < N; x++) {
      const u = (x + 0.5) / N * 2 - 1, r2 = u * u + v * v;
      if (r2 > 1) continue;
      const z = Math.sqrt(1 - r2);
      const yy = v * ct - z * st, zz = v * st + z * ct;
      const lat = Math.asin(Math.max(-1, Math.min(1, yy)));
      const lon = Math.atan2(u, zz);
      const fr = (lat / Math.PI + 0.5) * R;
      const ri = Math.min(R - 1, Math.max(0, fr | 0));
      pixO[count] = (y * N + x) * 4;
      baseLonC[count] = (((lon / (Math.PI * 2)) % 1 + 1) % 1) * C;
      riBase[count] = ri * C;
      rowGap[count] = (fr - ri) < 0.12 ? 1 : 0;
      litArr[count] = 0.62 + 0.38 * z;
      alphaArr[count] = (255 * (0.35 + 0.65 * z)) | 0;
      count++;
    }
  }

  const img = ctx.createImageData(N, N), d = img.data;
  function draw(offCols) {
    for (let k = 0; k < count; k++) {
      const o = pixO[k];
      let fc = baseLonC[k] + offCols;
      if (fc >= C) fc -= C;
      const ci = fc | 0;
      if (rowGap[k] || (fc - ci) < 0.14) {
        d[o] = 255; d[o + 1] = 255; d[o + 2] = 255; d[o + 3] = 115;
        continue;
      }
      const idx = riBase[k] + ci;
      const lit = litArr[k], lift = (1 - lit) * 102;
      d[o] = tabR[idx] * lit + lift;
      d[o + 1] = tabG[idx] * lit + lift;
      d[o + 2] = tabB[idx] * lit + lift;
      d[o + 3] = alphaArr[k];
    }
    ctx.putImageData(img, 0, 0);
  }

  const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches || document.documentElement.classList.contains("low-power");
  let offCols = 0, last = 0, visible = false, raf = 0;
  draw(0);
  if (still) return;

  const tick = (t) => {
    raf = 0;
    const S = window.__ssStory;
    const alpha = S && S.live ? (S.lensAlpha || 0) : 1;
    if (!visible || alpha <= 0.02 || document.visibilityState !== "visible") return;
    if (t - last >= 33) {
      offCols = (offCols + 0.22) % C;
      draw(offCols);
      last = t;
    }
    raf = requestAnimationFrame(tick);
  };
  const kick = () => { if (!raf && visible) raf = requestAnimationFrame(tick); };
  window.__ssLensKick = kick;
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") kick(); });
  new IntersectionObserver((es) => { visible = es[0].isIntersecting; if (visible) kick(); }).observe(host);
}
