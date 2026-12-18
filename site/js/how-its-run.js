/* Larkfield Life: the How it's run site (build plan section 9).
 * Reads data/how-its-run.json (org chart and model cards, built from the code), the live gateway (recent decisions,
 * records, replay, overnight checks, AI usage) and the nightly back office's published results (ops-data branch).
 * Every part degrades on its own: if one source can't be reached, the rest of the page still works. */
(function () {
  "use strict";
  var OPS = "https://raw.githubusercontent.com/DavidALADE/lifeinsurance/ops-data/";
  var gateway = null;

  function $(id) { return document.getElementById(id); }
  function esc(s) {
    return String(s === null || s === undefined ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function getJSON(url) {
    return fetch(url, { cache: "no-store" }).then(function (r) {
      if (!r.ok) throw new Error(String(r.status));
      return r.json();
    });
  }
  function api(path) { return gateway ? getJSON(gateway + path) : Promise.reject(new Error("no gateway")); }
  function gbp(n, dp) {
    if (n === null || n === undefined || isNaN(n)) return "–";
    return "£" + Number(n).toLocaleString("en-GB", { minimumFractionDigits: dp || 0, maximumFractionDigits: dp || 0 });
  }
  function pct(r) { return r === null || r === undefined ? "–" : Math.round(r * 100) + "%"; }
  function when(iso) {
    if (!iso) return "–";
    var d = new Date(iso);
    return isNaN(d) ? esc(iso) : d.toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }
  function words(key) {
    var s = String(key).replace(/_gbp$/, " (£)").replace(/_/g, " ");
    return s.charAt(0).toUpperCase() + s.slice(1);
  }
  function plain(code) { return code === null || code === undefined ? "–" : esc(String(code).replace(/_/g, " ").toLowerCase()); }

  // ---- organisation and model cards ---------------------------------------------------------
  var LINE = { first_line: "First: does the work", second_line: "Second: checks the work" };

  function renderOrg(d) {
    $("org").querySelector("tbody").innerHTML = d.agents.map(function (a) {
      var line = a.agent === "internal_audit" ? "Third: audits both" : LINE[a.line_of_defence];
      return "<tr><td><a href=\"" + esc(a.code) + "\">" + esc(a.title) + "</a></td><td>" + esc(a.job) + "</td><td>" +
        esc(a.accountable) + "</td><td>" + esc(line) + "</td><td>" + esc(a.version) + (a.can_use_ai ? " <span class=\"tag\">can use AI</span>" : "") + "</td></tr>";
    }).join("");
    $("org-models").textContent = "Live models on the website: " + d.models.staff + " for working agents, " + d.models.checker +
      " for independent checks. Versions are read from the code each time this page is built.";
  }

  function link(url, text) { return "<a href=\"" + esc(url) + "\">" + esc(text) + "</a>"; }
  function file(url) { return url.split("/main/")[1] || url; }

  function renderCards(d) {
    $("cards").innerHTML = d.cards.map(function (c) {
      var src = c.sources.map(function (k) { return "<li>" + link(d.sources[k].url, d.sources[k].name) + "</li>"; }).join("");
      var list = function (xs) { return "<ul>" + xs.map(function (x) { return "<li>" + esc(x) + "</li>"; }).join("") + "</ul>"; };
      return "<details class=\"model-card\" id=\"card-" + esc(c.id) + "\"><summary><span>" + esc(c.name) + "</span><span class=\"muted\"> " +
        esc(c.version) + "</span></summary>" +
        "<p>" + esc(c.purpose) + "</p><dl class=\"review\">" +
        "<dt>Served by</dt><dd>" + esc(c.served_by) + "</dd>" +
        "<dt>Reads</dt><dd>" + list(c.inputs) + "</dd>" +
        "<dt>Data sources</dt><dd>" + (src ? "<ul>" + src + "</ul>" : "None beyond what the visitor enters") + "</dd>" +
        "<dt>Assumes</dt><dd>" + list(c.assumptions) + "</dd>" +
        "<dt>Limits</dt><dd>" + list(c.limits) + "</dd>" +
        "<dt>Person in the loop</dt><dd>" + esc(c.human) + "</dd>" +
        "<dt>Code</dt><dd>" + c.code.map(function (u) { return link(u, file(u)); }).join("<br>") + "</dd>" +
        "<dt>Tests and evidence</dt><dd>" + c.tests.map(function (u) { return link(u, file(u)); }).join("<br>") + "</dd>" +
        "<dt>Validation report</dt><dd>" + (c.validation ? link(c.validation, file(c.validation)) : esc(d.validation_note)) + "</dd></dl></details>";
    }).join("");
    if (location.hash.indexOf("#card-") === 0 && $(location.hash.slice(1))) $(location.hash.slice(1)).open = true;
  }

  // ---- decisions ------------------------------------------------------------------------------
  var KIND = { underwriting: "Application decision", onboarding: "Policy set-up", customer_contact: "Customer message",
    claim: "Claim", closure: "Policy ended" };
  var BY = { simulated_human: "simulated reviewer", visitor: "visitor played the reviewer", waiting: "waiting for sign-off" };

  function outcomeOf(i) {
    var s = i.summary || {};
    switch (i.kind) {
      case "underwriting": return (s.cover ? gbp(s.cover) + " over " + s.term + " years: " : "") + plain(s.outcome);
      case "onboarding": return s.issued ? "Policy issued" : "Not issued: " + plain((s.checks || [])[0]);
      case "customer_contact": return plain(s.intent) + (s.vulnerable ? ", may need extra care" : "") + " (" + plain(s.served_by) + ")";
      case "claim": return s.decision ? plain(s.decision) + (s.amount_gbp !== null ? ", " + gbp(s.amount_gbp, 2) : "") : plain(s.stage);
      case "closure": return plain(s.type) + (s.refund_gbp ? ", refund " + gbp(s.refund_gbp, 2) : "") + (s.demonstration ? " (demonstration control)" : "");
    }
    return "";
  }

  function renderFeed(items) {
    $("feed-status").textContent = items.length ? "" : "No decisions yet. Get a quote and apply on the website, and yours will appear here.";
    $("feed").querySelector("tbody").innerHTML = items.map(function (i, n) {
      var so = i.sign_off ? plain(i.sign_off.gate) + ": " + esc(BY[i.sign_off.by] || i.sign_off.by) : "None needed";
      return "<tr><td data-label=\"When\">" + when(i.at) + "</td><td data-label=\"What\">" + esc(KIND[i.kind] || i.kind) + (i.policy ? "<br><span class=\"muted small\">" + esc(i.policy) + "</span>" : "") +
        "</td><td data-label=\"Outcome\">" + outcomeOf(i) + "</td><td data-label=\"Person in the loop\">" + so + "</td><td>" +
        (i.record ? "<button class=\"btn small secondary\" data-n=\"" + n + "\">Open record</button>" : "") + "</td></tr>";
    }).join("");
    Array.prototype.forEach.call($("feed").querySelectorAll("button[data-n]"), function (b) {
      b.addEventListener("click", function () { openRecord(items[Number(b.getAttribute("data-n"))]); });
    });
  }

  // A record, shown as nested lists so it can be read without knowing JSON.
  function show(v) {
    if (v === null || v === undefined || v === "") return "<span class=\"muted\">–</span>";
    if (typeof v === "boolean") return v ? "Yes" : "No";
    if (Array.isArray(v)) {
      if (!v.length) return "<span class=\"muted\">none</span>";
      if (v.every(function (x) { return typeof x !== "object" || x === null; })) return esc(v.join(", "));
      return "<ol>" + v.map(function (x) { return "<li>" + show(x) + "</li>"; }).join("") + "</ol>";
    }
    if (typeof v === "object") {
      return "<dl class=\"record-dl\">" + Object.keys(v).map(function (k) {
        return "<dt>" + esc(words(k)) + "</dt><dd>" + show(v[k]) + "</dd>";
      }).join("") + "</dl>";
    }
    return esc(v);
  }

  function openRecord(item) {
    var box = $("record");
    box.hidden = false;
    box.innerHTML = "<p class=\"waiting\"><span class=\"spinner\"></span> Loading the record…</p>";
    api(item.record).then(function (rec) {
      var head = "<h3>" + esc(KIND[item.kind] || "Record") + " " + esc(rec.id || "") + "</h3>";
      var tools = "<div class=\"actions\">";
      if (item.replay) tools += "<button class=\"btn small\" id=\"replay\">Rerun against the current manual</button>";
      if (item.ai) tools += "<button class=\"btn small secondary\" id=\"ai-rec\">Show the AI reading</button>";
      tools += "<a class=\"btn small secondary\" href=\"" + esc(gateway + item.record) + "\">Raw record (JSON)</a></div>";
      box.innerHTML = head + tools + "<div id=\"replay-out\"></div>" + show(rec);
      if ($("replay")) $("replay").addEventListener("click", function () {
        api(item.replay).then(function (r) {
          $("replay-out").innerHTML = "<p class=\"note\">" + (r.matches
            ? "Rerun with manual " + esc(r.manual_version) + ": <strong>same decision</strong>."
            : "Rerun with manual " + esc(r.manual_version) + ": <strong>different decision</strong>. The manual has changed since; both are shown below.") + "</p>" +
            (r.matches ? "" : show({ recorded: r.recorded, rerun: r.replayed }));
        }).catch(function () { $("replay-out").innerHTML = "<p class=\"note\">The rerun couldn't be reached just now.</p>"; });
      });
      if ($("ai-rec")) $("ai-rec").addEventListener("click", function () {
        api(item.ai).then(function (r) { $("replay-out").innerHTML = "<div class=\"note\">" + show(r) + "</div>"; })
          .catch(function () { $("replay-out").innerHTML = "<p class=\"note\">The AI record couldn't be reached just now.</p>"; });
      });
      box.focus();
    }).catch(function () {
      box.innerHTML = "<p>That record couldn't be found. Visitor records are kept for 90 days.</p>";
    });
  }

  function lookup(ref) {
    ref = ref.trim().toUpperCase();
    if (/^U-[0-9A-F]{16}$/.test(ref)) {
      var u = "/api/underwriting/U-" + ref.slice(2).toLowerCase();
      return { kind: "underwriting", record: u + "/record", replay: u + "/replay" };
    }
    if (/^O-[0-9A-F]{16}$/.test(ref)) return { kind: "onboarding", record: "/api/onboarding/O-" + ref.slice(2).toLowerCase() + "/record" };
    if (/^S-[0-9A-F]{16}$/.test(ref)) return { kind: "customer_contact", record: "/api/contacts/S-" + ref.slice(2).toLowerCase() + "/record" };
    if (/^CL-\d{8}$/.test(ref)) return { kind: "claim", record: "/api/claims/" + ref + "/record" };
    if (/^LL-\d{8}$/.test(ref)) return { kind: "onboarding", record: "/api/onboarding/" + ref + "/record" };
    return null;
  }

  // ---- company dashboard ---------------------------------------------------------------------
  function tile(label, value, sub) {
    return "<div class=\"tile\"><div class=\"tile-label\">" + esc(label) + "</div><div class=\"tile-value\">" + value + "</div>" +
      (sub ? "<div class=\"tile-sub\">" + sub + "</div>" : "") + "</div>";
  }

  var GATE_B = { passed: "Passed", failed: "Failed", not_yet_assessable: "Not yet" };

  function renderCompany(r, nights, checks) {
    var s = r.summary || {}, g = s.gates || {}, lm = s.last_month || {}, inv = r.investments_gbp || {};
    var html = "<p>Night " + esc(r.night) + " (" + esc(r.date) + "), simulated month " + esc(r.simulated_month) +
      ". <a href=\"" + OPS + "latest.json\">Full report</a> · <a href=\"https://github.com/DavidALADE/lifeinsurance/tree/ops-data\">Every night's results</a></p>";
    html += "<div class=\"tiles\">" +
      tile("Solvency ratio", pct(r.solvency_ratio), "Risk appetite " + pct(r.risk_appetite_min_solvency) + ", regulator's minimum 100%") +
      tile("Own funds", gbp(r.own_funds_gbp), "Capital requirement " + gbp(lm.scr_gbp)) +
      tile("Policies in force", esc((r.book || {}).in_force), esc((r.book || {}).visitor_policies) + " from visitors, the rest synthetic") +
      tile("Deaths: actual to expected", lm.actual_to_expected_deaths === undefined ? "–" : esc(lm.actual_to_expected_deaths), "1.0 means as priced") +
      tile("Gate A (decisions)", g.A ? (g.A.passed ? "Passed" : "Failed") : "–", "Every decision had its sign-off") +
      tile("Gate B (solvency and returns)", g.B ? esc(GATE_B[g.B.status] || g.B.status) : "–", (g.B && g.B.status === "not_yet_assessable" ? "Needs three simulated years. " : "") +
        (s.returns ? esc(s.returns.accepted_by_regulator) + " of " + esc(s.returns.filed) + " returns accepted by the simulated regulator" : "")) +
      "</div>";
    var total = Object.keys(inv).reduce(function (a, k) { return a + inv[k]; }, 0);
    html += "<div class=\"grid2\"><div class=\"card\"><h3>Investments</h3><table class=\"examples\"><tbody>" + Object.keys(inv).map(function (k) {
      return "<tr><td>" + esc(words(k)) + "</td><td>" + gbp(inv[k]) + "</td><td>" + (total ? Math.round(inv[k] / total * 100) + "%" : "") + "</td></tr>";
    }).join("") + "</tbody></table><p class=\"muted small\">Gilts are matched to when claims are expected to fall due, valued on Bank of England yield curves.</p></div>";
    var alerts = ((r.risk || {}).alerts || []);
    html += "<div class=\"card\"><h3>Risk and Consumer Duty</h3>" + (alerts.length ? "<ul>" + alerts.map(function (a) {
      return "<li><strong>" + esc(a.severity) + "</strong> · " + plain(a.area) + ": " + esc(a.finding) + "</li>";
    }).join("") + "</ul>" : "<p>No alerts this month.</p>") + "<h3>Internal audit</h3><p>" + esc((r.audit || {}).assessment || "–") +
      " (" + esc((r.audit || {}).cases_replayed || 0) + " cases replayed)</p></div></div>";
    var so = s.human_sign_offs || {};
    html += "<details><summary>People in the loop so far (all simulated, labelled)</summary><table class=\"examples\"><tbody>" + Object.keys(so).map(function (k) {
      return "<tr><td>" + esc(words(k)) + "</td><td>" + esc(so[k]) + "</td></tr>";
    }).join("") + "</tbody></table></details>";
    var months = (r.monthly || []).slice(-12).reverse();
    html += "<details><summary>The last twelve simulated months</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Month</th><th>In force</th><th>Solvency</th><th>Own funds</th><th>Net cash flow</th><th>Alerts</th></tr></thead><tbody>" +
      months.map(function (m) {
        return "<tr><td>" + esc(m.month) + "</td><td>" + esc(m.in_force) + "</td><td>" + pct(m.solvency_ratio) + "</td><td>" + gbp(m.own_funds_gbp) +
          "</td><td>" + gbp(m.net_cash_flow_gbp) + "</td><td>" + esc(m.alerts) + "</td></tr>";
      }).join("") + "</tbody></table></div></details>";
    html += "<h3>Overnight checks</h3>";
    if (checks && checks.nights && checks.nights.length) {
      html += "<p><strong>" + esc(checks.unattended_nights_in_a_row) + "</strong> clean nights in a row (target " + esc(checks.target) + ").</p>" +
        "<div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Night</th><th>Rules</th><th>Independent AI checker</th></tr></thead><tbody>" +
        checks.nights.slice(0, 14).map(function (n) {
          var failed = n.rules.filter(function (c) { return !c.passed; }).map(function (c) { return plain(c.check); });
          var ck = n.checker.ran ? (n.checker.agrees ? "Agrees: " : "Disagrees: ") + esc(n.checker.summary) +
            (n.checker.concerns.length ? "<br><span class=\"muted\">" + esc(n.checker.concerns.join(" · ")) + "</span>" : "") : "<span class=\"muted\">Not run: " + esc(n.checker.reason) + "</span>";
          return "<tr><td>" + esc(n.date) + "</td><td>" + (failed.length ? "Failed: " + failed.join(", ") : "All passed") + "</td><td>" + ck + "</td></tr>";
        }).join("") + "</tbody></table></div>";
    } else {
      html += "<p class=\"muted\">The first overnight check runs at 03:17 UTC after the first nightly run.</p>";
    }
    if (nights && nights.length) html += "<p class=\"muted small\">" + esc(nights.length) + " nights run so far; " +
      esc(nights.filter(function (n) { return n.ok; }).length) + " completed cleanly.</p>";
    $("company-body").className = "";
    $("company-body").innerHTML = html;
  }

  function renderClosures(c) {
    if (!c || !c.endings) return;
    var t = Object.keys(c.endings).map(function (k) { return plain(k) + ": " + esc(c.endings[k].count); }).join(" · ");
    $("company-body").insertAdjacentHTML("beforeend", "<h3>How visitors' policies have ended</h3><p>" + esc(c.policies_issued) + " policies issued. " + (t || "None has ended yet.") +
      (c.lapse_rate !== undefined && c.lapse_rate !== null ? " Lapse rate " + pct(c.lapse_rate) + "." : "") + "</p>");
  }

  // ---- live AI -------------------------------------------------------------------------------
  function renderUsage(u) {
    var d = u.decisions || {};
    $("ai-body").className = "";
    $("ai-body").innerHTML = "<div class=\"tiles\">" +
      tile("Live AI", u.live_ai ? "On" : "Off", u.live_ai ? "Decisions use AI where it helps" : "Every decision uses the published rules") +
      tile("Used today (UTC)", esc(Math.round(u.neurons_estimated)) + " of " + esc(u.neuron_cap), "units, within a free allowance of " + esc(u.free_allowance)) +
      tile("Cost", gbp(u.cost_gbp, 2), "Free plan: calls past the allowance are refused, not billed") +
      tile("Decisions today", esc((d.ai || 0) + (d.recording || 0) + (d.rules || 0)),
        esc(d.ai || 0) + " by AI, " + esc(d.recording || 0) + " from a recording of an identical case, " + esc(d.rules || 0) + " by the rules") +
      "</div><p class=\"muted small\">Models: " + esc(u.models.staff) + " (working agents), " + esc(u.models.checker) + " (checker).</p>";
  }

  // ---- start ---------------------------------------------------------------------------------
  getJSON("data/how-its-run.json").then(function (d) { renderOrg(d); renderCards(d); $("validation-note").innerHTML = "Every report regenerates with one command (<code>python scripts/validate.py</code>). " +
      link("https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/README.md", "All validation reports") + " · " +
      link("https://github.com/DavidALADE/lifeinsurance/blob/main/docs/evidence-pack.md", "Evidence pack"); })
    .catch(function () { $("org").querySelector("tbody").innerHTML = "<tr><td colspan=\"5\">The organisation chart couldn't be loaded.</td></tr>"; });

  var gw = getJSON("data/gateway.json").then(function (c) { gateway = c.url || null; }).catch(function () { gateway = null; });
  gw.then(function () {
    if (!gateway) {
      $("feed-status").textContent = "The live service isn't connected here, so there are no visitor decisions to show.";
      $("ai-body").textContent = "The live service isn't connected here.";
    }
    api("/api/feed?limit=50").then(function (f) { renderFeed(f.items || []); })
      .catch(function () { if (gateway) $("feed-status").textContent = "Recent decisions couldn't be loaded just now."; });
    api("/api/usage").then(renderUsage).catch(function () { if (gateway) $("ai-body").textContent = "Usage couldn't be loaded just now."; });
    Promise.all([
      getJSON(OPS + "latest.json").catch(function () { return null; }),
      getJSON(OPS + "nights.json").catch(function () { return null; }),
      api("/api/ops/checks").catch(function () { return null; }),
    ]).then(function (x) {
      if (x[0]) renderCompany(x[0], x[1], x[2]);
      else $("company-body").textContent = "The first nightly run hasn't published yet. It runs every night at 02:07 UTC.";
      api("/api/closures/summary").then(renderClosures).catch(function () {});
    });
  });

  $("lookup").addEventListener("submit", function (e) {
    e.preventDefault();
    var item = lookup($("ref").value);
    if (!item) {
      $("record").hidden = false;
      $("record").innerHTML = "<p>That doesn't look like a Larkfield reference. References start with U-, O-, S-, CL- or LL-.</p>";
      return;
    }
    gw.then(function () { openRecord(item); });
  });
})();
