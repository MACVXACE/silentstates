// SilentStates Cinema 60fps Motion Engine:
// 1) 3-beat scroll-driven rotational 3D orbit (36 real pages -> cluster + narrative beat -> luminous matrix globe -> thesis).
// 2) Cursor-tracked glow spotlight on .glow-card elements (GPU-only CSS vars).
// 3) Count-up proof figures, animated K1/K3 comparison bars, GPU reveals, and 7-slide Presentation Rail.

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

// ---------------------------------------------------------------- hero 3-beat rotational story
const story = (() => {
  const el = $("#story"), pin = $("#story-pin"), scene = $("#scene"), ring = $("#ring");
  const cards = $$(".card3d", ring), shades = cards.map((c) => $(".shade", c)), n = cards.length;
  const S = { live: false, update: () => {}, mode: "static", matrixInStory: false, lensAlpha: 0 };
  window.__ssStory = S;
  let geo = null, spin = 0, last = performance.now(), raf = 0;
  let px = 0, py = 0, tx = 0, ty = 0, p = 0, pTarget = 0;
  let onScreen = true, ringVisible = true;
  const auto = () => onScreen && !reduce() && !root.classList.contains("low-power");
  const TILT = 25;

  function measure() {
    const W = scene.clientWidth, H = scene.clientHeight, t = TILT * Math.PI / 180;
    let cw, R;
    if (S.live) { cw = Math.max(72, Math.min(112, W * 0.07)); R = Math.min(W * 0.42, (H * 0.33) / Math.sin(t)); }
    else { cw = Math.max(42, Math.min(78, W * 0.095)); R = Math.min(W * 0.44, (H * 0.36) / Math.sin(t), 520); }
    ring.style.setProperty("--cw", cw + "px");
    geo = { W, H, cw, ch: cw * 980 / 1268, R, rc: S.live ? Math.min(185, H * 0.24) : Math.min(110, H * 0.3) };
  }

  function progress() {
    const r = el.getBoundingClientRect(), span = el.offsetHeight - pin.offsetHeight;
    return span > 0 ? c01(-r.top / span) : 1;
  }

  const GA = Math.PI * (3 - Math.sqrt(5));
  function render() {
    if (!geo) return;
    const { cw, ch, R, rc } = geo;
    const g = S.live ? ss(p, 0.10, 0.38) : 0;      // ring -> 3D cluster
    const k = S.live ? ss(p, 0.38, 0.56) : 0;      // cluster -> collapses into luminous globe
    const shouldShowRing = k < 0.995;

    if (shouldShowRing !== ringVisible) {
      ringVisible = shouldShowRing;
      ring.style.visibility = ringVisible ? "visible" : "hidden";
    }

    if (ringVisible) {
      const tilt = lerp(-TILT + ty * 3.5, -8, g), yaw = tx * 5.5 * (1 - g);
      ring.style.transform = `rotateX(${tilt.toFixed(2)}deg) rotateY(${yaw.toFixed(2)}deg)`;
      const cs = spin * 1.7;
      const pull = 1 - k * 0.92;
      const cardOpacity = (1 - ss(k, 0.32, 1)).toFixed(3);
      const depthDenom = Math.max(1, lerp(R, rc, g));
      for (let i = 0; i < n; i++) {
        let a = (i / n) * Math.PI * 2 + spin + (S.live ? p * 1.55 : 0);
        a = Math.atan2(Math.sin(a), Math.cos(a));
        const rx = R * Math.sin(a), rz = R * Math.cos(a);
        let rr = a * 180 / Math.PI - 90;
        if (Math.cos(rr * Math.PI / 180) < 0) rr += 180;
        const yv = 1 - 2 * (i + 0.5) / n, rad = Math.sqrt(1 - yv * yv), ph = i * GA + cs;
        const cx = rc * rad * Math.cos(ph), cy = rc * yv * 0.92, cz = rc * rad * Math.sin(ph);
        const jit = ((i * 37) % 9) - 4;
        const x = lerp(rx, cx, g) * pull, y = lerp(0, cy, g) * pull, z = lerp(rz, cz, g) * pull;
        const rot = lerp(rr, jit * 3, g);
        const sc = lerp(1, 0.9, g) * lerp(1, 0.25, k);
        cards[i].style.transform = `translate3d(${(x - cw / 2).toFixed(1)}px, ${(y - ch / 2).toFixed(1)}px, ${z.toFixed(1)}px) rotateY(${rot.toFixed(2)}deg) rotateZ(${(jit * g).toFixed(2)}deg) scale(${sc.toFixed(3)})`;
        cards[i].style.opacity = cardOpacity;
        const depth = (z / depthDenom + 1) * 0.5;
        shades[i].style.opacity = (0.64 * (1 - depth) * (1 - depth)).toFixed(3);
      }
    }

    if (!S.live) { S.lensAlpha = 1; return; }
    const aVal = ss(p, 0.03, 0.18);
    const bVal = ss(p, 0.18, 0.30) * (1 - ss(p, 0.42, 0.52)); // mid-scroll narrative beat
    const lVal = ss(p, 0.38, 0.56);
    const sVal = ss(p, 0.58, 0.76);
    const tVal = ss(p, 0.66, 0.82);
    S.lensAlpha = lVal;
    if (lVal > 0.02 && window.__ssLensKick) window.__ssLensKick();

    el.style.setProperty("--a", aVal.toFixed(3));
    el.style.setProperty("--b", bVal.toFixed(3));
    el.style.setProperty("--l", lVal.toFixed(3));
    el.style.setProperty("--s", sVal.toFixed(3));
    el.style.setProperty("--t", tVal.toFixed(3));
    el.style.setProperty("--px", tx.toFixed(3));
    el.style.setProperty("--py", ty.toFixed(3));
    el.classList.toggle("past-hero", p > 0.20);
    el.classList.toggle("statement-on", tVal > 0.02); // invisible statement must not swallow hero clicks
  }

  function frame(now) {
    raf = 0;
    const dt = Math.min(48, Math.max(4, now - last));
    last = now;
    if (S.live) {
      pTarget = progress();
      const kDamp = 1 - Math.exp(-dt * 0.015);
      p += (pTarget - p) * kDamp;
      if (Math.abs(pTarget - p) < 0.0004) p = pTarget;
    }
    if (auto() && ringVisible) spin += dt * 0.00009;
    const ptrDamp = 1 - Math.exp(-dt * 0.01);
    tx += (px - tx) * ptrDamp;
    ty += (py - ty) * ptrDamp;
    render();

    const stillMoving = (S.live && Math.abs(pTarget - p) >= 0.0004)
      || (Math.abs(px - tx) + Math.abs(py - ty) > 0.004)
      || (auto() && ringVisible);
    if (onScreen && stillMoving && document.visibilityState === "visible") {
      raf = requestAnimationFrame(frame);
    }
  }
  function kick() { if (!raf && document.visibilityState === "visible") { last = performance.now(); raf = requestAnimationFrame(frame); } }

  function mode() {
    const live = !reduce() && innerWidth >= 900 && innerHeight >= 600;
    if (live !== S.live) {
      S.live = live;
      el.classList.toggle("is-live", live);
      if (!live) {
        ["--a", "--b", "--l", "--s", "--t"].forEach((v) => el.style.removeProperty(v));
        el.classList.remove("past-hero", "statement-on");
        ringVisible = true;
        ring.style.visibility = "visible";
      }
    }
    S.mode = live ? "live" : reduce() ? "still" : "static";
    measure();
    if (S.live) { p = pTarget = progress(); }
    render();
    kick();
  }
  S.update = () => kick();

  addEventListener("scroll", () => { if (S.live && onScreen) kick(); }, { passive: true });
  addEventListener("resize", () => mode());
  mq("(prefers-reduced-motion: reduce)").addEventListener?.("change", mode);
  pin.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse" || !onScreen) return;
    const r = pin.getBoundingClientRect();
    px = ((e.clientX - r.left) / r.width - 0.5) * 2;
    py = ((e.clientY - r.top) / r.height - 0.5) * 2;
    kick();
  });
  pin.addEventListener("pointerleave", () => { px = 0; py = 0; kick(); });
  document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible" && onScreen) kick(); });
  new IntersectionObserver((es) => { onScreen = es[0].isIntersecting; if (onScreen) kick(); }).observe(pin);
  mode();
  return S;
})();

// ---------------------------------------------------------------- smooth tilt + cursor glow spotlight
function tilt(el) {
  if (el.dataset.tiltOn) return;
  el.dataset.tiltOn = "1";
  let rx = 0, ry = 0, trx = 0, try_ = 0, raf = 0;
  const max = +(el.dataset.tilt || 2.6);
  const loop = () => {
    rx += (trx - rx) * 0.16;
    ry += (try_ - ry) * 0.16;
    el.style.setProperty("--rx", rx.toFixed(2) + "deg");
    el.style.setProperty("--ry", ry.toFixed(2) + "deg");
    if (Math.abs(trx - rx) + Math.abs(try_ - ry) > 0.02) raf = requestAnimationFrame(loop);
    else { rx = trx; ry = try_; el.style.setProperty("--rx", rx.toFixed(2) + "deg"); el.style.setProperty("--ry", ry.toFixed(2) + "deg"); raf = 0; }
  };
  el.addEventListener("pointermove", (e) => {
    if (e.pointerType !== "mouse" || reduce() || root.classList.contains("low-power")) return;
    const r = el.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height;
    try_ = (x - 0.5) * 2 * max;
    trx = -(y - 0.5) * 2 * max;
    if (!raf) raf = requestAnimationFrame(loop);
  });
  el.addEventListener("pointerleave", () => { trx = 0; try_ = 0; if (!raf) raf = requestAnimationFrame(loop); });
}
const bindGlow = () => {
  $$(".plate, .ev-page, .step-btn").forEach(tilt);
  $$(".glow-card").forEach((el) => {
    if (el.dataset.glowOn) return;
    el.dataset.glowOn = "1";
    el.addEventListener("pointermove", (e) => {
      if (e.pointerType !== "mouse") return;
      const r = el.getBoundingClientRect();
      el.style.setProperty("--gx", (e.clientX - r.left) + "px");
      el.style.setProperty("--gy", (e.clientY - r.top) + "px");
    });
  });
};
bindGlow();
new MutationObserver(bindGlow).observe($("#main"), { childList: true, subtree: true });

// ---------------------------------------------------------------- count-up numbers + animated proof bars
(() => {
  const nums = $$("[data-count]");
  if (!reduce() && "IntersectionObserver" in window) {
    const ioNum = new IntersectionObserver((es) => es.forEach((e) => {
      if (!e.isIntersecting) return;
      ioNum.unobserve(e.target);
      const el = e.target, target = +el.dataset.count, suffix = el.dataset.suffix || "";
      const start = performance.now(), dur = 900;
      const tick = (t) => {
        const k = Math.min(1, (t - start) / dur);
        const eased = 1 - Math.pow(1 - k, 3);
        el.textContent = Math.round(target * eased).toLocaleString("en-IN") + suffix;
        if (k < 1) requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }), { threshold: 0.35 });
    nums.forEach((n) => ioNum.observe(n));
  }

  const fills = $$("[data-fill]");
  const applyFill = (el) => { el.style.width = el.dataset.fill + "%"; };
  if (reduce() || !("IntersectionObserver" in window)) fills.forEach(applyFill);
  else {
    const ioBar = new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { applyFill(e.target); ioBar.unobserve(e.target); }
    }), { threshold: 0.2 });
    fills.forEach((f) => ioBar.observe(f));
  }
})();

// ---------------------------------------------------------------- reveals + nav progress + 7-Slide Rail
(() => {
  const targets = $$(".section .slide-meta, .section .big-h, .steps .step, .bigstage, .evidence, .dstage, .mx-head, .mstage, .defs .def, .review-card, .score-box, .limits article, .close-2 > *, .facts .fact");
  targets.forEach((t, i) => { t.classList.add("reveal"); t.style.setProperty("--d", ((i % 4) * 55) + "ms"); });
  if (reduce() || !("IntersectionObserver" in window)) {
    targets.forEach((t) => t.classList.add("in"));
  } else {
    const io = new IntersectionObserver((es) => es.forEach((e) => {
      if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); }
    }), { rootMargin: "0px 0px -4% 0px", threshold: 0.05 });
    targets.forEach((t) => io.observe(t));
  }

  const bar = document.createElement("div");
  bar.className = "scroll-line";
  bar.setAttribute("aria-hidden", "true");
  $(".nav").appendChild(bar);

  const navLinks = $$(".nav-links a[href^='#']");
  const navSecs = navLinks.map((a) => $(a.getAttribute("href"))).filter(Boolean);

  const slideEls = $$("[data-slide-index]");
  const dots = $$(".sr-dot");
  const countEl = $("#sr-count"), prevBtn = $("#sr-prev"), nextBtn = $("#sr-next");
  let activeIdx = 0;

  const goSlide = (idx) => {
    const clamped = Math.max(0, Math.min(slideEls.length - 1, idx));
    slideEls[clamped]?.scrollIntoView({ behavior: reduce() ? "auto" : "smooth", block: "start" });
  };
  dots.forEach((d, i) => d.addEventListener("click", () => goSlide(i)));
  prevBtn?.addEventListener("click", () => goSlide(activeIdx - 1));
  nextBtn?.addEventListener("click", () => goSlide(activeIdx + 1));

  let raf = 0;
  const upd = () => {
    raf = 0;
    const h = document.documentElement.scrollHeight - innerHeight;
    bar.style.transform = `scaleX(${h > 0 ? c01(scrollY / h).toFixed(4) : 0})`;

    let curNav = null;
    for (const s of navSecs) if (s.getBoundingClientRect().top < innerHeight * 0.36) curNav = s;
    navLinks.forEach((a) => a.classList.toggle("active", !!curNav && a.getAttribute("href") === "#" + curNav.id));

    let sIdx = 0;
    for (let i = 0; i < slideEls.length; i++) {
      if (slideEls[i].getBoundingClientRect().top <= innerHeight * 0.38) sIdx = i;
    }
    if (sIdx !== activeIdx || !countEl.dataset.init) {
      activeIdx = sIdx;
      countEl.dataset.init = "1";
      if (countEl) countEl.textContent = `${String(sIdx + 1).padStart(2, "0")} / ${String(slideEls.length).padStart(2, "0")}`;
      dots.forEach((d, i) => d.classList.toggle("active", i === sIdx));
      if (prevBtn) prevBtn.disabled = sIdx <= 0;
      if (nextBtn) nextBtn.disabled = sIdx >= slideEls.length - 1;
    }
  };
  addEventListener("scroll", () => { if (!raf) raf = requestAnimationFrame(upd); }, { passive: true });
  upd();
})();

export { story };
