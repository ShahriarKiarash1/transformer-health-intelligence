/* Transformer Health Intelligence — frontend.
   Pure-SVG rendering, zero dependencies. Every visual is a function of a
   single continuous clock `t` (days since the first sample), so playback,
   scrubbing and restart are always consistent. */

(async function () {
  "use strict";

  const data = await fetch("../data/app_payload.json").then(r => {
    if (!r.ok) throw new Error("payload fetch failed: " + r.status);
    return r.json();
  }).catch(err => {
    document.body.innerHTML =
      '<div style="padding:40px;font-family:system-ui;color:#e7edf8">' +
      "<h2>Could not load data/app_payload.json</h2>" +
      "<p>Run <code>python run.py</code> from the project root (it rebuilds " +
      "the dataset and serves the app).</p></div>";
    throw err;
  });

  // ---------- constants & lookups ----------
  const S = data.samples;
  const F = data.forecast.points;
  const N = S.length;
  const STEP = data.meta.step_days;
  const HIST_END = data.meta.hist_end_days;
  const TOTAL = data.meta.total_days;
  const SQ = 0.8660254037844386;
  const startMs = Date.UTC(...data.meta.history_start.split("-").map((v, i) => i === 1 ? +v - 1 : +v));
  const MONTHS = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
  const regionByCode = Object.fromEntries(data.regions.map(r => [r.code, r]));
  const RISK_COLORS = { 0: "#3ecf8e", 1: "#f6cf6b", 2: "#f79d51", 3: "#f4604d" };
  const GAS_META = [
    { key: "ch4",  label: "CH\u2084",       color: "#f6cf6b" },
    { key: "c2h4", label: "C\u2082H\u2084", color: "#f79d51" },
    { key: "c2h2", label: "C\u2082H\u2082", color: "#63b8e8" },
  ];

  const NS = "http://www.w3.org/2000/svg";
  const el = (name, attrs = {}, parent = null) => {
    const node = document.createElementNS(NS, name);
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
    if (parent) parent.appendChild(node);
    return node;
  };
  const $ = id => document.getElementById(id);

  const fmtDate = ms => {
    const d = new Date(ms);
    return `${String(d.getUTCDate()).padStart(2, "0")} ${MONTHS[d.getUTCMonth()]} ${d.getUTCFullYear()}`;
  };
  const dayToMs = t => startMs + t * 86400000;
  const fmtPpm = v => (v < 10 ? v.toFixed(1) : Math.round(v).toLocaleString("en-US"));

  // ---------- triangle ----------
  const tri = { PADL: 74, PADR: 74, PADT: 44, PADB: 58, W: 640 };
  tri.vbW = tri.PADL + tri.W + tri.PADR;
  tri.vbH = tri.PADT + SQ * tri.W + tri.PADB;
  const px = xy => [tri.PADL + xy[0] * tri.W, tri.PADT + (SQ - xy[1]) * tri.W];
  const pct2xy = (m, e, a) => [(a + 0.5 * m) / 100, SQ * m / 100];
  const CENTROID = px([0.5, SQ / 3]);

  const triSvg = $("triSvg");
  triSvg.setAttribute("viewBox", `0 0 ${tri.vbW} ${tri.vbH}`);
  triSvg.setAttribute("preserveAspectRatio", "xMidYMid meet");

  const defs = el("defs", {}, triSvg);
  const glow = el("filter", { id: "glow", x: "-80%", y: "-80%", width: "260%", height: "260%" }, defs);
  el("feGaussianBlur", { stdDeviation: 3.2, result: "b" }, glow);
  const mergeG = el("feMerge", {}, glow);
  el("feMergeNode", { in: "b" }, mergeG);
  el("feMergeNode", { in: "SourceGraphic" }, mergeG);

  const gGrid = el("g", {}, triSvg);
  const gRegions = el("g", {}, triSvg);
  const gAxes = el("g", {}, triSvg);
  const gTrail = el("g", {}, triSvg);
  const gForecast = el("g", {}, triSvg);
  const gMarker = el("g", {}, triSvg);

  // gridlines every 20%
  for (const k of [20, 40, 60, 80]) {
    const lines = [
      [pct2xy(k, 100 - k, 0), pct2xy(k, 0, 100 - k)],       // const %CH4
      [pct2xy(100 - k, k, 0), pct2xy(0, k, 100 - k)],       // const %C2H4
      [pct2xy(100 - k, 0, k), pct2xy(0, 100 - k, k)],       // const %C2H2
    ];
    for (const [p1, p2] of lines) {
      const [x1, y1] = px(p1), [x2, y2] = px(p2);
      el("line", { x1, y1, x2, y2, stroke: "#ffffff", "stroke-opacity": .05, "stroke-width": 1 }, gGrid);
    }
  }

  // region polygons + labels
  const regionPolyEls = {};
  for (const r of data.regions) {
    const pts = r.poly.map(p => px(p).join(",")).join(" ");
    regionPolyEls[r.code] = el("polygon", {
      points: pts, fill: r.color, "fill-opacity": .15,
      stroke: r.color, "stroke-opacity": .5, "stroke-width": 1.1,
      class: "region-poly", "data-code": r.code,
    }, gRegions);
    const t = el("title", {}, regionPolyEls[r.code]);
    t.textContent = `${r.code} — ${r.name}`;
    if (r.label_xy) {
      const [lx, ly] = px(r.label_xy);
      const lab = el("text", {
        x: lx, y: ly, fill: r.color, "font-size": 15, "font-weight": 700,
        "text-anchor": "middle", "dominant-baseline": "middle",
        "font-family": "var(--mono)", opacity: .95, "pointer-events": "none",
      }, gRegions);
      lab.textContent = r.code;
    }
  }
  // PD leader label (region is a 2% sliver at the apex)
  {
    const apex = px(pct2xy(99, .5, .5));
    const lx = apex[0] - 52, ly = apex[1] - 16;
    el("line", { x1: apex[0] - 4, y1: apex[1] - 2, x2: lx + 16, y2: ly + 5,
                 stroke: regionByCode.PD.color, "stroke-opacity": .6, "stroke-width": 1 }, gRegions);
    const lab = el("text", { x: lx + 12, y: ly, fill: regionByCode.PD.color,
      "font-size": 13, "font-weight": 700, "text-anchor": "end",
      "font-family": "var(--mono)" }, gRegions);
    lab.textContent = "PD";
  }

  // triangle outline
  const corners = [pct2xy(100, 0, 0), pct2xy(0, 0, 100), pct2xy(0, 100, 0)];
  el("polygon", { points: corners.map(p => px(p).join(",")).join(" "),
    fill: "none", stroke: "#a9bad8", "stroke-opacity": .5, "stroke-width": 1.4 }, gAxes);

  // ticks + numeric labels on each axis
  const tickSets = [
    { vals: [20, 40, 60, 80], pt: k => pct2xy(k, 100 - k, 0) },        // %CH4, left edge
    { vals: [20, 40, 60, 80], pt: k => pct2xy(100 - k, 0, k) },        // %C2H2, right edge
    { vals: [20, 40, 60, 80], pt: k => pct2xy(0, k, 100 - k) },        // %C2H4, bottom edge
  ];
  for (const set of tickSets) {
    for (const k of set.vals) {
      const p = px(set.pt(k));
      const dx = p[0] - CENTROID[0], dy = p[1] - CENTROID[1];
      const len = Math.hypot(dx, dy);
      const ux = dx / len, uy = dy / len;
      el("line", { x1: p[0], y1: p[1], x2: p[0] + ux * 7, y2: p[1] + uy * 7,
        stroke: "#8b98b4", "stroke-opacity": .6, "stroke-width": 1 }, gAxes);
      const lab = el("text", { x: p[0] + ux * 19, y: p[1] + uy * 19,
        fill: "#8b98b4", "font-size": 10.5, "text-anchor": "middle",
        "dominant-baseline": "middle", "font-family": "var(--mono)" }, gAxes);
      lab.textContent = k;
    }
  }
  // axis titles with direction of increase
  const axisTitle = (text, midPct, angle, off) => {
    const p = px(midPct);
    const dx = p[0] - CENTROID[0], dy = p[1] - CENTROID[1];
    const len = Math.hypot(dx, dy);
    const x = p[0] + dx / len * off, y = p[1] + dy / len * off;
    const t = el("text", { x, y, fill: "#a9bad8", "font-size": 12.5,
      "font-weight": 600, "text-anchor": "middle", "letter-spacing": ".08em",
      transform: `rotate(${angle} ${x} ${y})` }, gAxes);
    t.textContent = text;
  };
  axisTitle("% CH\u2084 \u2192", pct2xy(50, 50, 0), -60, 40);
  axisTitle("% C\u2082H\u2082 \u2192", pct2xy(50, 0, 50), 60, 40);
  axisTitle("\u2190 % C\u2082H\u2084", pct2xy(0, 50, 50), 0, 34);

  // trail
  const dotsEls = [];
  for (let i = 0; i < N; i++) {
    dotsEls.push(el("circle", { r: 1.8, fill: "#cfe3ff", opacity: 0, cx: 0, cy: 0 }, gTrail));
  }
  const trailFull = el("polyline", { fill: "none", stroke: "#a9c2e8",
    "stroke-opacity": .32, "stroke-width": 1.5, "stroke-linejoin": "round" }, gTrail);
  const trailHot = el("polyline", { fill: "none", stroke: "#57d7ff",
    "stroke-opacity": .9, "stroke-width": 2.4, "stroke-linecap": "round",
    "stroke-linejoin": "round", filter: "url(#glow)" }, gTrail);

  // forecast layer
  const ellipseEls = F.map((p, i) => el("polygon", {
    points: p.ellipse.map(q => px(q).join(",")).join(" "),
    fill: "#c9a0ff", "fill-opacity": .055, stroke: "#c9a0ff",
    "stroke-opacity": .28, "stroke-width": 1, visibility: "hidden",
  }, gForecast));
  const fPath = el("polyline", { fill: "none", stroke: "#c9a0ff",
    "stroke-width": 2, "stroke-dasharray": "7 6", "stroke-opacity": .95,
    "stroke-linejoin": "round", visibility: "hidden" }, gForecast);
  const diamondEls = F.map(() => el("rect", { width: 8.4, height: 8.4,
    fill: "#0d1324", stroke: "#c9a0ff", "stroke-width": 1.8,
    visibility: "hidden" }, gForecast));

  // current marker
  const markerPulse = el("circle", { r: 9, fill: "none", stroke: "#57d7ff",
    "stroke-width": 2, class: "marker-pulse" }, gMarker);
  const markerRing = el("circle", { r: 7.4, fill: "rgba(87,215,255,.18)",
    stroke: "#57d7ff", "stroke-width": 1.6, filter: "url(#glow)" }, gMarker);
  const markerCore = el("circle", { r: 3.4, fill: "#ffffff" }, gMarker);

  // ---------- legend overlay ----------
  {
    const list = $("legendList");
    for (const r of data.regions) {
      const li = document.createElement("li");
      li.innerHTML = `<span class="lg-code" style="color:${r.color};border:1px solid ${r.color}55;background:${r.color}18">${r.code}</span>` +
        `<span><span class="lg-name">${r.name}</span> — ${r.desc}</span>`;
      list.appendChild(li);
    }
    $("infoBtn").addEventListener("click", () => $("legendOverlay").hidden = !$("legendOverlay").hidden);
    $("legendClose").addEventListener("click", () => $("legendOverlay").hidden = true);
  }

  // ---------- side panels ----------
  const gasRowEls = {};
  {
    const wrap = $("gasRows");
    for (const g of GAS_META) {
      const row = document.createElement("div");
      row.className = "gas-row";
      row.innerHTML = `<span class="gas-name" style="color:${g.color}">${g.label}</span>` +
        `<span class="gas-val" id="val_${g.key}">–</span>` +
        `<span class="gas-delta" id="delta_${g.key}">–</span>`;
      wrap.appendChild(row);
      gasRowEls[g.key] = { val: row.querySelector(`#val_${g.key}`), delta: row.querySelector(`#delta_${g.key}`) };
    }
    const bt = data.forecast.backtest;
    $("modelChip").textContent =
      `${data.forecast.model_short} \u00b7 backtest MAPE C\u2082H\u2084 ${bt.c2h4.model_mape}% ` +
      `(persistence ${bt.c2h4.persistence_mape}%)`;
  }
  {
    // probability bars for the final forecast step
    const probs = Object.entries(data.forecast.final_region_probs)
      .sort((a, b) => b[1] - a[1]).slice(0, 3);
    const wrap = $("probBars");
    for (const [code, p] of probs) {
      const color = (regionByCode[code] || {}).color || "#8b98b4";
      const row = document.createElement("div");
      row.className = "prob-row";
      row.innerHTML = `<span class="prob-code" style="color:${color}">${code}</span>` +
        `<span class="prob-track"><span class="prob-fill" style="width:0;background:${color}"></span></span>` +
        `<span class="prob-pct">${Math.round(p * 100)}%</span>`;
      wrap.appendChild(row);
      row.querySelector(".prob-fill").dataset.w = (p * 100).toFixed(1) + "%";
    }
    const endD = F[F.length - 1].date;
    $("probHorizon").textContent = "by " + fmtDate(Date.UTC(...endD.split("-").map((v, i) => i === 1 ? +v - 1 : +v))).slice(3);
  }

  // ---------- timeline ----------
  const scrubber = $("scrubber");
  scrubber.max = TOTAL;
  {
    const tl = $("timeline");
    tl.style.margin = "0 14px 0 46px";      // align with trend-chart plot area
    const segs = $("tlSegments");
    // risk-based history segments
    const bounds = [];
    let cur = S[0].risk, from = 0;
    for (let i = 1; i < N; i++) {
      if (S[i].risk !== cur) { bounds.push([from, S[i].days, cur]); cur = S[i].risk; from = S[i].days; }
    }
    bounds.push([from, HIST_END, cur]);
    for (const [a, b, risk] of bounds) {
      const d = document.createElement("div");
      d.className = "seg";
      d.style.left = (a / TOTAL * 100) + "%";
      d.style.width = ((b - a) / TOTAL * 100) + "%";
      d.style.background = RISK_COLORS[risk];
      d.style.opacity = .55;
      segs.appendChild(d);
    }
    const fseg = document.createElement("div");
    fseg.className = "seg";
    fseg.style.left = (HIST_END / TOTAL * 100) + "%";
    fseg.style.width = ((TOTAL - HIST_END) / TOTAL * 100) + "%";
    fseg.style.background = "repeating-linear-gradient(45deg,#c9a0ff 0 4px,#c9a0ff55 4px 8px)";
    fseg.style.opacity = .5;
    segs.appendChild(fseg);

    const ev = $("tlEvents");
    for (const e of data.events) {
      const d = document.createElement("div");
      d.className = "tl-event" + (e.kind === "forecast" ? " forecast" : "");
      d.style.left = (e.days / TOTAL * 100) + "%";
      d.title = `${e.label} \u00b7 ${e.date}`;
      ev.appendChild(d);
    }

    const years = $("tlYears");
    const y0 = new Date(startMs).getUTCFullYear();
    const yEnd = new Date(dayToMs(TOTAL)).getUTCFullYear();
    for (let y = y0; y <= yEnd; y++) {
      const ms = Date.UTC(y, 0, 1);
      const dDays = (ms - startMs) / 86400000;
      if (dDays < -20 || dDays > TOTAL) continue;
      const sp = document.createElement("span");
      sp.textContent = y;
      sp.style.left = (Math.max(dDays, 0) / TOTAL * 100) + "%";
      years.appendChild(sp);
    }
  }

  // ---------- trend chart ----------
  const trendSvg = $("trendSvg");
  const CH = { PADL: 46, PADR: 14, PADT: 10, PADB: 6 };
  let chart = null;   // {w,h,xs,ys,cursor,dots}
  const yMaxData = Math.max(
    ...S.flatMap(s => GAS_META.map(g => s.gases[g.key])),
    ...F.flatMap(p => GAS_META.map(g => p.gases[g.key].hi)));

  function buildChart() {
    trendSvg.innerHTML = "";
    const w = trendSvg.clientWidth || 900;
    const h = trendSvg.clientHeight || 108;
    trendSvg.setAttribute("viewBox", `0 0 ${w} ${h}`);
    const x = d => CH.PADL + d / TOTAL * (w - CH.PADL - CH.PADR);
    const yLo = 0.13, yHi = yMaxData * 1.4;
    const y = v => {
      const f = (Math.log10(Math.max(v, yLo)) - Math.log10(yLo)) / (Math.log10(yHi) - Math.log10(yLo));
      return h - CH.PADB - f * (h - CH.PADT - CH.PADB);
    };

    // forecast zone
    el("rect", { x: x(HIST_END), y: CH.PADT - 6, width: x(TOTAL) - x(HIST_END),
      height: h - CH.PADT - CH.PADB + 6, fill: "#c9a0ff", "fill-opacity": .05 }, trendSvg);

    // horizontal log gridlines
    for (const v of [1, 10, 100]) {
      el("line", { x1: CH.PADL, x2: w - CH.PADR, y1: y(v), y2: y(v),
        stroke: "#ffffff", "stroke-opacity": .06 }, trendSvg);
      const lab = el("text", { x: CH.PADL - 7, y: y(v) + 3, fill: "#5b6880",
        "font-size": 9.5, "text-anchor": "end", "font-family": "var(--mono)" }, trendSvg);
      lab.textContent = v;
    }
    const unit = el("text", { x: CH.PADL - 7, y: CH.PADT + 1, fill: "#5b6880",
      "font-size": 9, "text-anchor": "end", "font-family": "var(--mono)" }, trendSvg);
    unit.textContent = "ppm";

    // year gridlines (ties chart to the scrubber below)
    const y0 = new Date(startMs).getUTCFullYear() + 1;
    for (let yr = y0; ; yr++) {
      const dDays = (Date.UTC(yr, 0, 1) - startMs) / 86400000;
      if (dDays > TOTAL) break;
      el("line", { x1: x(dDays), x2: x(dDays), y1: CH.PADT - 4, y2: h - CH.PADB,
        stroke: "#ffffff", "stroke-opacity": .045 }, trendSvg);
    }

    for (const g of GAS_META) {
      // 80% band over the forecast
      const lastV = S[N - 1].gases[g.key];
      const hiPts = [[HIST_END, lastV], ...F.map(p => [p.days, p.gases[g.key].hi])];
      const loPts = [[HIST_END, lastV], ...F.map(p => [p.days, p.gases[g.key].lo])].reverse();
      el("polygon", { points: [...hiPts, ...loPts].map(([d, v]) => `${x(d)},${y(v)}`).join(" "),
        fill: g.color, "fill-opacity": .09 }, trendSvg);
      // history line
      el("polyline", { points: S.map(s => `${x(s.days)},${y(s.gases[g.key])}`).join(" "),
        fill: "none", stroke: g.color, "stroke-width": 1.6, "stroke-opacity": .9,
        "stroke-linejoin": "round" }, trendSvg);
      // forecast mean, dashed
      el("polyline", { points: [[HIST_END, lastV], ...F.map(p => [p.days, p.gases[g.key].mean])]
          .map(([d, v]) => `${x(d)},${y(v)}`).join(" "),
        fill: "none", stroke: g.color, "stroke-width": 1.5, "stroke-opacity": .85,
        "stroke-dasharray": "5 5" }, trendSvg);
    }

    // legend
    let lx = w - CH.PADR - 4;
    for (const g of [...GAS_META].reverse()) {
      const t = el("text", { x: lx, y: CH.PADT + 2, fill: g.color, "font-size": 10.5,
        "font-weight": 700, "text-anchor": "end", "font-family": "var(--mono)" }, trendSvg);
      t.textContent = g.label;
      lx -= t.getComputedTextLength ? t.getComputedTextLength() + 14 : 46;
    }

    const cursor = el("line", { y1: CH.PADT - 4, y2: h - CH.PADB, stroke: "#e7edf8",
      "stroke-opacity": .55, "stroke-width": 1 }, trendSvg);
    const dots = {};
    for (const g of GAS_META) {
      dots[g.key] = el("circle", { r: 3, fill: g.color, stroke: "#0a0f1e", "stroke-width": 1.2 }, trendSvg);
    }
    chart = { x, y, cursor, dots };
  }

  // ---------- shared interpolation helpers ----------
  const lerp = (a, b, f) => a + (b - a) * f;
  function histPos(t) {
    const idx = Math.min(Math.floor(t / STEP), N - 1);
    const f = idx >= N - 1 ? 0 : (t - S[idx].days) / STEP;
    const a = S[idx], b = S[Math.min(idx + 1, N - 1)];
    return { idx, xy: [lerp(a.xy[0], b.xy[0], f), lerp(a.xy[1], b.xy[1], f)] };
  }
  function forecastPos(t) {
    const nodes = [[HIST_END, S[N - 1].xy], ...F.map(p => [p.days, p.xy])];
    const seg = Math.min((t - HIST_END) / STEP, F.length - 1e-9);
    const i0 = Math.floor(seg), f = seg - i0;
    const a = nodes[i0][1], b = nodes[Math.min(i0 + 1, nodes.length - 1)][1];
    return { fi: Math.min(Math.max(Math.ceil(seg), 1), F.length) - 1,
             xy: [lerp(a[0], b[0], f), lerp(a[1], b[1], f)] };
  }
  function gasAt(t, key) {
    if (t <= HIST_END) {
      const { idx } = histPos(t);
      return S[idx].gases[key];
    }
    const { fi } = forecastPos(t);
    return F[fi].gases[key].mean;
  }

  // ---------- render ----------
  let lastRegion = null;
  let lastMode = null;

  function render(t) {
    t = Math.max(0, Math.min(t, TOTAL));
    const inForecast = t > HIST_END + 1e-6;

    // marker + trail
    const hp = histPos(Math.min(t, HIST_END));
    const shownIdx = hp.idx;
    const head = inForecast ? forecastPos(t).xy : hp.xy;
    const [mx, my] = px(head);
    for (const c of [markerPulse, markerRing, markerCore]) {
      c.setAttribute("cx", mx); c.setAttribute("cy", my);
    }
    const trailPts = [];
    for (let i = 0; i <= shownIdx; i++) {
      const p = px(S[i].xy);
      trailPts.push(p);
      dotsEls[i].setAttribute("cx", p[0]);
      dotsEls[i].setAttribute("cy", p[1]);
      dotsEls[i].setAttribute("opacity", .28);
    }
    for (let i = shownIdx + 1; i < N; i++) dotsEls[i].setAttribute("opacity", 0);
    if (!inForecast) trailPts.push([mx, my]);
    else trailPts.push(px(S[N - 1].xy));
    trailFull.setAttribute("points", trailPts.map(p => p.join(",")).join(" "));
    const hotStart = Math.max(0, trailPts.length - 9);
    trailHot.setAttribute("points", trailPts.slice(hotStart).map(p => p.join(",")).join(" "));

    // marker colors switch in forecast
    const mc = inForecast ? "#c9a0ff" : "#57d7ff";
    markerPulse.setAttribute("stroke", mc);
    markerRing.setAttribute("stroke", mc);
    markerRing.setAttribute("fill", inForecast ? "rgba(201,160,255,.18)" : "rgba(87,215,255,.18)");

    // forecast layer reveal
    let fi = -1;
    if (inForecast) {
      const fp = forecastPos(t);
      fi = fp.fi;
      const nodes = [px(S[N - 1].xy)];
      for (let i = 0; i <= fi; i++) if (F[i].days <= t) nodes.push(px(F[i].xy));
      nodes.push([mx, my]);
      fPath.setAttribute("points", nodes.map(p => p.join(",")).join(" "));
      fPath.setAttribute("visibility", "visible");
    } else {
      fPath.setAttribute("visibility", "hidden");
    }
    F.forEach((p, i) => {
      const revealed = inForecast && p.days <= t + 1e-6;
      diamondEls[i].setAttribute("visibility", revealed ? "visible" : "hidden");
      if (revealed) {
        const q = px(p.xy);
        diamondEls[i].setAttribute("transform", `translate(${q[0]},${q[1]}) rotate(45) translate(-4.2,-4.2)`);
      }
      const showEll = revealed && ((i + 1) % 2 === 0);
      ellipseEls[i].setAttribute("visibility", showEll ? "visible" : "hidden");
    });

    // status panels
    const s = S[shownIdx];
    const modeAI = inForecast;
    if (modeAI !== lastMode) {
      $("aiBadge").hidden = !modeAI;
      const chip = $("modeChip");
      chip.textContent = modeAI ? "AI forecast" : "History";
      chip.classList.toggle("ai", modeAI);
      $("forecastBlock").hidden = !modeAI;
      if (modeAI) {
        for (const f of document.querySelectorAll(".prob-fill")) f.style.width = f.dataset.w;
      } else {
        for (const f of document.querySelectorAll(".prob-fill")) f.style.width = 0;
      }
      lastMode = modeAI;
    }

    let regionCode, regionName, regionDesc;
    if (!modeAI) {
      regionCode = s.region;
      const r = regionByCode[regionCode];
      regionName = r.name; regionDesc = r.desc;
      $("statusDate").textContent = fmtDate(dayToMs(t));
      $("phaseLabel").textContent = s.phase_name;
      $("interpText").textContent = s.interp;
      $("dockPhase").textContent = s.phase_name;
    } else {
      const p = F[fi];
      regionCode = p.region_mode;
      const r = regionByCode[regionCode];
      const prob = Math.round((p.region_probs[regionCode] || 0) * 100);
      regionName = `${r.name}`;
      regionDesc = `Most likely region at this step (${prob}% of simulated trajectories). ${r.desc}`;
      $("statusDate").textContent = fmtDate(dayToMs(t));
      $("phaseLabel").textContent = `Projected \u00b7 step +${p.h} of ${F.length}`;
      $("interpText").textContent = data.forecast.summary;
      $("dockPhase").textContent = `AI forecast \u00b7 ${data.forecast.horizon_weeks}-week projection`;
    }
    $("regionCode").textContent = regionCode;
    const rc = regionByCode[regionCode].color;
    const rcEl = $("regionCode");
    rcEl.style.color = rc; rcEl.style.borderColor = rc + "66"; rcEl.style.background = rc + "14";
    $("regionName").textContent = regionName;
    $("regionDesc").textContent = regionDesc;

    const rb = $("riskBadge");
    rb.textContent = s.risk_name + (modeAI ? " \u00b7 projected" : "");
    rb.dataset.risk = s.risk;

    // gas rows
    for (const g of GAS_META) {
      const cell = gasRowEls[g.key];
      if (!modeAI) {
        const v = s.gases[g.key];
        cell.val.textContent = fmtPpm(v);
        const back = shownIdx - 6;
        if (back >= 0 && S[back].gases[g.key] > 0) {
          const d = (v / S[back].gases[g.key] - 1) * 100;
          cell.delta.textContent = `${d >= 0 ? "+" : ""}${Math.round(d)}% /12wk`;
          cell.delta.className = "gas-delta" + (d > 40 ? " hot" : d > 15 ? " up" : "");
        } else { cell.delta.textContent = "\u2013"; cell.delta.className = "gas-delta"; }
      } else {
        const gp = F[fi].gases[g.key];
        cell.val.innerHTML = `${fmtPpm(gp.mean)}<span class="pm">\u00b1${fmtPpm((gp.hi - gp.lo) / 2)}</span>`;
        cell.delta.textContent = "80% PI";
        cell.delta.className = "gas-delta";
      }
    }
    $("gasFoot").textContent = modeAI
      ? `Forecast for ${F[fi].date} \u00b7 medians with 80% intervals`
      : `H\u2082 ${fmtPpm(s.gases.h2)} \u00b7 C\u2082H\u2086 ${fmtPpm(s.gases.c2h6)} \u00b7 CO ${fmtPpm(s.gases.co)} \u00b7 CO\u2082 ${fmtPpm(s.gases.co2)} ppm`;

    // region highlight + flash
    for (const [code, node] of Object.entries(regionPolyEls)) {
      node.classList.toggle("current", code === regionCode);
    }
    if (regionCode !== lastRegion) {
      if (lastRegion !== null) {
        const node = regionPolyEls[regionCode];
        node.classList.remove("flash");
        void node.getBoundingClientRect();
        node.classList.add("flash");
      }
      lastRegion = regionCode;
    }

    // timeline + dock
    scrubber.value = t;
    $("tlVeil").style.left = (t / TOTAL * 100) + "%";
    $("dockDate").textContent = fmtDate(dayToMs(t));

    // chart cursor
    if (chart) {
      const cx = chart.x(t);
      chart.cursor.setAttribute("x1", cx);
      chart.cursor.setAttribute("x2", cx);
      for (const g of GAS_META) {
        chart.dots[g.key].setAttribute("cx", cx);
        chart.dots[g.key].setAttribute("cy", chart.y(gasAt(t, g.key)));
      }
    }
  }

  // ---------- playback ----------
  const state = { t: 0, playing: false, speed: 1, lastTs: null, holdUntil: 0, heldOnce: false };
  const BASE_RATE = 37.5;            // days per real second at 1x (history)
  const FORECAST_FACTOR = 0.32;      // slow down through the projection

  function setPlaying(p) {
    state.playing = p;
    $("playIcon").hidden = p;
    $("pauseIcon").hidden = !p;
    $("playBtn").setAttribute("aria-label", p ? "Pause" : "Play");
    if (p) $("playHint").classList.add("gone");
    state.lastTs = null;
  }

  function tick(ts) {
    requestAnimationFrame(tick);
    if (!state.playing) { state.lastTs = ts; return; }
    if (state.lastTs === null) { state.lastTs = ts; return; }
    const dt = Math.min((ts - state.lastTs) / 1000, 0.1);
    state.lastTs = ts;
    if (ts < state.holdUntil) { render(state.t); return; }

    const rate = BASE_RATE * state.speed * (state.t >= HIST_END ? FORECAST_FACTOR : 1);
    let next = state.t + rate * dt;

    if (state.t < HIST_END && next >= HIST_END && !state.heldOnce) {
      next = HIST_END + 1e-3;        // land exactly on the handoff
      state.holdUntil = ts + 750;
      state.heldOnce = true;
    }
    if (next >= TOTAL) { next = TOTAL; setPlaying(false); }
    state.t = next;
    render(state.t);
  }

  $("playBtn").addEventListener("click", () => {
    if (!state.playing && state.t >= TOTAL - 1e-6) { state.t = 0; state.heldOnce = false; }
    setPlaying(!state.playing);
  });
  $("restartBtn").addEventListener("click", () => {
    state.t = 0; state.heldOnce = false; state.holdUntil = 0;
    setPlaying(false);
    render(0);
  });
  for (const b of document.querySelectorAll(".speed-btn")) {
    b.addEventListener("click", () => {
      state.speed = +b.dataset.speed;
      for (const o of document.querySelectorAll(".speed-btn")) o.classList.toggle("active", o === b);
    });
  }
  scrubber.addEventListener("input", () => {
    state.t = +scrubber.value;
    if (state.t < HIST_END) state.heldOnce = false;
    state.holdUntil = 0;
    render(state.t);
  });
  window.addEventListener("keydown", e => {
    if (e.code === "Space" && !e.target.closest("input,button")) {
      e.preventDefault();
      $("playBtn").click();
    }
  });
  window.addEventListener("resize", () => { buildChart(); render(state.t); });

  // ---------- boot ----------
  document.title = data.meta.title + " \u00b7 " + data.meta.transformer_id;
  $("subtitle").textContent = data.meta.subtitle;
  $("assetId").textContent = data.meta.transformer_id;
  $("assetLine").textContent = data.meta.asset_line;
  $("synthBadge").textContent = data.meta.badge;

  buildChart();
  render(0);
  requestAnimationFrame(tick);
})();
