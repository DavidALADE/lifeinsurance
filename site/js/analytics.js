/* Larkfield Life: the Company data page (build plan section 16).
 * Reads the nightly monthly dataset (ops-data/analytics.json), the five-year runs (data/analytics-projection.json) and
 * the gateway's checked commentary and live website totals (/api/analytics). Each part works on its own: if one
 * source can't be reached, the rest of the page still shows. Charts are drawn as SVG here, with no outside libraries. */
(function () {
  "use strict";
  var OPS = "https://raw.githubusercontent.com/DavidALADE/lifeinsurance/ops-data/";
  var GROUPS = [["headline", "Headlines"], ["business", "Business"], ["money", "Money"], ["risk", "Risk and customers"],
    ["ai", "AI operations"], ["collections", "Collections team"], ["credit", "Credit control team"],
    ["team", "Running the team"]];
  var GROUP_NAME = {}; GROUPS.forEach(function (g) { GROUP_NAME[g[0]] = g[1]; });
  var S = { nightly: null, projection: null, dict: [], byId: {}, group: "headline", month: null };

  function $(id) { return document.getElementById(id); }
  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }
  var SVG = "http://www.w3.org/2000/svg";
  function sv(tag, attrs) {
    var e = document.createElementNS(SVG, tag);
    for (var k in attrs || {}) e.setAttribute(k, attrs[k]);
    return e;
  }
  function getJSON(url) {
    return fetch(url, { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); });
  }

  function fmt(v, unit, short) {
    if (v === null || v === undefined || isNaN(v)) return "–";
    v = Number(v);
    if (unit === "gbp") {
      if (v !== 0 && Math.abs(v) < 1) return "£" + v.toFixed(4);
      if (short && Math.abs(v) >= 1e6) return "£" + (v / 1e6).toFixed(1) + "m";
      if (short && Math.abs(v) >= 1e3) return "£" + (Math.round(v / 100) / 10) + "k";
      return (v < 0 ? "−£" : "£") + Math.abs(v).toLocaleString("en-GB", { maximumFractionDigits: 0 });
    }
    if (unit === "share") return (Math.floor(v * 1000) / 10).toFixed(1) + "%";
    if (unit === "ratio") return v.toFixed(2);
    if (unit === "flag") return v ? "Yes" : "No";
    if (unit === "rate") return v.toFixed(1);
    return v.toLocaleString("en-GB", { maximumFractionDigits: 1 });
  }
  function monthLabel(m) {
    if (/^\d{4}-\d{2}-\d{2}$/.test(m || "")) return new Date(m + "T00:00:00Z").toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: "UTC" });
    var p = /M?(\d{4})-(\d{2})/.exec(m || "");
    if (!p) return m || "–";
    return new Date(Date.UTC(+p[1], +p[2] - 1, 1)).toLocaleString("en-GB", { month: "short", year: "numeric", timeZone: "UTC" });
  }

  function measures() {
    return S.dict.filter(function (m) { return S.group === "headline" ? m.headline : m.group === S.group; });
  }
  function nightlyRows() { return (S.nightly && S.nightly.rows) || []; }
  function rowFor(month) {
    var rows = nightlyRows();
    for (var i = 0; i < rows.length; i++) if (rows[i].month === month) return [rows[i], rows[i - 1] || null];
    return [null, null];
  }

  // ---- this month -------------------------------------------------------------------------------
  function renderMonthPicker() {
    var pick = $("month-pick"), rows = nightlyRows();
    pick.innerHTML = "";
    if (!rows.length) { pick.appendChild(el("option", {}, "No months yet")); return; }
    rows.slice().reverse().forEach(function (r) { pick.appendChild(el("option", { value: r.month }, monthLabel(r.month) + " (" + r.month + ")")); });
    pick.disabled = false;
    S.month = rows[rows.length - 1].month;
    pick.value = S.month;
    pick.addEventListener("change", function () { S.month = pick.value; renderTiles(); });
  }

  function renderTiles() {
    var box = $("tiles"); box.innerHTML = "";
    var pair = rowFor(S.month), r = pair[0], p = pair[1];
    if (!r) { box.appendChild(el("p", { "class": "muted" }, "The nightly results couldn't be loaded.")); return; }
    S.dict.filter(function (m) { return m.headline; }).forEach(function (m) {
      var t = el("div", { "class": "tile" });
      t.appendChild(el("div", { "class": "tile-label" }, m.label));
      t.appendChild(el("div", { "class": "tile-value" }, fmt(r[m.id], m.unit)));
      var sub = "";
      if (p && typeof p[m.id] === "number" && typeof r[m.id] === "number") {
        var d = r[m.id] - p[m.id];
        sub = d === 0 ? "Same as " + monthLabel(p.month) : (d > 0 ? "Up from " : "Down from ") + fmt(p[m.id], m.unit) + " in " + monthLabel(p.month);
      } else sub = monthLabel(r.month);
      t.appendChild(el("div", { "class": "tile-sub" }, sub));
      box.appendChild(t);
    });
  }

  function renderReconciliation() {
    var box = $("reconciliation"); box.innerHTML = "";
    var checks = (S.nightly && S.nightly.reconciliation) || [];
    if (!checks.length) return;
    var failed = checks.filter(function (c) { return !c.passed; });
    var p = el("p", { "class": failed.length ? "warn-text" : "" });
    p.textContent = failed.length ? "Tonight's dataset does not agree with the books on " + failed.length + " check(s): " +
      failed.map(function (c) { return c.check.replace(/_/g, " ") + " (" + c.detail + ")"; }).join("; ") + "."
      : "Tonight's dataset agrees with the books on all " + checks.length + " checks: applications, premiums, claims, policies in force, decisions and sign-offs. Night " +
        S.nightly.night + ", " + S.nightly.date + ".";
    box.appendChild(p);
  }

  function renderCommentary(c) {
    var box = $("commentary-body"); box.innerHTML = ""; box.className = "";
    var rules = S.nightly && S.nightly.commentary_rules;
    if (!c && !rules) { box.className = "muted"; box.textContent = "Not available yet."; return; }
    var text = c ? c.text : rules;
    box.appendChild(el("p", {}, text));
    var how = el("p", { "class": "muted small-print" });
    if (c && c.source === "ai") {
      how.textContent = "Written by Gemma (AI) about " + c.month + ". Every number in it was checked against the dataset by a fixed rule, and Qwen (a second AI from a different company) agreed it is faithful to the figures.";
    } else if (c) {
      var why = c.rejected ? (c.number_check && c.number_check.passed === false
        ? "the AI draft quoted " + (c.number_check.unknown_numbers || []).join(", ") + ", which is not in the dataset"
        : "the checker didn't agree with the AI draft" + ((c.checker && c.checker.issues && c.checker.issues.length) ? " (" + c.checker.issues.join("; ") + ")" : ""))
        : ((c.checker && c.checker.reason) || "no AI draft");
      how.textContent = "Written by the published rules, because " + why + ".";
      if (c.rejected) {
        var d = el("details"); d.appendChild(el("summary", {}, "The rejected AI draft")); d.appendChild(el("p", {}, c.rejected));
        box.appendChild(how); box.appendChild(d); return;
      }
    } else how.textContent = "Written by the published rules (the AI commentary couldn't be loaded).";
    box.appendChild(how);
  }

  // ---- charts -----------------------------------------------------------------------------------
  function renderGroups() {
    var bar = $("groups"); bar.innerHTML = "";
    GROUPS.forEach(function (g) {
      var b = el("button", { type: "button", role: "tab", "aria-selected": String(S.group === g[0]), "class": "pill" + (S.group === g[0] ? " on" : "") }, g[1]);
      b.addEventListener("click", function () { S.group = g[0]; renderGroups(); renderCharts(); renderTable(); });
      bar.appendChild(b);
    });
  }

  function series(id) {
    var P = S.projection, months = P ? P.months : nightlyRows().map(function (r) { return r.month; });
    var night = {}; nightlyRows().forEach(function (r) { night[r.month] = r[id]; });
    return months.map(function (m, i) {
      return { month: m, actual: m in night ? night[m] : null, base: P ? P.base[id][i] : null,
        low: P ? P.band[id].low[i] : null, high: P ? P.band[id].high[i] : null };
    });
  }

  function nice(x) {  // a round top whose half is round too: 2, 4, 6, 8 or 10 times a power of ten
    var k = Math.pow(10, Math.floor(Math.log10(x))), f = x / k;
    return (f <= 2 ? 2 : f <= 4 ? 4 : f <= 6 ? 6 : f <= 8 ? 8 : 10) * k;
  }

  function chart(m, pts, opts) {
    opts = opts || {};
    var W = 340, H = 170, L = 46, R = 10, T = 10, B = 24;
    var vals = [];
    pts.forEach(function (p) { [p.actual, p.base, p.low, p.high].forEach(function (v) { if (typeof v === "number") vals.push(v); }); });
    var fig = el("figure", { "class": "chart" });
    fig.appendChild(el("figcaption", {}, m.label));
    if (!vals.length) { fig.appendChild(el("p", { "class": "muted" }, "No data yet.")); return fig; }
    var lo = Math.min.apply(null, vals.concat(m.unit === "share" ? [] : [0])), hi = Math.max.apply(null, vals);
    if (m.id === "solvency_ratio") lo = Math.min(lo, 1.5 * 0.9);
    var ticks;
    if (m.unit === "flag") { lo = 0; hi = 1; ticks = [0, 1]; }
    else if (lo >= 0 && m.unit !== "share" && m.unit !== "ratio") {
      // Whole-number style axes start at zero and end on a round number, so the middle tick is round too.
      lo = 0; hi = nice(Math.max(hi, m.unit === "count" ? 2 : 1)); ticks = [0, hi / 2, hi];
    } else {
      if (hi === lo) hi = lo + 1;
      var pad = (hi - lo) * 0.06; hi += pad; lo -= pad; ticks = [lo, (lo + hi) / 2, hi];
    }
    var n = pts.length, x = function (i) { return L + (n === 1 ? 0 : i * (W - L - R) / (n - 1)); };
    var y = function (v) { return T + (hi - v) * (H - T - B) / (hi - lo); };
    var s = sv("svg", { viewBox: "0 0 " + W + " " + H, role: "img", "aria-label": m.label + " by month" });
    // grid and axis labels (recessive)
    ticks.forEach(function (v) {
      s.appendChild(sv("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), "class": "grid" }));
      var t = sv("text", { x: L - 6, y: y(v) + 4, "text-anchor": "end", "class": "axis" }); t.textContent = fmt(v, m.unit, true); s.appendChild(t);
    });
    [0, Math.floor((n - 1) / 2), n - 1].forEach(function (i) {
      var t = sv("text", { x: x(i), y: H - 6, "text-anchor": i === 0 ? "start" : i === n - 1 ? "end" : "middle", "class": "axis" });
      t.textContent = monthLabel(pts[i].month); s.appendChild(t);
    });
    if (m.id === "solvency_ratio") {
      s.appendChild(sv("line", { x1: L, x2: W - R, y1: y(1.5), y2: y(1.5), "class": "floor" }));
      var ft = sv("text", { x: W - R, y: y(1.5) - 4, "text-anchor": "end", "class": "axis" }); ft.textContent = "Board's floor 1.5"; s.appendChild(ft);
    }
    function path(get) {
      var d = "", on = false;
      pts.forEach(function (p, i) { var v = get(p); if (typeof v === "number") { d += (on ? "L" : "M") + x(i).toFixed(1) + " " + y(v).toFixed(1); on = true; } else on = false; });
      return d;
    }
    if (!opts.noBand) {
      var up = "", down = "";
      pts.forEach(function (p, i) { if (typeof p.high === "number") up += (up ? "L" : "M") + x(i).toFixed(1) + " " + y(p.high).toFixed(1); });
      for (var i = pts.length - 1; i >= 0; i--) if (typeof pts[i].low === "number") down += "L" + x(i).toFixed(1) + " " + y(pts[i].low).toFixed(1);
      if (up) s.appendChild(sv("path", { d: up + down + "Z", "class": "band" }));
      s.appendChild(sv("path", { d: path(function (p) { return p.base; }), "class": "thin" }));
    }
    var now = -1; pts.forEach(function (p, i) { if (typeof p.actual === "number") now = i; });
    if (now >= 0 && !opts.noBand) s.appendChild(sv("line", { x1: x(now), x2: x(now), y1: T, y2: H - B, "class": "now" }));
    s.appendChild(sv("path", { d: path(function (p) { return p.actual; }), "class": "solid" }));
    if (now >= 0) s.appendChild(sv("circle", { cx: x(now), cy: y(pts[now].actual), r: 4, "class": "dot" }));
    // hover: crosshair and tooltip
    var cross = sv("line", { y1: T, y2: H - B, "class": "cross", visibility: "hidden" });
    s.appendChild(cross);
    var hit = sv("rect", { x: L, y: T, width: W - L - R, height: H - T - B, fill: "transparent" });
    s.appendChild(hit);
    var tip = el("div", { "class": "tip", role: "status" }); tip.hidden = true;
    function show(ev) {
      var r = s.getBoundingClientRect(), px = (ev.clientX - r.left) * W / r.width;
      var i = Math.max(0, Math.min(n - 1, Math.round((px - L) * (n - 1) / (W - L - R))));
      var p = pts[i];
      cross.setAttribute("x1", x(i)); cross.setAttribute("x2", x(i)); cross.setAttribute("visibility", "visible");
      var lines = [monthLabel(p.month)];
      if (typeof p.actual === "number") lines.push((opts.noBand ? "" : "So far: ") + fmt(p.actual, m.unit));
      if (typeof p.base === "number") lines.push("Five-year run: " + fmt(p.base, m.unit));
      if (typeof p.low === "number") lines.push("Seeds: " + fmt(p.low, m.unit) + " to " + fmt(p.high, m.unit));
      tip.textContent = lines.join("\n"); tip.hidden = false;
      tip.style.left = Math.min(r.width - 150, Math.max(0, (x(i) / W) * r.width + 8)) + "px";
    }
    hit.addEventListener("mousemove", show);
    hit.addEventListener("mouseleave", function () { tip.hidden = true; cross.setAttribute("visibility", "hidden"); });
    var wrap = el("div", { "class": "chart-wrap" }); wrap.appendChild(s); wrap.appendChild(tip);
    fig.appendChild(wrap);
    var last = now >= 0 ? pts[now] : null, end = pts[pts.length - 1];
    var note = el("p", { "class": "chart-note" });
    note.textContent = opts.noBand ? (m.definition || "") : ((last ? "So far " + fmt(last.actual, m.unit) + " (" + monthLabel(last.month) + ")" : "No nightly months yet") +
      (typeof end.base === "number" ? "; five-year run ends at " + fmt(end.base, m.unit) + " (seeds " + fmt(end.low, m.unit) + " to " + fmt(end.high, m.unit) + ")." : "."));
    fig.appendChild(note);
    if (!opts.noBand) { var d = el("details"); d.appendChild(el("summary", {}, "Definition")); d.appendChild(el("p", {}, m.definition + " Source: " + m.source + ".")); fig.appendChild(d); }
    return fig;
  }

  function renderCharts() {
    var grid = $("chart-grid"); grid.innerHTML = "";
    if (!S.dict.length) { grid.appendChild(el("p", { "class": "muted" }, "The data couldn't be loaded.")); return; }
    measures().forEach(function (m) { grid.appendChild(chart(m, series(m.id))); });
  }

  function renderTable() {
    var t = $("group-table"), ms = measures(), rows = nightlyRows();
    t.tHead.innerHTML = ""; t.tBodies[0].innerHTML = "";
    var hr = el("tr"); hr.appendChild(el("th", {}, "Month")); ms.forEach(function (m) { hr.appendChild(el("th", {}, m.label)); }); t.tHead.appendChild(hr);
    rows.slice().reverse().forEach(function (r) {
      var tr = el("tr"); tr.appendChild(el("td", {}, monthLabel(r.month)));
      ms.forEach(function (m) { tr.appendChild(el("td", {}, fmt(r[m.id], m.unit))); });
      t.tBodies[0].appendChild(tr);
    });
  }

  function renderDictionary() {
    var tb = $("dictionary").tBodies[0]; tb.innerHTML = "";
    var UNIT = { count: "Count", gbp: "£", share: "Share (%)", ratio: "Ratio", rate: "Rate", flag: "Yes or no" };
    S.dict.forEach(function (m) {
      var tr = el("tr");
      [m.label, GROUP_NAME[m.group] || m.group, UNIT[m.unit] || m.unit, m.definition, m.source].forEach(function (v) { tr.appendChild(el("td", {}, v)); });
      tb.appendChild(tr);
    });
  }

  // ---- live website ------------------------------------------------------------------------------
  var LIVE = [["applications", "Applications", "count"], ["policies_issued", "Policies issued", "count"], ["messages", "Messages to customer service", "count"],
    ["claims", "Claims made", "count"], ["decisions", "Decisions recorded", "count"], ["ai_units", "AI units used (free allowance 10,000 a day)", "count"]];
  function renderLive(live) {
    var tiles = $("live-tiles"), grid = $("live-grid"); tiles.innerHTML = ""; grid.innerHTML = "";
    if (!live) { grid.appendChild(el("p", { "class": "muted" }, "The live website's figures couldn't be loaded.")); return; }
    var t = live.totals || {};
    [["Applications", t.applications], ["Policies issued", t.policies_issued], ["Decisions", t.decisions],
      ["Of which by AI", t.decisions_ai], ["AI spend", "£" + (live.cost_gbp || 0)]].forEach(function (x) {
      var d = el("div", { "class": "tile" }); d.appendChild(el("div", { "class": "tile-label" }, x[0] + " (last 90 days)"));
      d.appendChild(el("div", { "class": "tile-value" }, typeof x[1] === "number" ? x[1].toLocaleString("en-GB") : x[1])); tiles.appendChild(d);
    });
    var days = live.days || [];
    if (!days.length) { grid.appendChild(el("p", { "class": "muted" }, "No activity recorded yet.")); return; }
    LIVE.forEach(function (k) {
      var pts = days.map(function (d) { return { month: d.day, actual: d[k[0]] }; });
      grid.appendChild(chart({ id: k[0], label: k[1], unit: k[2], definition: "Per day, UTC." }, pts, { noBand: true }));
    });
  }

  // ---- load -------------------------------------------------------------------------------------
  renderGroups();
  var nightly = getJSON(OPS + "analytics.json").then(function (d) { S.nightly = d; }).catch(function () { S.nightly = null; });
  var proj = getJSON("data/analytics-projection.json").then(function (d) { S.projection = d; }).catch(function () { S.projection = null; });
  Promise.all([nightly, proj]).then(function () {
    S.dict = (S.nightly && S.nightly.dictionary) || (S.projection && S.projection.dictionary) || [];
    S.dict.forEach(function (m) { S.byId[m.id] = m; });
    renderMonthPicker(); renderTiles(); renderReconciliation(); renderCharts(); renderTable(); renderDictionary();
    return getJSON("data/gateway.json").then(function (c) { return getJSON(c.url + "/api/analytics"); })
      .then(function (a) { renderCommentary(a.commentary); renderLive(a.live); })
      .catch(function () { renderCommentary(null); renderLive(null); });
  });
})();
