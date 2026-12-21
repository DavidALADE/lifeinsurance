/* Build plan section 22: the owner's dashboard. Reads ops-data/executive.json, written each night by
   engine/insurer/executive.py from the same monthly rows as the Company data page. Everything is set with
   textContent: no published value is ever treated as HTML. */
(function () {
  "use strict";
  var OPS = "https://raw.githubusercontent.com/DavidALADE/lifeinsurance/ops-data/";
  var SVG = "http://www.w3.org/2000/svg";
  var ICON = { on_track: "✓", watch: "!", act: "✕", too_early: "…", none: "–" };

  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined && text !== null) e.textContent = String(text);
    return e;
  }
  function sv(tag, attrs) {
    var e = document.createElementNS(SVG, tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }
  function money(v) {
    if (v === null || v === undefined) return "–";
    var a = Math.abs(v), s = v < 0 ? "−£" : "£";
    if (a >= 1e6) return s + (a / 1e6).toFixed(2) + "m";
    if (a >= 1e4) return s + Math.round(a / 1e3).toLocaleString("en-GB") + "k";
    return s + Math.round(a).toLocaleString("en-GB");
  }
  function fmt(v, unit, tileId) {
    if (v === null || v === undefined) return "–";
    if (unit === "text") return String(v);
    if (unit === "gbp") return money(v);
    if (unit === "share") return (v * 100).toFixed(1) + "%";
    if (unit === "ratio") return tileId === "solvency" ? Math.round(v * 100) + "%" : Number(v).toFixed(2);
    if (unit === "per_1000") return Number(v).toFixed(1) + " per 1,000";
    if (unit === "number") return Number(v).toLocaleString("en-GB");
    return Math.round(v).toLocaleString("en-GB");
  }
  function monthName(m) {
    if (!m) return "";
    var y = m.slice(1, 5), n = Number(m.slice(6, 8));
    return ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October",
      "November", "December"][n - 1] + " " + y;
  }

  function spark(trend) {
    var pts = trend.filter(function (p) { return typeof p.value === "number"; });
    var s = sv("svg", { viewBox: "0 0 120 32", class: "spark", "aria-hidden": "true", focusable: "false" });
    if (pts.length < 2) return s;
    var vals = pts.map(function (p) { return p.value; });
    var lo = Math.min.apply(null, vals), hi = Math.max.apply(null, vals);
    var span = hi - lo || 1;
    var d = pts.map(function (p, i) {
      var x = 2 + i * (116 / (pts.length - 1)), y = 29 - ((p.value - lo) / span) * 26;
      return (i ? "L" : "M") + x.toFixed(1) + " " + y.toFixed(1);
    }).join("");
    s.appendChild(sv("path", { d: d, fill: "none", stroke: "currentColor", "stroke-width": "2", "stroke-linejoin": "round" }));
    var last = d.split(/[ML]/).pop().split(" ");
    s.appendChild(sv("circle", { cx: last[0], cy: last[1], r: "3", fill: "currentColor" }));
    return s;
  }

  function change(t) {
    var v = t.headline.value, p = t.previous;
    if (typeof v !== "number" || typeof p !== "number") return null;
    var d = v - p;
    if (Math.abs(d) < 1e-9) return "No change since last month";
    var unit = t.headline.unit, txt;
    if (unit === "gbp") txt = money(Math.abs(d));
    else if (unit === "share") txt = (Math.abs(d) * 100).toFixed(1) + " points";
    else if (unit === "ratio" && t.id === "solvency") txt = Math.round(Math.abs(d) * 100) + " points";
    else if (unit === "per_1000") txt = Math.abs(d).toFixed(1);
    else if (unit === "ratio") txt = Math.abs(d).toFixed(2);
    else txt = Math.round(Math.abs(d)).toLocaleString("en-GB");
    if (/^0(\.0+)?( points)?$/.test(txt) || txt === "£0") return "No change since last month";
    return (d > 0 ? "Up " : "Down ") + txt + " since last month";
  }

  function tile(t) {
    var art = el("article", { class: "exec-tile status-" + t.status, "aria-labelledby": "t-" + t.id });
    var head = el("div", { class: "exec-head" });
    head.appendChild(el("h3", { id: "t-" + t.id }, t.title));
    var badge = el("span", { class: "exec-status" });
    badge.appendChild(el("span", { "aria-hidden": "true", class: "exec-icon" }, ICON[t.status]));
    badge.appendChild(document.createTextNode(t.status_label));
    head.appendChild(badge);
    art.appendChild(head);
    art.appendChild(el("p", { class: "exec-q muted" }, t.question));
    var val = el("p", { class: "exec-value" }, t.headline.unit === "count" && t.headline.of !== undefined
      ? t.headline.value + " of " + t.headline.of + " checks pass" : fmt(t.headline.value, t.headline.unit, t.id));
    art.appendChild(val);
    var row = el("div", { class: "exec-row" });
    var ch = change(t);
    row.appendChild(el("span", { class: "exec-change muted" }, ch || ""));
    row.appendChild(spark(t.trend));
    art.appendChild(row);
    art.appendChild(el("p", { class: "exec-why" }, t.why));
    if (t.extra && t.extra.length) {
      var ul = el("ul", { class: "exec-extra" });
      t.extra.forEach(function (x) {
        var li = el("li");
        li.appendChild(el("span", { class: "muted" }, x.label));
        li.appendChild(el("strong", {}, fmt(x.value, x.unit, t.id)));
        ul.appendChild(li);
      });
      art.appendChild(ul);
    }
    var det = el("details", { class: "exec-source" });
    det.appendChild(el("summary", {}, "Where this comes from"));
    var dl = el("dl");
    [["Source", t.source], ["Owner", t.owner], ["Refreshed", t.refresh], ["How it is checked", t.checked_by],
      ["Status rule", t.thresholds]].forEach(function (p) {
      dl.appendChild(el("dt", {}, p[0]));
      dl.appendChild(el("dd", {}, p[1]));
    });
    det.appendChild(dl);
    var tb = el("table", { class: "exec-trend" });
    tb.appendChild(el("caption", {}, "Last 12 months"));
    var body = el("tbody");
    t.trend.forEach(function (p) {
      var tr = el("tr");
      tr.appendChild(el("th", { scope: "row" }, monthName(p.month)));
      tr.appendChild(el("td", {}, fmt(p.value, t.headline.unit === "count" && t.headline.of !== undefined ? "count" : t.headline.unit, t.id)));
      body.appendChild(tr);
    });
    tb.appendChild(body);
    det.appendChild(tb);
    var link = el("a", { href: t.detail }, "See the detail");
    var p = el("p"); p.appendChild(link); det.appendChild(p);
    art.appendChild(det);
    return art;
  }

  function render(ex) {
    document.getElementById("as-of").textContent = "Simulated month: " + monthName(ex.month) + ". Refreshed on the night of " +
      ex.date + " (night " + ex.night + "). The company runs one simulated month each night.";
    var box = document.getElementById("exec-tiles");
    box.textContent = "";
    ex.tiles.forEach(function (t) { box.appendChild(tile(t)); });

    var ol = document.getElementById("data-path");
    ol.textContent = "";
    ex.data_path.forEach(function (s) {
      var li = el("li");
      li.appendChild(el("strong", {}, s.step));
      li.appendChild(el("span", {}, s.what));
      li.appendChild(el("span", { class: "muted small" }, s.where));
      ol.appendChild(li);
    });
    var tbody = document.querySelector("#data-stores tbody");
    tbody.textContent = "";
    ex.data_stores.forEach(function (s) {
      var tr = el("tr");
      tr.appendChild(el("th", { scope: "row" }, s.store));
      ["holds", "kept", "owner", "checked"].forEach(function (k) { tr.appendChild(el("td", {}, s[k])); });
      tbody.appendChild(tr);
    });
  }

  fetch(OPS + "executive.json", { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error(String(r.status)); return r.json(); })
    .then(render)
    .catch(function () {
      document.getElementById("as-of").textContent = "The latest night's numbers could not be loaded. Try again later.";
      document.getElementById("exec-tiles").textContent = "";
    });
})();
