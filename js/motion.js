// SilentStates motion layer. No libraries: CSS 3D transforms driven by one requestAnimationFrame loop.
// 1) Hero story: 72 cards showing the 40 real development-split bulletin pages orbit the headline on a tilted ring.
//    Pages stand radially (face along the radius), so pages at the sides face you and pages at the front and back
//    turn edge-on. On scroll the ring gathers into a cluster, the pages fall into a glass lens tinted with the
//    matrix colours, and the lens settles to the left of the statement.
// 2) Depth and pointer-driven tilt with a moving highlight on page plates and evidence pages.
// 3) Scroll-driven reveals, a scroll progress line and the active-section marker in the nav.
// Fallbacks: reduced motion, narrow or short screens and slow devices get a still ring and the lens in normal flow.

const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const c01 = (x) => Math.max(0, Math.min(1, x));
const ss = (p, a, b) => { const x = c01((p - a) / (b - a)); return x * x * (3 - 2 * x); };
const lerp = (a, b, t) => a + (b - a) * t;
const mq = (q) => window.matchMedia(q);
const reduce = () => mq("(prefers-reduced-motion: reduce)").matches;

const root = document.documentElement;
const lowPower = (navigator.hardwareConcurrency && navigator.hardwareConcurrency <= 2) || (navigator.deviceMemory && navigator.deviceMemory <= 2);
root.classList.toggle("low-power", !!lowPower);

// ---------------------------------------------------------------- hero story
const story = (() => {
  const el = $("#story"), pin = $("#story-pin"), scene = $("#scene"), ring = $("#ring");
  const cards = $$(".card3d", ring), shades = cards.map((c) => $(".shade", c)), n = cards.length;
  const S = { live: false, update: () => {}, mode: "static", matrixInStory: false };
  window.__ssStory = S;
  let geo = null, spin = 0, last = performance.now(), raf = 0, px = 0, py = 0, tx = 0, ty = 0, p = 0;
  let slowFrames = 0, frames = 0, onScreen = true;
  const auto = () => onScreen && !reduce() && !root.classList.contains("low-power");
  const TILT = 27;

  function measure() {
    const W = scene.clientWidth, H = scene.clientHeight, t = TILT * Math.PI / 180;
    let cw, R;
    if (S.live) { cw = Math.max(62, Math.min(96, W * 0.056)); R = Math.min(W * 0.4, (H * 0.31) / Math.sin(t)); }
    else { cw = Math.max(34, Math.min(70, W * 0.085)); R = Math.min(W * 0.44, (H * 0.36) / Math.sin(t), 560); }
    ring.style.setProperty("--cw", cw + "px");
    geo = { W, H, cw, ch: cw * 980 / 1268, R, rc: S.live ? Math.min(190, H * 0.24) : Math.min(110, H * 0.3) };
  }

  function frame(now) {
    raf = 0;
    const dt = Math.min(64, now - last); last = now;
    if (S.live && document.visibilityState === "visible") { frames++; if (dt > 34) slowFrames++; if (frames === 90 && slowFrames > 45) root.classList.add("low-power"); }
    if (S.live) p = progress();
    if (auto()) spin += dt * 0.00009;
    tx += (px - tx) * 0.06; ty += (py - ty) * 0.06;
    render();
    if (S.live || auto()) raf = requestAnimationFrame(frame);
  }
  function kick() { if (!raf) { last = performance.now(); raf = requestAnimationFrame(frame); } }

  const GA = Math.PI * (3 - Math.sqrt(5));
  function render() {
    if (!geo) return;
    const { cw, ch, R, rc } = geo;
    const g = S.live ? ss(p, 0.08, 0.34) : 0;      // ring -> cluster
    const k = S.live ? ss(p, 0.34, 0.5) : 0;       // cluster -> into the lens
    const tilt = lerp(-TILT + ty * 4, -6, g), yaw = tx * 6 * (1 - g);
    ring.style.transform = `rotateX(${tilt.toFixed(2)}deg) rotateY(${yaw.toFixed(2)}deg)`;
    const cs = spin * 1.8;
    for (let i = 0; i < n; i++) {
      let a = (i / n) * Math.PI * 2 + spin + (S.live ? p * 1.4 : 0);
      a = Math.atan2(Math.sin(a), Math.cos(a));
      const rx = R * Math.sin(a), rz = R * Math.cos(a);
      let rr = a * 180 / Math.PI - 90; if (Math.cos(rr * Math.PI / 180) < 0) rr += 180;
      const yv = 1 - 2 * (i + 0.5) / n, rad = Math.sqrt(1 - yv * yv), ph = i * GA + cs;
      const cx = rc * rad * Math.cos(ph), cy = rc * yv * 0.92, cz = rc * rad * Math.sin(ph);
      const jit = ((i * 37) % 9) - 4;
      const pull = 1 - k * 0.92;
      const x = lerp(rx, cx, g) * pull, y = lerp(0, cy, g) * pull, z = lerp(rz, cz, g) * pull;
      const rot = lerp(rr, jit * 3, g);
      const sc = lerp(1, 0.9, g) * lerp(1, 0.25, k);
      cards[i].style.transform = `translate3d(${(x - cw / 2).toFixed(1)}px, ${(y - ch / 2).toFixed(1)}px, ${z.toFixed(1)}px) rotateY(${rot.toFixed(2)}deg) rotateZ(${(jit * g).toFixed(2)}deg) scale(${sc.toFixed(3)})`;
      cards[i].style.opacity = (1 - ss(k, 0.35, 1)).toFixed(3);
      // atmospheric depth on white: far pages fade toward the page colour, near pages stay at full colour
      const depth = (z / Math.max(1, lerp(R, rc, g)) + 1) / 2;
      shades[i].style.opacity = (0.5 * (1 - depth) * (1 - depth)).toFixed(3);
    }
    if (!S.live) return;
    el.style.setProperty("--a", ss(p, 0.02, 0.14).toFixed(3));
    el.style.setProperty("--l", ss(p, 0.36, 0.52).toFixed(3));
    el.style.setProperty("--s", ss(p, 0.54, 0.7).toFixed(3));
    el.style.setProperty("--t", ss(p, 0.62, 0.76).toFixed(3));
    el.style.setProperty("--px", tx.toFixed(3)); el.style.setProperty("--py", ty.toFixed(3));
    el.classList.toggle("past-hero", p > 0.16);
  }

  function progress() {
    const r = el.getBoundingClientRect(), span = el.offsetHeight - pin.offsetHeight;
    return span > 0 ? c01(-r.top / span) : 1;
  }

  function mode() {
    const live = !reduce() && innerWidth >= 900 && innerHeight >= 600;
    if (live !== S.live) {
      S.live = live;
      el.classList.toggle("is-live", live);
      if (!live) { ["--a", "--l", "--s", "--t"].forEach((v) => el.style.removeProperty(v)); el.classList.remove("past-hero"); }
    }
    S.mode = live ? "live" : reduce() ? "still" : "static";
    measure(); if (S.live) p = progress(); render(); kick();
  }
  S.update = () => kick();

  addEventListener("scroll", () => { if (S.live) kick(); }, { passive: true });
  addEventListener("resize", () => mode());
  mq("(prefers-reduced-motion: reduce)").addEventListener?.("change", mode);
  pin.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse") return;
    const r = pin.getBoundingClientRect();
    px = ((e.clientX - r.left) / r.width - 0.5) * 2; py = ((e.clientY - r.top) / r.height - 0.5) * 2; kick();
  });
  pin.addEventListener("pointerleave", () => { px = 0; py = 0; kick(); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") kick(); });
  new IntersectionObserver((es) => { onScreen = es[0].isIntersecting; if (onScreen) kick(); }).observe(pin);
  mode();
  return S;
})();

// ---------------------------------------------------------------- tilt + light on page plates
function tilt(el) {
  if (el.dataset.tiltOn) return; el.dataset.tiltOn = "1";
  let rx = 0, ry = 0, trx = 0, try_ = 0, raf = 0, hx = 50, hy = 50;
  const max = +(el.dataset.tilt || 4);
  const loop = () => {
    rx += (trx - rx) * 0.12; ry += (try_ - ry) * 0.12;
    el.style.setProperty("--rx", rx.toFixed(2) + "deg"); el.style.setProperty("--ry", ry.toFixed(2) + "deg");
    el.style.setProperty("--hx", hx + "%"); el.style.setProperty("--hy", hy + "%");
    if (Math.abs(trx - rx) + Math.abs(try_ - ry) > 0.02) raf = requestAnimationFrame(loop); else raf = 0;
  };
  el.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse" || reduce() || root.classList.contains("low-power")) return;
    const r = el.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    try_ = (x - 0.5) * 2 * max; trx = -(y - 0.5) * 2 * max; hx = Math.round(x * 100); hy = Math.round(y * 100);
    el.classList.add("lit"); if (!raf) raf = requestAnimationFrame(loop);
  });
  el.addEventListener("pointerleave", () => { trx = 0; try_ = 0; el.classList.remove("lit"); if (!raf) raf = requestAnimationFrame(loop); });
}
const tiltScan = () => $$(".plate, .ev-page, .step-btn").forEach(tilt);
tiltScan();
new MutationObserver(tiltScan).observe($("#main"), { childList: true, subtree: true });

// ---------------------------------------------------------------- reveals, progress line, active nav
(() => {
  const targets = $$(".section .big-h, .section .sub-h, .steps .step, .bigstage, .evidence, .dstage, .mx-head, .mstage, .defs .def, .cols-2 > *, .limits article, .close-2 > *, .facts .fact, .section .caption");
  targets.forEach((t, i) => { t.classList.add("reveal"); t.style.setProperty("--d", ((i % 4) * 80) + "ms"); });
  if (reduce() || !("IntersectionObserver" in window)) targets.forEach((t) => t.classList.add("in"));
  else {
    const io = new IntersectionObserver((es) => es.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } }), { rootMargin: "0px 0px -6% 0px", threshold: 0.06 });
    targets.forEach((t) => io.observe(t));
  }
  const bar = document.createElement("div"); bar.className = "scroll-line"; bar.setAttribute("aria-hidden", "true");
  $(".nav").appendChild(bar);
  const links = $$(".nav-links a[href^='#']"), secs = links.map((a) => $(a.getAttribute("href"))).filter(Boolean);
  let raf = 0;
  const upd = () => {
    raf = 0;
    const h = document.documentElement.scrollHeight - innerHeight;
    bar.style.transform = `scaleX(${h > 0 ? c01(scrollY / h).toFixed(4) : 0})`;
    let cur = null;
    for (const s of secs) if (s.getBoundingClientRect().top < innerHeight * 0.35) cur = s;
    links.forEach((a) => a.classList.toggle("active", !!cur && a.getAttribute("href") === "#" + cur.id));
  };
  addEventListener("scroll", () => { if (!raf) raf = requestAnimationFrame(upd); }, { passive: true });
  upd();
})();

export { story };
