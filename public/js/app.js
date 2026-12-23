/* =====================================================================
   NVPRO — ilova mantig'i
   ===================================================================== */
(() => {
"use strict";
const $ = (s, r = document) => r.querySelector(s);
const $$ = (s, r = document) => [...r.querySelectorAll(s)];
const TG = window.Telegram && window.Telegram.WebApp;
const IN_TG = !!(TG && TG.initData);
const raf2 = fn => requestAnimationFrame(() => requestAnimationFrame(fn));
const sleep = ms => new Promise(r => setTimeout(r, ms));

const S = {
  token: localStorage.getItem("nvtoken") || "",
  cfg: null, ov: null, rep: null, bmap: {}, branches: [],
  period: "today", repPeriod: "30d", brPeriod: "30d",
  txType: "", txBranch: "", txOffset: 0, brand: "",
  open: null, detail: null, hist: [], busy: false, page: 0, aiGreeted: false,
};
const PALETTE = ["#A78BFA", "#22D3EE", "#34D399", "#F5C26B", "#FB7185", "#FF8A5B", "#60A5FA", "#E879F9"];
const BRAND_EMOJI = { NVBurger: "🍔", NVPizza: "🍕", NVCoffee: "☕", NVSushi: "🍣", NVDoner: "🌯" };
// ------------------------------------------------------------------ til (uz / ru / en)
const LANGS = ["uz", "ru", "en"];
function detectLang() {
  const q = new URLSearchParams(location.search).get("lang");
  const tgl = TG && TG.initDataUnsafe && TG.initDataUnsafe.user && TG.initDataUnsafe.user.language_code;
  const cand = [q, localStorage.getItem("nvlang"), tgl, (navigator.language || "").slice(0, 2)];
  for (const c of cand) if (c && LANGS.includes(c.slice(0, 2))) return c.slice(0, 2);
  return "uz";
}
let LANG = detectLang();
const T = k => { const d = I18N[LANG]; return d[k] !== undefined ? d[k] : (I18N.uz[k] !== undefined ? I18N.uz[k] : k); };
const catName = c => (I18N[LANG].cats || {})[c] || c;
const SRC = new Proxy({}, { get: (_, k) => T("src_" + String(k)) });
const perLabel = p => T("p_" + p);

// ------------------------------------------------------------------ formatlash
const fmtNum = n => Math.round(n).toString().replace(/\B(?=(\d{3})+(?!\d))/g, " ");
function fmtMoney(n, short = true) {
  const s = n < 0 ? "−" : "", a = Math.abs(n);
  const dc = T("dec");
  if (short && a >= 1e9) return s + (a / 1e9).toFixed(2).replace(/\.?0+$/, "").replace(".", dc) + " " + T("u_b");
  if (short && a >= 1e6) return s + (a / 1e6).toFixed(a >= 1e8 ? 0 : 1).replace(/\.0$/, "").replace(".", dc) + " " + T("u_m");
  if (short && a >= 1e4) return s + Math.round(a / 1e3) + " " + T("u_k");
  return s + fmtNum(a);
}
const money = (n, short) => fmtMoney(n, short) + " " + T("cur");
function delta(d, inv = false) {
  if (d === null || d === undefined) return `<span class="chip">—</span>`;
  const up = d >= 0;
  return `<span class="chip ${up ? "up" : "down"} ${inv ? "inv" : ""}">${up ? "▲" : "▼"} ${Math.abs(d).toFixed(1).replace(".0", "")}%</span>`;
}
const deltaTxt = d => d === null || d === undefined ? "" : `<span class="${d >= 0 ? "up" : "down"}">${d >= 0 ? "▲" : "▼"} ${Math.abs(d).toFixed(1).replace(".0", "")}%</span>`;
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const dayLabel = (iso, long) => { const d = new Date(iso + "T00:00:00"); return long ? `${d.getDate()} ${T("months_full")[d.getMonth()]}, ${T("weekdays")[d.getDay()].toLowerCase()}` : `${d.getDate()} ${T("months")[d.getMonth()]}`; };

function countUp(el, to, fmt = v => money(v), dur = 1100) {
  if (!el) return;
  const from = el._v ?? 0;
  el._v = to;
  if (from === to) { el.textContent = fmt(to); return; }
  const t0 = performance.now();
  cancelAnimationFrame(el._raf);
  const tick = t => {
    const k = Math.min(1, (t - t0) / dur);
    const e = 1 - Math.pow(2, -10 * k);
    el.textContent = fmt(from + (to - from) * (k === 1 ? 1 : e));
    if (k < 1) el._raf = requestAnimationFrame(tick);
  };
  el._raf = requestAnimationFrame(tick);
}

function hap(kind = "light") {
  try {
    if (!IN_TG || !TG.HapticFeedback) { if (navigator.vibrate && kind !== "select") navigator.vibrate(kind === "heavy" ? 18 : 8); return; }
    if (kind === "select") TG.HapticFeedback.selectionChanged();
    else if (kind === "success" || kind === "error" || kind === "warning") TG.HapticFeedback.notificationOccurred(kind);
    else TG.HapticFeedback.impactOccurred(kind);
  } catch (e) {}
}

// ------------------------------------------------------------------ API
async function api(path, opts = {}) {
  const r = await fetch(path, {
    ...opts,
    headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token, "X-Lang": LANG, ...(opts.headers || {}) },
  });
  if (r.status === 401) { localStorage.removeItem("nvtoken"); S.token = ""; showLogin(); throw new Error("401"); }
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

// ------------------------------------------------------------------ toast
function toast({ icon = "✦", title, text = "", value = "", cls = "" }) {
  const t = document.createElement("div");
  t.className = "toast";
  t.innerHTML = `<div class="te">${icon}</div><div class="tt"><b>${title}</b><span>${text}</span></div><div class="tv ${cls}">${value}</div>`;
  const box = $("#toasts");
  box.prepend(t);
  while (box.children.length > 3) box.lastChild.remove();
  setTimeout(() => { t.classList.add("out"); setTimeout(() => t.remove(), 450); }, 3800);
}

// ------------------------------------------------------------------ swipe dvigateli
class Pager {
  constructor(viewport, track, { onChange, onProgress, pages } = {}) {
    Object.assign(this, { viewport, track, onChange, onProgress, index: 0, x: 0 });
    this.pages = pages || [...track.children];
    this.count = this.pages.length;
    this.width = viewport.clientWidth;
    this.drag = null;
    viewport.addEventListener("pointerdown", e => this.down(e));
    viewport.addEventListener("pointermove", e => this.move(e), { passive: false });
    viewport.addEventListener("pointerup", e => this.up(e));
    viewport.addEventListener("pointercancel", e => this.up(e, true));
    viewport.addEventListener("click", e => { if (this.justDragged) { e.stopPropagation(); e.preventDefault(); } }, true);
    window.addEventListener("resize", () => { this.width = viewport.clientWidth; this.render(-this.index * this.width, false); });
    this.render(0, false);
  }
  down(e) {
    if (e.button > 0 || e.target.closest("[data-noswipe],input,textarea,select")) return;
    if (this.viewport.id === "pager" && e.target.closest(".sheet,.modal")) return;
    this.drag = { sx: e.clientX, sy: e.clientY, t: performance.now(), lock: null, id: e.pointerId, base: -this.index * this.width, dx: 0 };
    this.justDragged = false;
  }
  move(e) {
    const d = this.drag;
    if (!d || e.pointerId !== d.id) return;
    const dx = e.clientX - d.sx, dy = e.clientY - d.sy;
    if (!d.lock) {
      if (Math.abs(dx) > 9 && Math.abs(dx) > Math.abs(dy) * 1.25) {
        d.lock = "x";
        try { this.viewport.setPointerCapture(e.pointerId); } catch (_) {}
        this.anim(false);
      } else if (Math.abs(dy) > 9) { d.lock = "y"; this.drag = null; return; }
    }
    if (d.lock === "x") {
      e.preventDefault();
      let off = dx;
      if ((this.index === 0 && dx > 0) || (this.index === this.count - 1 && dx < 0)) off = dx * 0.28;
      d.dx = dx;
      this.render(d.base + off);
    }
  }
  up(e, cancel) {
    const d = this.drag;
    this.drag = null;
    if (!d || d.lock !== "x") return;
    this.justDragged = true;
    setTimeout(() => (this.justDragged = false), 60);
    const v = d.dx / Math.max(1, performance.now() - d.t);
    let t = this.index;
    if (!cancel) {
      if (d.dx < -this.width * 0.2 || v < -0.45) t++;
      else if (d.dx > this.width * 0.2 || v > 0.45) t--;
    }
    this.go(Math.max(0, Math.min(this.count - 1, t)));
  }
  anim(on) {
    const tr = on ? "transform .62s cubic-bezier(.22,1,.36,1), opacity .62s cubic-bezier(.22,1,.36,1)" : "none";
    this.track.style.transition = tr;
    this.pages.forEach(p => (p.style.transition = tr));
  }
  render(x, fx = true) {
    this.x = x;
    this.track.style.transform = `translate3d(${x}px,0,0)`;
    const p = -x / (this.width || 1);
    if (this.viewport.id === "pager") {
      this.pages.forEach((pg, i) => {
        const dd = Math.min(1, Math.abs(i - p));
        pg.style.transform = `scale(${1 - dd * 0.07})`;
        pg.style.opacity = String(1 - dd * 0.45);
      });
    }
    this.onProgress && this.onProgress(p);
  }
  go(i, animate = true) {
    const changed = i !== this.index;
    this.index = i;
    this.anim(animate);
    this.render(-i * this.width);
    if (changed) { hap("select"); this.onChange && this.onChange(i); }
  }
}

// ------------------------------------------------------------------ segment boshqaruvi
function segPill(seg) {
  const on = $("button.on", seg), pill = $(".seg-pill", seg);
  if (!on || !pill) return;
  pill.style.width = on.offsetWidth + "px";
  pill.style.transform = `translateX(${on.offsetLeft}px)`;
}
function bindSeg(name, attr, cb) {
  const seg = $(`.seg[data-seg="${name}"]`);
  seg.addEventListener("click", e => {
    const b = e.target.closest("button");
    if (!b || b.classList.contains("on")) return;
    $$("button", seg).forEach(x => x.classList.toggle("on", x === b));
    segPill(seg);
    hap("select");
    cb(b.dataset[attr]);
  });
  return seg;
}

// ------------------------------------------------------------------ TIL, MAVZU, RANGLAR
function applyStatic() {
  document.documentElement.lang = LANG;
  $$("[data-i18n]").forEach(el => { const v = T(el.dataset.i18n); if (typeof v === "string") el.textContent = v; });
  $$("[data-i18n-ph]").forEach(el => (el.placeholder = T(el.dataset.i18nPh)));
  $$("[data-i18n-title]").forEach(el => (el.title = T(el.dataset.i18nTitle)));
  $$(".seg button[data-p]").forEach(b => (b.textContent = T("seg_" + b.dataset.p)));
  $$('.seg[data-seg="tx"] button').forEach(b => (b.textContent = b.dataset.t === "in" ? T("income") : b.dataset.t === "out" ? T("expense") : T("f_all")));
  const lc = $("#langCode"); if (lc) lc.textContent = I18N[LANG]._flag + " " + LANG.toUpperCase();
  renderLoginPrefs();
}
function setHello() {
  const now = new Date(), h = now.getHours();
  const td = $("#today"); if (!td) return;
  td.textContent = `${T("weekdays")[now.getDay()]}, ${now.getDate()} ${T("months_full")[now.getMonth()]}`;
  $(".hello .h-title").innerHTML = `${T(h < 5 ? "night" : h < 12 ? "morning" : h < 18 ? "day" : "evening")} <span class="wave">👋</span>`;
}
function setLang(l) {
  if (!LANGS.includes(l) || l === LANG) return;
  LANG = l; localStorage.setItem("nvlang", l);
  hap("select");
  applyStatic();
  if (!$("#app").classList.contains("hidden")) {
    setHello(); renderSugs();
    loadOverview().then(() => $$(".seg").forEach(segPill));
    if (S.rep) loadReports();
    if ($("#txList").children.length) loadTx(true);
    if (S.open) { S.aiSummaryFor = null; loadBranch(S.open); }
    setTimeout(() => { $$(".seg").forEach(segPill); dockPill(S.page); }, 60);
  }
}

// mavzu: light | dark | auto (vaqtga qarab)
let THEME_MODE = localStorage.getItem("nvtheme") || "auto";
const resolveTheme = m => m === "auto" ? ((new Date().getHours() >= 7 && new Date().getHours() < 19) ? "light" : "dark") : m;
function paintTheme(t) {
  document.documentElement.dataset.theme = t;
  const bg = t === "light" ? "#F2F3F9" : "#06070B";
  const meta = document.querySelector('meta[name="theme-color"]'); if (meta) meta.content = bg;
  if (IN_TG) { try { TG.setHeaderColor(bg); TG.setBackgroundColor(bg); TG.setBottomBarColor && TG.setBottomBarColor(bg); } catch (e) {} }
}
function setTheme(mode, originEl) {
  THEME_MODE = mode; localStorage.setItem("nvtheme", mode);
  const next = resolveTheme(mode);
  if (next === document.documentElement.dataset.theme) { renderPop(); renderLoginPrefs(); return; }
  hap("medium");
  const r = originEl ? originEl.getBoundingClientRect() : { left: innerWidth - 40, top: 30, width: 0, height: 0 };
  const x = r.left + r.width / 2, y = r.top + r.height / 2;
  const radius = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y));
  if (document.startViewTransition && !matchMedia("(prefers-reduced-motion: reduce)").matches) {
    const tr = document.startViewTransition(() => paintTheme(next));
    tr.ready.then(() => document.documentElement.animate(
      { clipPath: [`circle(0px at ${x}px ${y}px)`, `circle(${radius}px at ${x}px ${y}px)`] },
      { duration: 700, easing: "cubic-bezier(.22,1,.36,1)", pseudoElement: "::view-transition-new(root)" }));
    tr.finished.then(afterTheme);
  } else {
    document.documentElement.classList.add("theme-anim");
    paintTheme(next);
    setTimeout(() => { document.documentElement.classList.remove("theme-anim"); afterTheme(); }, 600);
  }
  renderPop(); renderLoginPrefs();
}
function afterTheme() { if (S.ov) { Charts.spark($("#hSpark"), S.ov.series.profit, accNow[0]); } }
setInterval(() => { if (THEME_MODE === "auto") { const t = resolveTheme("auto"); if (t !== document.documentElement.dataset.theme) setTheme("auto"); } }, 60000);

// har bir bo'limning o'z boy rangi — swipe paytida silliq aralashadi
const PAGE_ACC = [
  ["#8B5CF6", "#EC4899", "#22D3EE"],   // Asosiy — binafsha / pushti
  ["#F97316", "#FACC15", "#EF4444"],   // Filiallar — olov / oltin
  ["#10B981", "#06B6D4", "#84CC16"],   // Amallar — zumrad / feruza
  ["#3B82F6", "#A855F7", "#22D3EE"],   // AI — moviy / siyohrang
  ["#F43F5E", "#F59E0B", "#8B5CF6"],   // Hisobot — yoqut / qahrabo
];
let accNow = PAGE_ACC[0];
const hex2rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const mixHex = (a, b, f) => "#" + hex2rgb(a).map((v, i) => Math.round(v + (hex2rgb(b)[i] - v) * f).toString(16).padStart(2, "0")).join("");
function setAccent(p) {
  const i0 = Math.max(0, Math.min(PAGE_ACC.length - 1, Math.floor(p))), i1 = Math.min(PAGE_ACC.length - 1, i0 + 1);
  const f = Math.max(0, Math.min(1, p - i0));
  accNow = PAGE_ACC[i0].map((c, k) => mixHex(c, PAGE_ACC[i1][k], f));
  const st = document.documentElement.style;
  st.setProperty("--a1", accNow[0]); st.setProperty("--a2", accNow[1]); st.setProperty("--a3", accNow[2]);
}

// sozlamalar menyusi (til + mavzu)
let popEl = null, popKind = "";
function renderPop() {
  if (!popEl) return;
  const langs = LANGS.map(l => `<button class="opt ${l === LANG ? "on" : ""}" data-l="${l}"><i>${I18N[l]._flag}</i>${I18N[l]._name}</button>`).join("");
  const th = [["light", "☀️", T("th_light")], ["dark", "🌙", T("th_dark")], ["auto", "🌗", T("th_auto")]]
    .map(([m, ic, n]) => `<button class="opt ${m === THEME_MODE ? "on" : ""}" data-m="${m}"><i>${ic}</i>${n}</button>`).join("");
  popEl.innerHTML = (popKind === "lang"
    ? `<h5>🌐 ${T("lang")}</h5><div class="opts">${langs}</div><h5>${T("theme")}</h5><div class="opts">${th}</div>`
    : `<h5>${T("theme")} · <span style="text-transform:none;letter-spacing:0">🌗 ${T("th_auto")} — ${T("th_auto_t")}</span></h5><div class="opts">${th}</div><h5>🌐 ${T("lang")}</h5><div class="opts">${langs}</div>`);
  $$(".opt[data-l]", popEl).forEach(b => b.onclick = () => { setLang(b.dataset.l); renderPop(); });
  $$(".opt[data-m]", popEl).forEach(b => b.onclick = () => setTheme(b.dataset.m, b));
}
function togglePop(kind) {
  if (popEl) { const same = popKind === kind; closePop(); if (same) return; }
  popKind = kind;
  popEl = document.createElement("div"); popEl.className = "pop";
  document.body.appendChild(popEl); renderPop(); hap("light");
  setTimeout(() => document.addEventListener("pointerdown", outsidePop, true), 0);
}
function outsidePop(e) { if (popEl && !popEl.contains(e.target) && !e.target.closest("#btnLang,#btnTheme")) closePop(); }
function closePop() {
  document.removeEventListener("pointerdown", outsidePop, true);
  const el = popEl; popEl = null; if (!el) return;
  el.classList.add("out"); setTimeout(() => el.remove(), 200);
}
function renderLoginPrefs() {
  const box = $("#loginPrefs"); if (!box) return;
  box.innerHTML = LANGS.map(l => `<button data-l="${l}" class="${l === LANG ? "on" : ""}">${I18N[l]._flag} ${l.toUpperCase()}</button>`).join("") +
    `<button data-th="1">${document.documentElement.dataset.theme === "light" ? "🌙" : "☀️"}</button>`;
  $$("button[data-l]", box).forEach(b => b.onclick = () => setLang(b.dataset.l));
  $("button[data-th]", box).onclick = e => setTheme(document.documentElement.dataset.theme === "light" ? "dark" : "light", e.currentTarget);
}
function initPrefs() {
  $("#btnLang").addEventListener("click", () => togglePop("lang"));
  $("#btnTheme").addEventListener("click", e => {
    // qisqa bosish — kunduzgi/tungi almashadi; menyu uchun uzoq bosing yoki til tugmasidan foydalaning
    const next = document.documentElement.dataset.theme === "light" ? "dark" : "light";
    setTheme(next, e.currentTarget);
  });
  let lp;
  $("#btnTheme").addEventListener("pointerdown", () => { lp = setTimeout(() => togglePop("theme"), 480); });
  ["pointerup", "pointerleave", "pointercancel"].forEach(ev => $("#btnTheme").addEventListener(ev, () => clearTimeout(lp)));
  $("#btnTheme").addEventListener("contextmenu", e => { e.preventDefault(); togglePop("theme"); });
}

// ------------------------------------------------------------------ INTRO + AUTH
async function boot() {
  if (IN_TG) {
    try {
      TG.ready(); TG.expand();
      paintTheme(resolveTheme(THEME_MODE));
      TG.disableVerticalSwipes && TG.disableVerticalSwipes();
      TG.BackButton.onClick(onBack);
    } catch (e) {}
    document.documentElement.classList.add("tg");
  }
  const introMin = sleep(IN_TG ? 2300 : 2700);
  S.cfg = await fetch("/api/config").then(r => r.json()).catch(() => ({}));
  let ok = false, err = "";
  if (IN_TG) {
    try {
      const r = await fetch("/api/tg-auth", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ initData: TG.initData }) });
      const j = await r.json();
      if (j.token) { S.token = j.token; localStorage.setItem("nvtoken", j.token); ok = true; } else err = j.error;
    } catch (e) { err = "Server bilan aloqa yo'q"; }
  } else if (S.token) {
    ok = await fetch("/api/session", { headers: { Authorization: "Bearer " + S.token } }).then(r => r.json()).then(j => j.ok).catch(() => false);
  }
  let preload = null;
  if (ok) preload = api(`/api/overview?period=${S.period}`).catch(() => null);
  await introMin;
  $("#intro").classList.add("out");
  setTimeout(() => $("#intro").remove(), 900);
  if (ok) enterApp(await preload);
  else showLogin(err);
}

let pin = "";
function showLogin(err) {
  $("#app").classList.add("hidden");
  const L = $("#login");
  L.classList.remove("hidden");
  if (IN_TG) {
    $("#keypad").innerHTML = "";
    $("#pinDots").classList.add("hidden");
    $(".login-card p").innerHTML = `🔐 ${esc(err || T("no_access"))}<br><br><span class="muted sm">${T("tg_hint")}</span>`;
    return;
  }
  if (err) $("#pinErr").textContent = err;
}
function pinUpdate() { $$("#pinDots i").forEach((d, i) => d.classList.toggle("on", i < pin.length)); }
async function pinSubmit() {
  try {
    const r = await fetch("/api/login", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ pin }) });
    const j = await r.json();
    if (j.token) {
      S.token = j.token; localStorage.setItem("nvtoken", j.token);
      $("#pinDots").classList.add("ok"); hap("success");
      const ov = await api(`/api/overview?period=${S.period}`).catch(() => null);
      await sleep(380);
      $("#login").style.cssText = "transition:opacity .5s,transform .6s;opacity:0;transform:scale(1.06)";
      await sleep(420);
      $("#login").classList.add("hidden");
      enterApp(ov);
    } else {
      $("#pinErr").textContent = j.error || "Xato"; hap("error");
      const d = $("#pinDots"); d.classList.remove("shake"); void d.offsetWidth; d.classList.add("shake");
      pin = ""; setTimeout(pinUpdate, 300);
    }
  } catch (e) { $("#pinErr").textContent = "Server bilan aloqa yo'q"; pin = ""; pinUpdate(); }
}
$("#keypad").addEventListener("click", e => {
  const b = e.target.closest("button"); if (!b) return;
  hap("light");
  if (b.dataset.k === "del") pin = pin.slice(0, -1);
  else if (b.dataset.k === "bio") return;
  else if (pin.length < 6) pin += b.textContent;
  $("#pinErr").textContent = "";
  pinUpdate();
  if (pin.length === 6) setTimeout(pinSubmit, 120);
});
document.addEventListener("keydown", e => {
  if ($("#login").classList.contains("hidden")) return;
  if (/^\d$/.test(e.key) && pin.length < 6) { pin += e.key; pinUpdate(); if (pin.length === 6) setTimeout(pinSubmit, 120); }
  if (e.key === "Backspace") { pin = pin.slice(0, -1); pinUpdate(); }
});

// ------------------------------------------------------------------ ILOVA
let pager;
function enterApp(ov) {
  const app = $("#app");
  app.classList.remove("hidden");
  app.classList.add("enter");
  setTimeout(() => app.classList.remove("enter"), 1600);
  const now = new Date();
  setHello();

  const pages = $$(".page");
  pages[0].classList.add("active");
  pager = new Pager($("#pager"), $("#track"), {
    pages,
    onProgress: p => { dockPill(p); setAccent(p); },
    onChange: i => {
      S.page = i;
      pages.forEach((pg, k) => pg.classList.toggle("active", k === i));
      $$("#dock button").forEach((b, k) => b.classList.toggle("on", k === i));
      $("#fab").classList.toggle("hide", i === 3);
      if (IN_TG) i > 0 && !S.open ? TG.BackButton.show() : !S.open && TG.BackButton.hide();
      if (i === 3) onAiOpen();
      if (i === 4 && !S.rep) loadReports();
      if (i === 2 && !$("#txList").children.length) loadTx(true);
      if (i === 1) cover && cover.layout();
    },
  });
  $$("#dock button").forEach(b => b.addEventListener("click", () => pager.go(+b.dataset.i)));
  $$("[data-go]").forEach(b => b.addEventListener("click", () => pager.go(+b.dataset.go)));
  $("#brandHome").addEventListener("click", () => pager.go(0));
  $$(".seg").forEach(segPill);
  window.addEventListener("resize", debounce(() => { $$(".seg").forEach(segPill); dockPill(S.page); redrawCharts(); }, 200));

  bindSeg("home", "p", p => { S.period = p; loadOverview(); });
  bindSeg("rep", "p", p => { S.repPeriod = p; loadReports(); });
  bindSeg("tx", "t", t => { S.txType = t; loadTx(true); });
  bindSeg("br", "p", p => { S.brPeriod = p; loadBranch(S.open, true); });

  $("#btnRefresh").addEventListener("click", async e => {
    const b = e.currentTarget; b.classList.remove("spin"); void b.offsetWidth; b.classList.add("spin");
    hap("light");
    await loadOverview();
    if (S.page === 4) loadReports();
    if (S.page === 2) loadTx(true);
    toast({ icon: "✓", title: T("updated"), text: new Date().toTimeString().slice(0, 5) });
  });
  $("#fab").addEventListener("click", () => openAdd("in"));
  $("#btnAdd2").addEventListener("click", () => openAdd("in"));
  $("#txMore").addEventListener("click", () => loadTx(false));
  document.addEventListener("keydown", e => {
    if (e.target.closest("input,textarea") || S.open || !$("#addSheet").classList.contains("hidden")) return;
    if (e.key === "ArrowRight") pager.go(Math.min(4, pager.index + 1));
    if (e.key === "ArrowLeft") pager.go(Math.max(0, pager.index - 1));
  });

  initSheet(); initAdd(); initAi(); initVoice(); initPrefs();
  if (ov) applyOverview(ov); else loadOverview();
  connectLive();
  const m = location.hash.match(/branch=([\w-]+)/);
  if (m) setTimeout(() => openBranch(m[1]), 900);
  if (location.hash === "#call") setTimeout(() => { pager.go(3); openCall(false); }, 700);
}

function dockPill(p) {
  const btns = $$("#dock button");
  if (!btns.length) return;
  const i0 = Math.max(0, Math.min(btns.length - 1, Math.floor(p))), i1 = Math.min(btns.length - 1, i0 + 1);
  const f = Math.max(0, Math.min(1, p - i0));
  const x = btns[i0].offsetLeft + (btns[i1].offsetLeft - btns[i0].offsetLeft) * f;
  const stretch = 1 + Math.sin(f * Math.PI) * 0.25;
  $("#dockPill").style.transform = `translateX(${x - 7}px) scaleX(${stretch})`;
}

function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }

// ------------------------------------------------------------------ BOSHQARUV
async function loadOverview(light = false) {
  try { applyOverview(await api(`/api/overview?period=${S.period}`), light); } catch (e) { console.warn(e); }
}
function applyOverview(ov, light = false) {
  S.ov = ov;
  S.branches = ov.branches;
  ov.branches.forEach(b => (S.bmap[b.id] = b));
  renderHome(light);
  renderBranches(light);
  if (!light) fillTxChips();
}

function renderHome(light) {
  const { summary: s, series, ranking, insights, recent } = S.ov;
  $("#hPeriod").textContent = perLabel(s.period);
  const hp = $("#hProfit");
  countUp(hp, s.profit, v => money(v));
  hp.classList.toggle("neg", s.profit < 0);
  $("#hDelta").outerHTML = delta(s.delta.profit).replace('class="chip', 'id="hDelta" class="chip');
  countUp($("#hIn"), s.income, v => fmtMoney(v));
  countUp($("#hOut"), s.expense, v => fmtMoney(v));
  countUp($("#hMargin"), s.margin, v => v.toFixed(1).replace(".0", "") + "%");
  $("#hInD").innerHTML = deltaTxt(s.delta.income);
  $("#hOutD").innerHTML = deltaTxt(s.delta.expense).replace("up", "_u").replace("down", "up").replace("_u", "down");
  $("#hCount").textContent = s.count + " " + T("tx_n");
  if (!light) {
    Charts.spark($("#hSpark"), series.profit, getComputedStyle(document.documentElement).getPropertyValue("--a1").trim() || "#A78BFA");
    drawHomeChart();
    $("#insCount").textContent = insights.length ? insights.length + " " + T("n_signals") : "";
    $("#insights").innerHTML = insights.length ? insights.map((i, k) => `
      <div class="ins ${i.level}" data-q="${esc(i.title)} ${T("ask_why")}" style="animation:rise .7s ${k * 0.06}s both cubic-bezier(.22,1,.36,1)">
        <div class="ic">${i.icon}</div><h4>${esc(i.title)}</h4><p>${esc(i.text)}</p><span class="ask">${T("ask_ai")}</span></div>`).join("")
      : `<div class="ins good"><div class="ic">✅</div><h4>${T("all_ok")}</h4><p>${T("all_ok_t")}</p></div>`;
    $$("#insights .ins[data-q]").forEach(c => c.addEventListener("click", () => { pager.go(3); setTimeout(() => ask(c.dataset.q), 450); }));
  }
  const max = Math.max(1, ...ranking.map(r => Math.abs(r.profit)));
  $("#homeRank").innerHTML = ranking.slice(0, 5).map((r, i) => `
    <div class="rk" data-b="${r.id}" style="--bc:${r.color}">
      <span class="n">${String(i + 1).padStart(2, "0")}</span>
      <div class="av">${r.emoji}</div>
      <div class="nm"><b>${esc(r.name)}</b><div class="bar"><i style="width:${Math.max(3, (Math.abs(r.profit) / max) * 100)}%;animation-delay:${i * 0.08}s${r.profit < 0 ? ";background:var(--r)" : ""}"></i></div></div>
      <div class="val">${fmtMoney(r.profit)}<em>${deltaTxt(r.delta)}</em></div>
    </div>`).join("");
  $$("#homeRank .rk").forEach(r => r.addEventListener("click", () => openBranch(r.dataset.b)));
  if (!light) $("#feed").innerHTML = recent.map(t => txRow(t)).join("");
}
function drawHomeChart() {
  const sr = S.ov.series;
  Charts.area($("#homeChart"), {
    labels: sr.labels,
    series: [{ name: T("income"), values: sr.income, color: "#10B981" }, { name: T("expense"), values: sr.expense, color: "#F43F5E" }],
    fmt: v => money(v), labelFmt: (l, long) => dayLabel(l, long),
  });
}
function redrawCharts() {
  if (S.ov) { drawHomeChart(); }
  if (S.detail && S.open) drawBranchChart();
}

function txRow(t, isNew) {
  const b = S.bmap[t.branch_id] || { emoji: "•", short: t.branch_id };
  const icon = (S.cfg && S.cfg.icons && S.cfg.icons[t.category]) || "•";
  const tm = t.ts.slice(11, 16);
  return `<div class="tx ${isNew ? "new" : ""}" data-b="${t.branch_id}" style="--bc:${b.color || "#8B5CF6"}">
    <div class="ti">${b.emoji}<small>${icon}</small></div>
    <div class="tm"><b>${esc(catName(t.category))} · ${esc(b.short)}</b><span>${esc(t.note || "")}${t.note ? " · " : ""}${SRC[t.source] || t.source}</span></div>
    <div class="ta ${t.type}">${t.type === "in" ? "+" : "−"}${fmtMoney(t.amount)}<small>${tm}</small></div></div>`;
}

// ------------------------------------------------------------------ FILIALLAR
let cover;
class Coverflow {
  constructor(root, items, onOpen) {
    Object.assign(this, { root, items, onOpen, pos: 0 });
    root.innerHTML = items.map((b, i) => `
      <div class="cf" data-i="${i}" style="--bc:${b.color}">
        <span class="status st ${b.status}">${T("st_" + b.status)}</span>
        <div class="em">${b.emoji}</div>
        <h3>${esc(b.name)}</h3>
        <div class="ad">📍 ${esc(b.address)}</div>
        <div class="sp"></div>
        <div class="lbl2">${T("today_income")}</div>
        <div class="big">${money(b.today.income)}</div>
      </div>`).join("");
    this.cards = $$(".cf", root);
    this.cards.forEach((c, i) => raf2(() => Charts.spark($(".sp", c), items[i].spark, items[i].color)));
    this.dots = $("#coverDots");
    this.dots.innerHTML = items.map(() => "<i></i>").join("");
    root.onpointerdown = e => this.down(e);
    root.onpointermove = e => this.move(e);
    root.onpointerup = root.onpointercancel = e => this.up(e);
    this.layout(true);
  }
  layout(anim) {
    const tr = anim ? "transform .7s cubic-bezier(.22,1,.36,1), opacity .7s" : "none";
    this.cards.forEach((c, i) => {
      const o = i - this.pos, a = Math.abs(o);
      c.style.transition = tr;
      c.style.transform = `translateX(${o * 64}%) translateZ(${-a * 140}px) rotateY(${-Math.max(-1.4, Math.min(1.4, o)) * 30}deg) scale(${1 - Math.min(a, 3) * 0.06})`;
      c.style.zIndex = String(100 - Math.round(a * 10));
      c.style.opacity = a > 2.5 ? "0" : String(1 - a * 0.25);
      c.style.setProperty("--shine", `${-100 - o * 140}%`);
      c.style.pointerEvents = a > 2.5 ? "none" : "auto";
    });
    const r = Math.round(this.pos);
    $$("i", this.dots).forEach((d, i) => d.classList.toggle("on", i === r));
  }
  down(e) { this.d = { sx: e.clientX, sy: e.clientY, p: this.pos, t: performance.now(), lock: null, moved: 0 }; }
  move(e) {
    const d = this.d; if (!d) return;
    const dx = e.clientX - d.sx, dy = e.clientY - d.sy;
    if (!d.lock) { if (Math.abs(dx) > 6 && Math.abs(dx) > Math.abs(dy)) { d.lock = "x"; try { this.root.setPointerCapture(e.pointerId); } catch (_) {} } else if (Math.abs(dy) > 8) { this.d = null; return; } }
    if (d.lock !== "x") return;
    d.moved = dx;
    const w = this.cards[0].offsetWidth * 0.64;
    let p = d.p - dx / w;
    const n = this.items.length - 1;
    if (p < 0) p = p * 0.3; if (p > n) p = n + (p - n) * 0.3;
    const prev = Math.round(this.pos);
    this.pos = p;
    if (Math.round(p) !== prev) hap("select");
    this.layout(false);
  }
  up(e) {
    const d = this.d; this.d = null; if (!d) return;
    if (d.lock !== "x" || Math.abs(d.moved) < 6) {
      const c = e.target.closest(".cf"); if (!c) return;
      const i = +c.dataset.i;
      if (i === Math.round(this.pos)) { hap("medium"); this.onOpen(this.items[i].id); } else this.to(i);
      return;
    }
    const v = d.moved / Math.max(1, performance.now() - d.t);
    this.to(Math.round(this.pos - v * 1.6));
  }
  to(i) { this.pos = Math.max(0, Math.min(this.items.length - 1, i)); this.layout(true); }
}

function renderBranches(light) {
  const list = S.branches.filter(b => !S.brand || b.brand === S.brand);
  $("#brCount").textContent = S.branches.length;
  if (!light || !cover) {
    cover = new Coverflow($("#cover"), S.branches, openBranch);
    const brands = [...new Set(S.branches.map(b => b.brand))];
    $("#brandChips").innerHTML = `<button data-b="" class="${S.brand ? "" : "on"}">${T("all")}</button>` +
      brands.map(b => `<button data-b="${b}" class="${S.brand === b ? "on" : ""}">${BRAND_EMOJI[b] || "•"} ${b}</button>`).join("");
    $$("#brandChips button").forEach(btn => btn.addEventListener("click", () => {
      S.brand = btn.dataset.b; hap("select");
      $$("#brandChips button").forEach(x => x.classList.toggle("on", x === btn));
      renderBranches(false);
      const idx = S.branches.findIndex(b => !S.brand || b.brand === S.brand); cover.to(idx);
    }));
  } else {
    // jonli yangilash — faqat raqamlar
    cover.cards.forEach((c, i) => { $(".big", c).textContent = money(S.branches[i].today.income); });
  }
  $("#brGrid").innerHTML = list.map((b, i) => `
    <div class="bc" data-b="${b.id}" style="--bc:${b.color};${light ? "" : `animation:rise .7s ${i * 0.05}s both cubic-bezier(.22,1,.36,1)`}">
      <div class="row"><div class="av">${b.emoji}</div><div style="flex:1;min-width:0"><h4>${esc(b.name)}</h4><div class="sub">👤 ${esc(b.manager)} · ⭐ ${b.rating}</div></div>
        <span class="status ${b.status}">${T("st_" + b.status)}</span></div>
      <div class="nums">
        <div><span>${T("t_income")}</span><b class="up">${fmtMoney(b.today.income)}</b></div>
        <div><span>${T("t_profit")}</span><b>${fmtMoney(b.today.profit)}</b></div>
        <div><span>${T("m_margin")}</span><b>${b.month.margin}%</b></div>
      </div>
      <div class="sp"></div>
      <div class="tg"><div class="tlbl"><span>${T("target")}</span><span>${b.target_info.pct}% · ${T("forecast")} ${b.target_info.forecast_pct}%</span></div>
        <div class="tbar"><i style="width:${Math.min(100, b.target_info.pct)}%"></i></div></div>
    </div>`).join("");
  $$("#brGrid .bc").forEach((c, i) => { if (!light) raf2(() => Charts.spark($(".sp", c), list[i].spark, list[i].color)); else Charts.spark($(".sp", c), list[i].spark, list[i].color); c.addEventListener("click", () => openBranch(c.dataset.b)); });
}

// ------------------------------------------------------------------ FILIAL OYNASI
let inner;
function initSheet() {
  const sheet = $("#sheet"), body = $("#sheetBody"), hero = $("#sheetHero");
  $("#sheetClose").addEventListener("click", closeBranch);
  $(".sheet-scrim", sheet).addEventListener("click", closeBranch);
  // pastga tortib yopish
  let d = null;
  hero.addEventListener("pointerdown", e => { if (e.target.closest("button")) return; d = { y: e.clientY, t: performance.now() }; body.style.transition = "none"; hero.setPointerCapture(e.pointerId); });
  hero.addEventListener("pointermove", e => { if (!d) return; const dy = Math.max(0, e.clientY - d.y); d.dy = dy; body.style.transform = `translateY(${dy}px)`; $(".sheet-scrim", sheet).style.opacity = String(1 - dy / 600); });
  const end = () => {
    if (!d) return; const dy = d.dy || 0, v = dy / (performance.now() - d.t); d = null;
    body.style.transition = ""; $(".sheet-scrim", sheet).style.opacity = "";
    if (dy > 130 || v > 0.7) closeBranch(); else body.style.transform = "";
  };
  hero.addEventListener("pointerup", end); hero.addEventListener("pointercancel", end);

  const tabs = $$("#shTabs button");
  inner = new Pager($("#innerPager"), $("#innerTrack"), {
    onProgress: p => tabLine(p),
    onChange: i => { tabs.forEach((t, k) => t.classList.toggle("on", k === i)); fitInner(); if (i === 2) aiBranchSummary(); },
  });
  tabs.forEach((t, i) => t.addEventListener("click", () => inner.go(i)));
  $("#shAddIn").addEventListener("click", () => openAdd("in", S.open));
  $("#shAddOut").addEventListener("click", () => openAdd("out", S.open));
  $("#shAi").addEventListener("click", () => {
    const b = S.bmap[S.open]; closeBranch();
    pager.go(3); setTimeout(() => ask(T("q_deep")(b.name)), 500);
  });
}
function tabLine(p) {
  const tabs = $$("#shTabs button"); if (!tabs.length) return;
  const i0 = Math.max(0, Math.min(tabs.length - 1, Math.floor(p))), i1 = Math.min(tabs.length - 1, i0 + 1), f = Math.max(0, Math.min(1, p - i0));
  const x = tabs[i0].offsetLeft + (tabs[i1].offsetLeft - tabs[i0].offsetLeft) * f;
  const w = tabs[i0].offsetWidth + (tabs[i1].offsetWidth - tabs[i0].offsetWidth) * f;
  const ln = $("#shTabs .tab-line"); ln.style.width = w + "px"; ln.style.transform = `translateX(${x}px)`;
}
function fitInner() {
  const ip = $(`#ip${inner.index}`);
  if (ip) { $("#innerPager").style.transition = "height .45s cubic-bezier(.22,1,.36,1)"; $("#innerPager").style.height = ip.offsetHeight + "px"; }
}

function openBranch(id) {
  const b = S.bmap[id]; if (!b) return;
  S.open = id; S.detail = null; S.aiSummaryFor = null;
  const sheet = $("#sheet");
  sheet.style.setProperty("--bc", b.color);
  $("#shEmoji").textContent = b.emoji;
  $("#shBrand").textContent = b.brand + " · " + b.city;
  $("#shName").textContent = b.name;
  $("#shAddr").textContent = "📍 " + b.address;
  const st = T("s_" + b.status);
  $("#shBadges").innerHTML = [st, `⭐ ${b.rating}`, `👤 ${esc(b.manager)}`, `👥 ${b.staff} ${T("staff")}`, `🕒 ${b.hours}`].map(x => `<span>${x}</span>`).join("");
  $("#shKpis").innerHTML = [T("income"), T("expense"), T("net_profit"), T("margin")].map((l, i) => `<div class="kg ${["in", "out", "", ""][i]}"><span>${l}</span><b><span class="sk" style="display:block;height:20px;width:80%"></span></b><em></em></div>`).join("");
  $$(".ip").forEach(p => (p.innerHTML = `<div class="sk" style="height:200px;margin-bottom:12px"></div><div class="sk" style="height:120px"></div>`));
  sheet.classList.remove("hidden");
  $("#sheetBody").style.transform = "";
  $("#sheetScroll").scrollTop = 0;
  raf2(() => { sheet.classList.add("open"); segPill($('.seg[data-seg="br"]')); inner.width = $("#innerPager").clientWidth; inner.go(0, false); tabLine(0); });
  hap("medium");
  if (IN_TG) TG.BackButton.show();
  history.replaceState(null, "", "#branch=" + id);
  loadBranch(id);
}
function closeBranch() {
  const sheet = $("#sheet");
  if (sheet.classList.contains("hidden")) return;
  sheet.classList.remove("open");
  $("#sheetBody").style.transform = "";
  S.open = null;
  history.replaceState(null, "", location.pathname + location.search);
  if (IN_TG && S.page === 0) TG.BackButton.hide();
  setTimeout(() => { if (!S.open) sheet.classList.add("hidden"); }, 600);
}
async function loadBranch(id, keepTab) {
  if (!id) return;
  try {
    const d = await api(`/api/branch/${id}?period=${S.brPeriod}`);
    if (S.open !== id) return;
    S.detail = d; renderBranch(d, keepTab);
  } catch (e) { console.warn(e); }
}
function renderBranch(d, light) {
  const s = d.summary, b = d.branch;
  const k = $$("#shKpis .kg");
  const vals = [[s.income, s.delta.income, false], [s.expense, s.delta.expense, true], [s.profit, s.delta.profit, false]];
  vals.forEach(([v, dl, inv], i) => {
    const bEl = $("b", k[i]); if (bEl.querySelector(".sk")) { bEl.innerHTML = ""; bEl._v = 0; }
    countUp(bEl, v, x => fmtMoney(x)); $("em", k[i]).innerHTML = delta(dl, inv);
  });
  const mEl = $("b", k[3]); if (mEl.querySelector(".sk")) { mEl.innerHTML = ""; mEl._v = 0; }
  countUp(mEl, s.margin, x => x.toFixed(1).replace(".0", "") + "%"); $("em", k[3]).innerHTML = `<span class="chip">${s.count} ${T("tx_n")}</span>`;

  const tp = d.target;
  // 0 — Umumiy
  $("#ip0").innerHTML = `
    <div class="card"><div class="card-head"><h3>${T("dyn")} · ${esc(perLabel(s.period))}</h3><div class="legend"><i class="lg in"></i>${T("income")}<i class="lg out"></i>${T("expense")}</div></div><div class="chart" id="brChart"></div></div>
    <div class="card"><div class="card-head"><h3>${T("target")}</h3></div>
      <div class="ring-wrap"><div class="ring" id="brRing"></div>
        <div style="flex:1"><div class="muted sm">${T("plan")}</div><b style="font:800 17px Unbounded">${money(tp.target)}</b>
        <div class="muted sm" style="margin-top:8px">${T("done")}</div><b class="up">${money(tp.done)}</b>
        <div class="muted sm" style="margin-top:8px">${T("eom")}</div><b class="${tp.forecast_pct >= 100 ? "up" : tp.forecast_pct < 85 ? "down" : ""}">${money(tp.forecast)} · ${tp.forecast_pct}%</b></div></div></div>
    ${d.insights.length ? `<div class="card"><div class="card-head"><h3>${T("ai_signals")}</h3></div>${d.insights.map(i => `<div class="ins ${i.level}" style="flex:none;margin-bottom:8px;cursor:default"><div class="ic">${i.icon}</div><h4>${esc(i.title)}</h4><p>${esc(i.text)}</p></div>`).join("")}</div>` : ""}
    <div class="info-list">
      <div><span>${T("opened")}</span><b>${b.opened}</b></div><div><span>${T("seats")}</span><b>${b.seats} ${T("pcs")}</b></div>
      <div><span>${T("phone")}</span><b>${b.phone}</b></div><div><span>${T("hours")}</span><b>${b.hours}</b></div>
    </div>`;
  drawBranchChart();
  Charts.ring($("#brRing"), tp.pct, b.color, T("done_s"));

  // 1 — Kirim · Chiqim
  const totIn = d.income_cats.reduce((a, c) => a + c.amount, 0), totOut = d.expense_cats.reduce((a, c) => a + c.amount, 0);
  $("#ip1").innerHTML = `
    <div class="card"><div class="card-head"><h3>${T("inc_src2")}</h3><b class="up">${money(totIn)}</b></div><div class="donut-wrap"><div class="donut" id="bdIn"></div><div class="dleg" id="blIn"></div></div></div>
    <div class="card"><div class="card-head"><h3>${T("exp_struct2")}</h3><b class="down">${money(totOut)}</b></div><div class="donut-wrap"><div class="donut" id="bdOut"></div><div class="dleg" id="blOut"></div></div></div>`;
  donutWithLegend($("#bdIn"), $("#blIn"), d.income_cats, ["#34D399", "#22D3EE", "#A78BFA", "#F5C26B"]);
  donutWithLegend($("#bdOut"), $("#blOut"), d.expense_cats, ["#FB7185", "#FF8A5B", "#F5C26B", "#A78BFA", "#60A5FA", "#E879F9", "#22D3EE", "#34D399"]);

  // 2 — Tahlil
  const hmax = Math.max(1, ...d.hourly), wmax = Math.max(1, ...d.weekday);
  $("#ip2").innerHTML = `
    <div class="card"><div class="card-head"><h3>${T("ai_sum")}</h3><span class="muted sm" id="aiSumMeta"></span></div><div class="msg bot" id="aiSum" style="max-width:100%;animation:none"><span class="typing"><i></i><i></i><i></i></span></div></div>
    <div class="card"><div class="card-head"><h3>${T("by_hour")}</h3></div>
      <div class="hours">${d.hourly.map((v, i) => `<i style="height:${(v / hmax) * 100}%;animation-delay:${i * 0.02}s" title="${i}:00 — ${money(v)}"></i>`).join("")}</div>
      <div class="hours-l"><span>00</span><span>06</span><span>12</span><span>18</span><span>23</span></div></div>
    <div class="card"><div class="card-head"><h3>${T("by_wd")}</h3></div>
      <div class="bars">${[1, 2, 3, 4, 5, 6, 0].map(x => T("weekdays")[x]).map((w, i) => `
        <div class="bar-row" style="--bc:${b.color}"><div class="bl">${w}</div><div class="bt"><i style="width:${(d.weekday[i] / wmax) * 100}%;animation-delay:${i * 0.05}s"></i></div><div class="bvv">${fmtMoney(d.weekday[i])}</div></div>`).join("")}</div></div>`;
  if (S.aiSummaryFor === b.id + S.brPeriod && S.aiSummaryText) { $("#aiSum").innerHTML = md(S.aiSummaryText); }
  else if (inner.index === 2) aiBranchSummary();

  // 3 — Amallar
  $("#ip3").innerHTML = `<div class="card" style="padding:6px 14px">${d.recent.map(t => txRow(t)).join("") || `<p class="muted">${T("no_tx")}</p>`}</div>`;
  setTimeout(fitInner, 30);
  setTimeout(fitInner, 700);
}
function drawBranchChart() {
  const d = S.detail, el = $("#brChart"); if (!d || !el) return;
  Charts.area(el, { labels: d.series.labels, series: [{ name: T("income"), values: d.series.income, color: "#10B981" }, { name: T("expense"), values: d.series.expense, color: "#F43F5E" }], fmt: v => money(v), labelFmt: (l, long) => dayLabel(l, long) });
}
function donutWithLegend(dEl, lEl, items, colors) {
  const total = items.reduce((a, c) => a + c.amount, 0);
  Charts.donut(dEl, items, colors, `<div>${fmtMoney(total)}<small>${T("cur")}</small></div>`);
  lEl.innerHTML = items.slice(0, 8).map((c, i) => `<div><i style="background:${colors[i % colors.length]}"></i><span>${c.icon} ${esc(catName(c.name))}</span><b>${c.share}%</b></div>`).join("") || `<div class="muted">${T("no_data")}</div>`;
}
async function aiBranchSummary() {
  const d = S.detail; if (!d) return;
  const key = d.branch.id + S.brPeriod;
  if (S.aiSummaryFor === key) return;
  S.aiSummaryFor = key; S.aiSummaryText = "";
  const box = $("#aiSum"); if (!box) return;
  const t0 = performance.now();
  await streamAgent(T("q_sum")(d.branch.name, perLabel(d.summary.period)), [], {
    delta: (full) => { if (S.aiSummaryFor !== key) return; S.aiSummaryText = full; box.innerHTML = md(full) + '<span class="caret"></span>'; fitInner(); },
    done: (full, meta) => { if (S.aiSummaryFor !== key) return; box.innerHTML = md(full); $("#aiSumMeta").textContent = `✦ ${((performance.now() - t0) / 1000).toFixed(1)} s`; fitInner(); },
  });
}

// ------------------------------------------------------------------ AMALLAR
function fillTxChips() {
  $("#txBranchChips").innerHTML = `<button data-b="" class="${S.txBranch ? "" : "on"}">${T("all_branches")}</button>` +
    S.branches.map(b => `<button data-b="${b.id}" class="${S.txBranch === b.id ? "on" : ""}">${b.emoji} ${esc(b.short)}</button>`).join("");
  $$("#txBranchChips button").forEach(btn => btn.addEventListener("click", () => {
    S.txBranch = btn.dataset.b; hap("select");
    $$("#txBranchChips button").forEach(x => x.classList.toggle("on", x === btn));
    loadTx(true);
  }));
}
async function loadTx(reset) {
  if (reset) { S.txOffset = 0; $("#txList").innerHTML = Array(6).fill('<div class="sk" style="height:54px;margin:8px 0"></div>').join(""); }
  const q = new URLSearchParams({ limit: 50, offset: S.txOffset });
  if (S.txType) q.set("type", S.txType);
  if (S.txBranch) q.set("branch", S.txBranch);
  const rows = await api("/api/transactions?" + q).catch(() => []);
  if (reset) $("#txList").innerHTML = "";
  S.txOffset += rows.length;
  let html = "", lastDay = $("#txList").dataset.last || "";
  if (reset) lastDay = "";
  rows.forEach(t => {
    const day = t.ts.slice(0, 10);
    if (day !== lastDay) { html += `<div class="day-h">${dayLabel(day, true)}</div>`; lastDay = day; }
    html += txRow(t);
  });
  $("#txList").dataset.last = lastDay;
  $("#txList").insertAdjacentHTML("beforeend", html);
  $("#txMore").style.display = rows.length < 50 ? "none" : "";
}

// ------------------------------------------------------------------ HISOBOT
async function loadReports() {
  try { S.rep = await api(`/api/overview?period=${S.repPeriod}`); } catch (e) { return; }
  const r = S.rep;
  $("#btnCsv").href = `/api/export.csv?period=${S.repPeriod}&token=${encodeURIComponent(S.token)}`;
  const bcolor = id => (S.bmap[id] || {}).color;
  const brandColor = br => (S.branches.find(b => b.brand === br) || {}).color || "#A78BFA";
  $("#brandCards").innerHTML = r.brands.map((b, i) => `
    <div class="brc" style="--bc:${brandColor(b.brand)};animation:rise .6s ${i * 0.06}s both cubic-bezier(.22,1,.36,1)">
      <div class="bn">${BRAND_EMOJI[b.brand] || "•"} ${b.brand}</div>
      <div class="bv">${fmtMoney(b.income)}</div>
      <div class="bs">${T("profit_w")} <span class="${b.profit >= 0 ? "up" : "down"}">${fmtMoney(b.profit)}</span> · ${b.branches} ${T("branch_w")}</div></div>`).join("");
  const max = Math.max(1, ...r.ranking.map(x => Math.abs(x.profit)));
  $("#repBars").innerHTML = r.ranking.map((x, i) => `
    <div class="bar-row" style="--bc:${x.color};cursor:pointer" data-b="${x.id}"><div class="bl">${x.emoji} ${esc((S.bmap[x.id] || {}).short || x.name)}</div>
      <div class="bt"><i class="${x.profit < 0 ? "neg" : ""}" style="width:${Math.max(2, (Math.abs(x.profit) / max) * 100)}%;animation-delay:${i * 0.07}s"></i></div>
      <div class="bvv ${x.profit < 0 ? "down" : ""}">${fmtMoney(x.profit)}</div></div>`).join("");
  donutWithLegend($("#donutOut"), $("#legOut"), r.expense_cats, ["#FB7185", "#FF8A5B", "#F5C26B", "#A78BFA", "#60A5FA", "#E879F9", "#22D3EE", "#34D399"]);
  donutWithLegend($("#donutIn"), $("#legIn"), r.income_cats, ["#34D399", "#22D3EE", "#A78BFA", "#F5C26B"]);
  $("#repTable").innerHTML = `<thead><tr><th>${T("th_branch")}</th><th>${T("income")}</th><th>${T("expense")}</th><th>${T("net_profit")}</th><th>${T("margin")}</th><th>${T("th_change")}</th></tr></thead><tbody>` +
    r.ranking.map(x => `<tr data-b="${x.id}"><td>${x.emoji} ${esc(x.name)}</td><td class="up">${fmtMoney(x.income)}</td><td class="down">${fmtMoney(x.expense)}</td>
      <td class="${x.profit < 0 ? "down" : ""}">${fmtMoney(x.profit)}</td><td>${x.margin}%</td><td>${deltaTxt(x.delta)}</td></tr>`).join("") +
    `<tr style="background:rgba(167,139,250,.06)"><td><b>${T("total")}</b></td><td class="up">${fmtMoney(r.summary.income)}</td><td class="down">${fmtMoney(r.summary.expense)}</td><td>${fmtMoney(r.summary.profit)}</td><td>${r.summary.margin}%</td><td>${deltaTxt(r.summary.delta.income)}</td></tr></tbody>`;
  $$("#repBars [data-b], #repTable tr[data-b]").forEach(el => el.addEventListener("click", () => openBranch(el.dataset.b)));
}

// ------------------------------------------------------------------ QO'SHISH
const ADD = { type: "in", branch: null, cat: null };
function initAdd() {
  const m = $("#addSheet");
  $(".sheet-scrim", m).addEventListener("click", closeAdd);
  $$("#typeToggle button").forEach(b => b.addEventListener("click", () => { ADD.type = b.dataset.t; ADD.cat = null; hap("select"); renderAdd(); }));
  $("#addAmount").addEventListener("input", e => {
    const v = e.target.value.replace(/\D/g, "").slice(0, 12);
    e.target.value = v ? fmtNum(+v) : "";
  });
  $("#quickAmounts").innerHTML = [50000, 100000, 250000, 500000, 1000000, 5000000].map(v => `<button type="button" data-v="${v}">+${fmtMoney(v)}</button>`).join("");
  $$("#quickAmounts button").forEach(b => b.addEventListener("click", () => {
    const cur = +$("#addAmount").value.replace(/\D/g, "") || 0;
    $("#addAmount").value = fmtNum(cur + +b.dataset.v); hap("light");
  }));
  $("#addForm").addEventListener("submit", async e => {
    e.preventDefault();
    const amount = +$("#addAmount").value.replace(/\D/g, "");
    if (!ADD.branch) return toast({ icon: "⚠️", title: T("pick_branch") });
    if (!amount) { hap("error"); return toast({ icon: "⚠️", title: T("enter_amount") }); }
    const btn = $("#addSubmit"); btn.disabled = true; btn.textContent = T("saving");
    try {
      await api("/api/transactions", { method: "POST", body: JSON.stringify({ branch_id: ADD.branch, type: ADD.type, amount, category: ADD.cat || "", note: $("#addNote").value }) });
      hap("success"); closeAdd();
    } catch (err) { hap("error"); toast({ icon: "⚠️", title: T("err"), text: err.message }); }
    btn.disabled = false; btn.textContent = T("save");
  });
}
function renderAdd() {
  $$("#typeToggle button").forEach(b => b.classList.toggle("on", b.dataset.t === ADD.type));
  $("#typeToggle").classList.toggle("out", ADD.type === "out");
  $("#addBranches").innerHTML = S.branches.map(b => `<button type="button" data-b="${b.id}" class="${ADD.branch === b.id ? "on" : ""}">${b.emoji} ${esc(b.short)}</button>`).join("");
  $$("#addBranches button").forEach(x => x.addEventListener("click", () => { ADD.branch = x.dataset.b; hap("select"); renderAdd(); }));
  const cats = ADD.type === "in" ? S.cfg.income_cats : S.cfg.expense_cats;
  if (!ADD.cat) ADD.cat = cats[0];
  $("#addCats").innerHTML = cats.map(c => `<button type="button" data-c="${esc(c)}" class="${ADD.cat === c ? "on" : ""}">${S.cfg.icons[c] || "•"} ${esc(catName(c))}</button>`).join("");
  $$("#addCats button").forEach(x => x.addEventListener("click", () => { ADD.cat = x.dataset.c; hap("select"); renderAdd(); }));
  $("#addSubmit").textContent = ADD.type === "in" ? T("save_in") : T("save_out");
}
function openAdd(type = "in", branch) {
  ADD.type = type; ADD.cat = null; ADD.branch = branch || ADD.branch || (S.branches[0] || {}).id;
  $("#addAmount").value = ""; $("#addNote").value = "";
  renderAdd();
  const m = $("#addSheet"); m.classList.remove("hidden");
  raf2(() => m.classList.add("open"));
  setTimeout(() => !IN_TG && $("#addAmount").focus(), 450);
  hap("medium");
  if (IN_TG) TG.BackButton.show();
}
function closeAdd() {
  const m = $("#addSheet"); m.classList.remove("open");
  if (IN_TG && !S.open && S.page === 0) TG.BackButton.hide();
  setTimeout(() => m.classList.add("hidden"), 550);
}

// ------------------------------------------------------------------ AI AGENT
function renderSugs() {
  $("#sugs").innerHTML = T("sugs").map(s => `<button>${s}</button>`).join("");
  $$("#sugs button").forEach(b => b.addEventListener("click", () => ask(b.textContent.replace(/^\S+\s/, ""))));
}
function initAi() {
  renderSugs();
  const q = $("#q");
  q.addEventListener("input", () => { q.style.height = "auto"; q.style.height = Math.min(120, q.scrollHeight) + "px"; });
  q.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#composer").requestSubmit(); } });
  $("#composer").addEventListener("submit", e => { e.preventDefault(); const v = q.value.trim(); if (v) { q.value = ""; q.style.height = "auto"; $("#composer").classList.remove("has-text"); ask(v); } });
  q.addEventListener("input", () => $("#composer").classList.toggle("has-text", !!q.value.trim()));
  $("#aiClear").addEventListener("click", () => { $("#msgs").innerHTML = ""; S.hist = []; S.aiGreeted = false; onAiOpen(); hap("light"); });
}
function onAiOpen() {
  if (S.aiGreeted || !S.ov) return;
  S.aiGreeted = true;
  const s = S.ov.summary, top = S.ov.ranking[0], warn = S.ov.insights.find(i => i.level !== "good");
  const d = s.delta.income != null ? (s.delta.income >= 0 ? "▲" : "▼") + Math.abs(s.delta.income) + "%" : "";
  const text = T("greet")({ label: perLabel(s.period), inc: money(s.income), pro: money(s.profit), d }, `${top.emoji} **${top.name}**`,
    warn ? `${warn.icon} ${T("attention")}: ${warn.title}.` : "");
  addMsg("bot", md(text), `<span class="fast">${T("active")}</span>`);
}
function addMsg(who, html, meta) {
  const m = document.createElement("div");
  m.className = "msg " + (who === "me" ? "me" : "bot");
  m.innerHTML = `<div class="body">${html}</div>${meta ? `<div class="meta">${meta}</div>` : ""}`;
  $("#msgs").appendChild(m);
  scrollMsgs();
  return m;
}
const scrollMsgs = () => { const box = $("#msgs"); box.scrollTo({ top: box.scrollHeight, behavior: "smooth" }); };

function md(t) {
  const lines = esc(t).split("\n");
  let out = "", inList = false;
  const inline = s => s.replace(/\*\*(.+?)\*\*/g, "<b>$1</b>").replace(/(^|[^*])\*(?!\s)([^*]+?)\*(?!\*)/g, "$1<i>$2</i>").replace(/`([^`]+)`/g, "<code>$1</code>").replace(/^#{1,6}\s*/, "");
  for (const raw of lines) {
    const l = raw.trim();
    const li = l.match(/^(?:[•\-\*▫️]|\d+[.)])\s+(.*)$/u);
    if (li) { if (!inList) { out += "<ul>"; inList = true; } out += `<li>${inline(li[1])}</li>`; continue; }
    if (inList) { out += "</ul>"; inList = false; }
    if (l) out += `<p>${inline(l)}</p>`;
  }
  if (inList) out += "</ul>";
  return out;
}

async function streamAgent(q, history, { meta, delta: onDelta, done }) {
  let full = "", mode = "ai", info = {};
  try {
    const r = await fetch("/api/agent", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token }, body: JSON.stringify({ q, history, lang: LANG }) });
    if (r.status === 401) { showLogin(); return; }
    const reader = r.body.getReader(), dec = new TextDecoder();
    let buf = "";
    for (;;) {
      const { value, done: end } = await reader.read();
      if (end) break;
      buf += dec.decode(value, { stream: true });
      let i;
      while ((i = buf.indexOf("\n\n")) >= 0) {
        const chunk = buf.slice(0, i); buf = buf.slice(i + 2);
        if (!chunk.startsWith("data:")) continue;
        const ev = JSON.parse(chunk.slice(5));
        if (ev.t === "meta") { mode = ev.mode; meta && meta(mode); }
        else if (ev.t === "delta") { full += ev.text; onDelta && onDelta(full); }
        else if (ev.t === "done") info = ev;
      }
    }
  } catch (e) { full = full || T("conn_lost"); }
  done && done(full, { mode, ...info });
  return full;
}

async function ask(q) {
  if (S.busy) return;
  S.busy = true;
  $("#sendBtn").disabled = true;
  if (S.page !== 3) pager.go(3);
  onAiOpen();
  addMsg("me", esc(q));
  hap("light");
  const m = addMsg("bot", `<span class="typing"><i></i><i></i><i></i></span>`);
  const body = $(".body", m);
  $("#orb").classList.add("busy"); $("#headMark").classList.add("thinking");
  $("#aiStatus").innerHTML = `<span class="ok-dot" style="background:var(--c)"></span> ${T("analysing")}`;
  const t0 = performance.now();
  let first = 0;
  const full = await streamAgent(q, S.hist.slice(-6), {
    meta: mode => { if (mode === "ai") $("#aiStatus").innerHTML = `<span class="ok-dot" style="background:var(--v)"></span> ${T("gemini")}`; },
    delta: f => { if (!first) first = performance.now() - t0; body.innerHTML = md(f) + '<span class="caret"></span>'; scrollMsgs(); },
    done: (f, info) => {
      body.innerHTML = md(f);
      const ms = info.mode === "fast" ? Math.max(1, Math.round(performance.now() - t0)) : performance.now() - t0;
      const metaEl = document.createElement("div"); metaEl.className = "meta";
      metaEl.innerHTML = (info.mode === "fast" ? `<span class="fast">⚡ ${ms} ms · ${T("fast_meta")}</span>` : `<span class="ai">✦ NVPRO AI</span> · ${(ms / 1000).toFixed(1)} s`) +
        (info.speech && info.speech.length ? ` <button class="speak-btn">${T("listen")}</button>` : "");
      m.appendChild(metaEl);
      const sb = $(".speak-btn", metaEl); if (sb) sb.onclick = () => speakMsg(info.speech, sb, info.lang);
      scrollMsgs();
    },
  });
  S.hist.push({ role: "user", text: q }, { role: "model", text: full });
  S.hist = S.hist.slice(-10);
  $("#orb").classList.remove("busy"); $("#headMark").classList.remove("thinking");
  $("#aiStatus").innerHTML = `<span class="ok-dot"></span> ${T("online")}`;
  $("#sendBtn").disabled = false;
  S.busy = false;
  hap("success");
}

// ------------------------------------------------------------------ JONLI OQIM
let es;
// Vercel (serverless): uzun SSE ulanishi yo'q — har 5 soniyada yangi amallarni so'raymiz
const LIVE = { since: "", timer: null, seen: new Set() };
async function pollLive() {
  if (document.hidden) return;
  try {
    const r = await api("/api/events?since=" + encodeURIComponent(LIVE.since));
    $("#livePill").classList.remove("off");
    if (LIVE.since) for (const t of r.tx) { if (!LIVE.seen.has(t.id)) { LIVE.seen.add(t.id); onLiveTx(t); } }
    if (r.last) LIVE.since = r.last;
  } catch (e) { $("#livePill").classList.add("off"); }
}
function connectLive() {
  if (S.cfg && S.cfg.serverless) {
    clearInterval(LIVE.timer);
    pollLive();
    LIVE.timer = setInterval(pollLive, 5000);
    document.addEventListener("visibilitychange", () => { if (!document.hidden) pollLive(); });
    return;
  }
  if (es) es.close();
  es = new EventSource(`/api/stream?token=${encodeURIComponent(S.token)}`);
  es.onopen = () => $("#livePill").classList.remove("off");
  es.onerror = () => $("#livePill").classList.add("off");
  es.onmessage = e => {
    const ev = JSON.parse(e.data);
    if (ev.type === "tx") onLiveTx(ev.tx);
  };
}
const refreshLight = debounce(() => {
  loadOverview(true);
  if (S.open) loadBranch(S.open, true);
  if (S.page === 4) loadReports();
}, 1200);
function onLiveTx(t) {
  const b = S.bmap[t.branch_id] || { emoji: "•", name: t.branch_id };
  const lp = $("#livePill"); lp.classList.remove("flash"); void lp.offsetWidth; lp.classList.add("flash");
  toast({ icon: b.emoji, title: `${t.type === "in" ? T("income") : T("expense")} · ${b.name}`, text: `${catName(t.category)} · ${SRC[t.source]}`,
    value: `<span class="${t.type === "in" ? "up" : "down"}">${t.type === "in" ? "+" : "−"}${fmtMoney(t.amount)}</span>` });
  if (t.source !== "kassa") hap(t.type === "in" ? "success" : "warning");
  $("#feed").insertAdjacentHTML("afterbegin", txRow(t, true));
  while ($("#feed").children.length > 14) $("#feed").lastElementChild.remove();
  const list = $("#txList");
  if (list.children.length && (!S.txType || S.txType === t.type) && (!S.txBranch || S.txBranch === t.branch_id)) {
    const first = $(".day-h", list);
    (first ? first : list).insertAdjacentHTML(first ? "afterend" : "afterbegin", txRow(t, true));
  }
  refreshLight();
}

// ------------------------------------------------------------------ orqaga (Telegram)
function onBack() {
  if (!$("#call").classList.contains("hidden")) return endCall();
  if (!$("#addSheet").classList.contains("hidden")) return closeAdd();
  if (S.open) return closeBranch();
  if (pager && pager.index > 0) return pager.go(0);
  TG.BackButton.hide();
}

// ------------------------------------------------------------------ OVOZ: ovozli xabar + qo'ng'iroq
const PLAY_ICON = '<svg viewBox="0 0 24 24"><path d="M7 4l13 8-13 8z"/></svg>';
const fmtDur = s => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
async function ttsFetch(text) {
  const r = await fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token }, body: JSON.stringify({ text, lang: S.ttsLang || LANG }) });
  if (!r.ok) throw new Error("tts");
  return r.arrayBuffer();
}
function waveBars(levels, n = 34) {
  if (!levels.length) return Array(n).fill(4);
  const max = Math.max(0.02, ...levels), step = levels.length / n, out = [];
  for (let i = 0; i < n; i++) {
    const a = Math.floor(i * step), b = Math.max(a + 1, Math.floor((i + 1) * step));
    out.push(4 + (Math.max(...levels.slice(a, b)) / max) * 24);
  }
  return out;
}
function busyUI(on, label) {
  $("#orb").classList.toggle("busy", on); $("#headMark").classList.toggle("thinking", on);
  $("#sendBtn").disabled = on;
  $("#aiStatus").innerHTML = on ? `<span class="ok-dot" style="background:var(--c)"></span> ${label}` : `<span class="ok-dot"></span> ${T("online")}`;
}
async function speakMsg(chunks, btn, lang) {
  if (btn.classList.contains("on")) { Voice.cancelSpeak(); return; }
  Voice.cancelSpeak();
  S.ttsLang = lang || LANG;
  $$(".speak-btn.on").forEach(b => { b.classList.remove("on"); b.textContent = T("listen"); });
  btn.classList.add("on"); btn.textContent = T("speaking");
  await Voice.speak(chunks, ttsFetch, l => ($("#orb").style.transform = `scale(${1 + Math.min(0.35, l * 1.6)})`));
  btn.classList.remove("on"); btn.textContent = T("listen"); $("#orb").style.transform = "";
}

const REC = { mic: null, timer: null, t0: 0 };
function initVoice() {
  $("#micBtn").addEventListener("click", startRec);
  $("#recCancel").addEventListener("click", () => stopRec(false));
  $("#recSend").addEventListener("click", () => stopRec(true));
  $("#aiCall").addEventListener("click", () => openCall(true));
  $("#callStart").addEventListener("click", startCall);
  $("#callEnd").addEventListener("click", endCall);
  $("#callMute").addEventListener("click", () => {
    C.muted = !C.muted; $("#callMute").classList.toggle("off", C.muted); hap("light");
    if (C.live) C.live.setMuted(C.muted);
    if (C.state === "listen") $("#callStatus").textContent = C.muted ? T("c_muted") : T("c_listen");
  });
  $("#callTap").addEventListener("click", () => {
    hap("light");
    if (C.live) { if (C.state === "speak") C.live.flush(); return; }
    if (C.state === "speak") Voice.cancelSpeak();
    else if (C.state === "listen" && C.speaking) finishTurn();
  });
  document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("#call").classList.contains("hidden")) endCall(); });
}
async function startRec() {
  if (S.busy || REC.mic) return;
  Voice.actx();
  const mic = new Voice.Mic(), wave = $("#recWave");
  wave.innerHTML = "";
  let last = 0;
  try {
    await mic.start(rms => {
      const now = performance.now();
      if (now - last < 60) return;
      last = now;
      const i = document.createElement("i"); i.style.height = Math.min(30, 3 + rms * 180) + "px";
      wave.appendChild(i); if (wave.children.length > 90) wave.firstChild.remove();
    });
  } catch (e) { hap("error"); toast({ icon: "🎙", title: T("mic_denied"), text: T("mic_hint") }); return; }
  REC.mic = mic; mic.begin(); REC.t0 = Date.now();
  $("#recBar").classList.remove("hidden"); $("#recTime").textContent = "0:00"; hap("medium");
  REC.timer = setInterval(() => {
    const s = Math.floor((Date.now() - REC.t0) / 1000);
    $("#recTime").textContent = fmtDur(s);
    if (s >= 60) stopRec(true);
  }, 250);
}
function stopRec(send) {
  clearInterval(REC.timer);
  $("#recBar").classList.add("hidden");
  const mic = REC.mic; REC.mic = null;
  if (!mic) return;
  const r = mic.take(); mic.stop();
  if (!send) { hap("light"); return; }
  if (r.dur < 0.5) { toast({ icon: "🎙", title: T("too_short"), text: T("too_short_t") }); return; }
  sendVoice(r);
}
function voiceBubble(r) {
  const m = addMsg("me", `<div class="vmsg"><button class="vplay">${PLAY_ICON}</button><div class="vwave">${waveBars(r.levels).map(h => `<i style="height:${h}px"></i>`).join("")}</div><span class="vdur">${fmtDur(r.dur)}</span></div><div class="vtext"></div>`);
  const wv = $(".vwave", m);
  $(".vplay", m).onclick = async () => { Voice.cancelSpeak(); wv.classList.add("playing"); await Voice.play(await r.wav.arrayBuffer()); wv.classList.remove("playing"); };
  return m;
}
async function sendVoice(r) {
  if (S.busy) return;
  S.busy = true;
  onAiOpen();
  const me = voiceBubble(r);
  const m = addMsg("bot", `<span class="typing"><i></i><i></i><i></i></span>`), body = $(".body", m);
  busyUI(true, T("voice_an"));
  const t0 = performance.now();
  try {
    const res = await api("/api/voice", { method: "POST", body: JSON.stringify({ audio: await Voice.toB64(r.wav), mime: "audio/wav", history: S.hist.slice(-6), lang: LANG }) });
    if (!res.transcript) body.innerHTML = md(res.error || T("voice_bad"));
    else {
      $(".vtext", me).textContent = "«" + res.transcript + "»";
      body.innerHTML = md(res.answer);
      const meta = document.createElement("div"); meta.className = "meta";
      meta.innerHTML = (res.mode === "fast" ? `<span class="fast">${T("fast")}</span>` : `<span class="ai">✦ NVPRO AI</span>`) + ` · ${((performance.now() - t0) / 1000).toFixed(1)} s <button class="speak-btn">${T("listen")}</button>`;
      m.appendChild(meta);
      const sb = $(".speak-btn", meta); sb.onclick = () => speakMsg(res.speech, sb, res.lang);
      S.hist.push({ role: "user", text: res.transcript }, { role: "model", text: res.answer });
      S.hist = S.hist.slice(-10);
      busyUI(false); S.busy = false; scrollMsgs(); hap("success");
      speakMsg(res.speech, sb, res.lang); // ovozli savolga — ovozli javob
      return;
    }
  } catch (e) { body.innerHTML = md("⚠️ " + e.message); }
  scrollMsgs(); busyUI(false); S.busy = false;
}

// --- qo'ng'iroq
const C = { on: false, mic: null, state: "idle", muted: false, hist: [], t0: 0, timer: null, noise: 0.01, speaking: false, lastVoice: 0, speechStart: 0, segStart: 0 };
function setCallState(st, label) { C.state = st; $("#call").className = "call " + st; $("#callStatus").textContent = label; }
const setOrb = l => $("#callOrb").style.setProperty("--lvl", Math.min(1, l * 4).toFixed(3));
function openCall(auto) {
  const el = $("#call");
  el.classList.remove("hidden", "closing");
  setCallState("idle", T("c_ready"));
  $("#capYou").textContent = ""; $("#capAi").textContent = T("c_ready_t");
  $("#callTimer").textContent = "00:00";
  hap("medium");
  if (IN_TG) TG.BackButton.show();
  if (auto) startCall();
}
async function startCall() {
  if (C.on) return;
  Voice.actx();
  if (S.cfg && S.cfg.eleven && !C.noEleven) return startLiveCall();
  setCallState("think", T("c_conn"));
  $("#capAi").textContent = "";
  const greet = fetch("/api/tts", { method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + S.token }, body: JSON.stringify({ greeting: true, lang: LANG }) }).then(r => (r.ok ? r.arrayBuffer() : null)).catch(() => null);
  C.mic = new Voice.Mic();
  try { await C.mic.start(onCallLevel); }
  catch (e) { C.mic = null; setCallState("idle", T("mic_denied")); hap("error"); return; }
  C.on = true; C.muted = false; $("#callMute").classList.remove("off");
  C.hist = S.hist.slice(-4);
  await Voice.beep([440, 480], 0.4, 0.25, 2);
  if (!C.on) return;
  C.t0 = Date.now();
  clearInterval(C.timer);
  C.timer = setInterval(() => { const s = Math.floor((Date.now() - C.t0) / 1000); $("#callTimer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`; }, 500);
  hap("success");
  setCallState("speak", T("c_speak"));
  $("#capAi").textContent = T("c_greet");
  await Voice.speak(["greeting"], () => greet, setOrb);
  if (C.on) listen();
}
function listen() {
  if (!C.on) return;
  setCallState("listen", C.muted ? T("c_muted") : T("c_listen"));
  C.speaking = false; C.segStart = performance.now();
  C.mic.begin();
}
function onCallLevel(rms) {
  if (!C.on) return;
  if (C.state === "listen") setOrb(C.muted ? 0 : rms * 1.6);
  if (C.state !== "listen" || C.muted) return;
  const now = performance.now();
  if (!C.speaking) C.noise = C.noise * 0.95 + rms * 0.05;
  const thr = Math.max(0.02, C.noise * 2.6);
  if (rms > thr) {
    if (!C.speaking) { C.speaking = true; C.speechStart = now; $("#callStatus").textContent = T("c_hear"); }
    C.lastVoice = now;
  }
  if (C.speaking && now - C.lastVoice > 950 && now - C.speechStart > 450) return void finishTurn();
  if (C.speaking && now - C.speechStart > 25000) return void finishTurn();
  if (!C.speaking && now - C.segStart > 8000) { C.mic.begin(); C.segStart = now; }
}
async function finishTurn() {
  if (C.state !== "listen") return;
  setCallState("think", T("c_think"));
  setOrb(0.15);
  const r = C.mic.take();
  try {
    const res = await api("/api/voice", { method: "POST", body: JSON.stringify({ audio: await Voice.toB64(r.wav), mime: "audio/wav", history: C.hist.slice(-6), call: true, lang: LANG }) });
    if (!C.on) return;
    if (!res.transcript) return listen();
    $("#capYou").textContent = T("you") + ": «" + res.transcript + "»";
    $("#capAi").textContent = res.speech.join(" ");
    C.hist.push({ role: "user", text: res.transcript }, { role: "model", text: res.answer });
    S.hist.push({ role: "user", text: res.transcript }, { role: "model", text: res.answer });
    S.hist = S.hist.slice(-10);
    onAiOpen();
    addMsg("me", "📞 " + esc(res.transcript));
    addMsg("bot", md(res.answer), `<span class="ai">${T("from_call")}</span>`);
    setCallState("speak", T("c_speak"));
    S.ttsLang = res.lang || LANG;
    await Voice.speak(res.speech, ttsFetch, setOrb);
  } catch (e) { $("#capAi").textContent = "⚠️ " + e.message; await sleep(900); }
  if (C.on) listen();
}
// ElevenLabs call-markaz: oqimli, gapni bo'lish mumkin; ishlamasa — Gemini rejimiga qaytadi
async function startLiveCall() {
  setCallState("think", T("c_conn"));
  $("#capAi").textContent = ""; $("#capYou").textContent = "";
  let url;
  try { url = (await api("/api/call/eleven")).signed_url; } catch (e) { url = null; }
  if (!url) { C.noEleven = true; return startCall(); }
  C.on = true; C.muted = false; C.live = null; $("#callMute").classList.remove("off");
  await Voice.beep([440, 480], 0.4, 0.25, 1);
  if (!C.on) return;
  let agentTxt = "", userTxt = "";
  const live = new Voice.LiveCall(url, LANG, {
    onState: st => { if (!C.on) return; setCallState(st, st === "listen" ? (C.muted ? T("c_muted") : T("c_listen")) : st === "think" ? T("c_think") : T("c_speak")); },
    onLevel: setOrb,
    onUser: t => { if (!t) return; userTxt = t; $("#capYou").textContent = T("you") + ": «" + t + "»"; addMsg("me", "📞 " + esc(t)); },
    onAgent: t => {
      if (!t) return; agentTxt = t; $("#capAi").textContent = t;
      onAiOpen(); addMsg("bot", md(t), `<span class="ai">${T("from_call")} · ElevenLabs</span>`);
      if (userTxt) { S.hist.push({ role: "user", text: userTxt }, { role: "model", text: t }); S.hist = S.hist.slice(-10); userTxt = ""; }
    },
    onError: () => {},
    onEnd: () => { if (C.on && C.live === live) endCall(); },
  });
  C.live = live;
  try { await live.start(); }
  catch (e) { C.on = false; C.live = null; live.stop(); setCallState("idle", T("mic_denied")); hap("error"); return; }
  C.t0 = Date.now();
  clearInterval(C.timer);
  C.timer = setInterval(() => { const s = Math.floor((Date.now() - C.t0) / 1000); $("#callTimer").textContent = `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`; }, 500);
  hap("success");
}
function endCall() {
  const wasOn = C.on;
  C.on = false;
  if (C.live) { C.live.stop(); C.live = null; }
  Voice.cancelSpeak();
  if (C.mic) { C.mic.stop(); C.mic = null; }
  clearInterval(C.timer);
  if (wasOn) Voice.beep([620], 0.16, 0.08, 2);
  const el = $("#call");
  el.classList.add("closing");
  setTimeout(() => { el.classList.add("hidden"); el.classList.remove("closing"); }, 450);
  hap("medium");
  if (location.hash === "#call") history.replaceState(null, "", location.pathname + location.search);
  if (IN_TG && !S.open && S.page === 0) TG.BackButton.hide();
}

paintTheme(resolveTheme(THEME_MODE));
setAccent(0);
applyStatic();
boot();
})();
