/* NVPRO — yengil animatsion SVG grafiklar (kutubxonasiz) */
(function () {
  const NS = "http://www.w3.org/2000/svg";
  let uid = 0;

  function el(tag, attrs, parent) {
    const e = document.createElementNS(NS, tag);
    for (const k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }

  // Catmull-Rom → Bezier silliq chiziq
  function smooth(pts) {
    if (pts.length < 2) return "";
    let d = `M${pts[0][0]},${pts[0][1]}`;
    for (let i = 0; i < pts.length - 1; i++) {
      const p0 = pts[i - 1] || pts[i], p1 = pts[i], p2 = pts[i + 1], p3 = pts[i + 2] || p2;
      const t = 0.18;
      const c1x = p1[0] + (p2[0] - p0[0]) * t, c1y = p1[1] + (p2[1] - p0[1]) * t;
      const c2x = p2[0] - (p3[0] - p1[0]) * t, c2y = p2[1] - (p3[1] - p1[1]) * t;
      d += ` C${c1x},${c1y} ${c2x},${c2y} ${p2[0]},${p2[1]}`;
    }
    return d;
  }

  function niceMax(v) {
    if (v <= 0) return 1;
    const p = Math.pow(10, Math.floor(Math.log10(v)));
    const n = v / p;
    return (n <= 1 ? 1 : n <= 2 ? 2 : n <= 2.5 ? 2.5 : n <= 5 ? 5 : 10) * p;
  }

  function shortNum(n) {
    const a = Math.abs(n);
    if (a >= 1e9) return (n / 1e9).toFixed(1).replace(".0", "") + "B";
    if (a >= 1e6) return (n / 1e6).toFixed(a >= 1e7 ? 0 : 1).replace(".0", "") + "M";
    if (a >= 1e3) return Math.round(n / 1e3) + "K";
    return String(Math.round(n));
  }

  /** Area chart: series=[{name, values, color}], labels=[...] */
  function area(container, { labels, series, fmt, labelFmt, height }) {
    container.innerHTML = "";
    const W = Math.max(280, container.clientWidth || 600);
    const H = height || container.clientHeight || 220;
    const pad = { l: 38, r: 10, t: 12, b: 24 };
    const iw = W - pad.l - pad.r, ih = H - pad.t - pad.b;
    const all = series.flatMap(s => s.values);
    const max = niceMax(Math.max(1, ...all));
    const n = labels.length;
    const x = i => pad.l + (n === 1 ? iw / 2 : (i / (n - 1)) * iw);
    const y = v => pad.t + ih - (Math.max(0, v) / max) * ih;
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none" }, container);
    const defs = el("defs", {}, svg);
    const grid = el("g", { class: "ch-grid" }, svg);
    const axis = el("g", { class: "ch-axis" }, svg);
    for (let i = 0; i <= 4; i++) {
      const yy = pad.t + (ih / 4) * i;
      el("line", { x1: pad.l, x2: W - pad.r, y1: yy, y2: yy }, grid);
      el("text", { x: pad.l - 8, y: yy + 3.5, "text-anchor": "end" }, axis).textContent = shortNum(max - (max / 4) * i);
    }
    const step = Math.max(1, Math.ceil(n / Math.max(3, Math.floor(iw / 62))));
    labels.forEach((l, i) => {
      if ((i % step === 0 && n - 1 - i >= step * 0.7) || i === n - 1) {
        el("text", { x: x(i), y: H - 6, "text-anchor": i === 0 ? "start" : i === n - 1 ? "end" : "middle" }, axis).textContent = labelFmt ? labelFmt(l) : l;
      }
    });
    series.forEach((s, si) => {
      const id = "ga" + ++uid;
      const g = el("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, defs);
      el("stop", { offset: 0, "stop-color": s.color, "stop-opacity": si === 0 ? 0.38 : 0.22 }, g);
      el("stop", { offset: 1, "stop-color": s.color, "stop-opacity": 0 }, g);
      const pts = s.values.map((v, i) => [x(i), y(v)]);
      const line = smooth(pts);
      el("path", { d: `${line} L${x(n - 1)},${pad.t + ih} L${x(0)},${pad.t + ih} Z`, fill: `url(#${id})`, class: "ch-area" }, svg);
      const p = el("path", { d: line, stroke: s.color, class: "ch-line ch-draw" }, svg);
      const len = p.getTotalLength ? p.getTotalLength() : 2000;
      p.style.setProperty("--len", len);
      p.style.animationDelay = si * 0.18 + "s";
      p.style.filter = `drop-shadow(0 4px 10px ${s.color}66)`;
    });
    // kursor + tooltip
    const cur = el("line", { class: "ch-cursor", y1: pad.t, y2: pad.t + ih }, svg);
    const dots = series.map(s => el("circle", { r: 4.5, fill: "#0B0D14", stroke: s.color, "stroke-width": 2.5, class: "ch-dot" }, svg));
    const tip = document.createElement("div");
    tip.className = "ch-tip";
    container.appendChild(tip);
    function show(clientX) {
      const r = svg.getBoundingClientRect();
      const px = ((clientX - r.left) / r.width) * W;
      const i = Math.max(0, Math.min(n - 1, Math.round(((px - pad.l) / iw) * (n - 1))));
      cur.setAttribute("x1", x(i)); cur.setAttribute("x2", x(i));
      dots.forEach((d, k) => { d.setAttribute("cx", x(i)); d.setAttribute("cy", y(series[k].values[i])); });
      tip.innerHTML = `<b>${labelFmt ? labelFmt(labels[i], true) : labels[i]}</b>` +
        series.map(s => `<div><i style="background:${s.color}"></i>${s.name}: <strong>${fmt ? fmt(s.values[i]) : s.values[i]}</strong></div>`).join("");
      const tx = (x(i) / W) * r.width;
      tip.style.left = Math.min(r.width - tip.offsetWidth - 4, Math.max(4, tx - tip.offsetWidth / 2)) + "px";
      container.classList.add("hover");
    }
    container.onpointermove = e => show(e.clientX);
    container.onpointerdown = e => show(e.clientX);
    container.onpointerleave = () => container.classList.remove("hover");
  }

  function spark(container, values, color, { fill = true, width, height } = {}) {
    container.innerHTML = "";
    const W = width || Math.max(80, container.clientWidth || 200);
    const H = height || container.clientHeight || 40;
    const max = Math.max(1, ...values), min = Math.min(0, ...values);
    const n = values.length;
    const pts = values.map((v, i) => [(i / Math.max(1, n - 1)) * W, H - 3 - ((v - min) / (max - min || 1)) * (H - 8)]);
    const svg = el("svg", { viewBox: `0 0 ${W} ${H}`, preserveAspectRatio: "none", width: "100%", height: "100%" }, container);
    const id = "gs" + ++uid;
    const g = el("linearGradient", { id, x1: 0, y1: 0, x2: 0, y2: 1 }, el("defs", {}, svg));
    el("stop", { offset: 0, "stop-color": color, "stop-opacity": 0.35 }, g);
    el("stop", { offset: 1, "stop-color": color, "stop-opacity": 0 }, g);
    const d = smooth(pts);
    if (fill) el("path", { d: `${d} L${W},${H} L0,${H} Z`, fill: `url(#${id})`, class: "ch-area" }, svg);
    const p = el("path", { d, stroke: color, "stroke-width": 2.2, fill: "none", "stroke-linecap": "round", class: "ch-draw", "vector-effect": "non-scaling-stroke" }, svg);
    p.style.setProperty("--len", p.getTotalLength ? p.getTotalLength() + 10 : 600);
    const last = pts[pts.length - 1];
    if (last) {
      const c = el("circle", { cx: last[0], cy: last[1], r: 3, fill: color }, svg);
      c.style.cssText = "opacity:0;animation:fadeIn .4s 1.3s forwards";
    }
  }

  function donut(container, items, colors, center) {
    container.innerHTML = "";
    const svg = el("svg", { viewBox: "0 0 120 120" }, container);
    const R = 48, C = 2 * Math.PI * R;
    el("circle", { cx: 60, cy: 60, r: R, stroke: "rgba(255,255,255,.05)" }, svg);
    const total = items.reduce((a, b) => a + b.amount, 0) || 1;
    let off = 0;
    const segs = items.map((it, i) => {
      const len = (it.amount / total) * C;
      const c = el("circle", { cx: 60, cy: 60, r: R, stroke: colors[i % colors.length], "stroke-dasharray": `0 ${C}`, "stroke-dashoffset": -off }, svg);
      const gap = items.length > 1 ? 1.6 : 0;
      const target = { d: `${Math.max(0, len - gap)} ${C}`, o: -off };
      off += len;
      return [c, target];
    });
    requestAnimationFrame(() => requestAnimationFrame(() => segs.forEach(([c, t], i) => {
      c.style.transitionDelay = i * 0.07 + "s";
      c.setAttribute("stroke-dasharray", t.d);
    })));
    const ctr = document.createElement("div");
    ctr.className = "ctr";
    ctr.innerHTML = center || "";
    container.appendChild(ctr);
  }

  function ring(container, pct, color, label) {
    const R = 50, C = 2 * Math.PI * R;
    container.innerHTML = `<svg viewBox="0 0 120 120"><circle cx="60" cy="60" r="${R}" stroke="rgba(255,255,255,.06)"/>
      <circle class="rp" cx="60" cy="60" r="${R}" stroke="${color}" stroke-dasharray="0 ${C}" style="transition:stroke-dasharray 1.6s cubic-bezier(.22,1,.36,1);filter:drop-shadow(0 0 8px ${color})"/></svg>
      <div class="rv"><div>${Math.round(pct)}%<small>${label || ""}</small></div></div>`;
    const c = container.querySelector(".rp");
    requestAnimationFrame(() => requestAnimationFrame(() => c.setAttribute("stroke-dasharray", `${(Math.min(100, pct) / 100) * C} ${C}`)));
  }

  window.Charts = { area, spark, donut, ring, shortNum };
})();
