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
      return "<tr><td><a href=\"#agent-" + esc(a.agent) + "\" data-agent=\"" + esc(a.agent) + "\">" + esc(a.title) + "</a></td><td>" + esc(a.job) + "</td><td>" +
        esc(a.accountable) + "</td><td>" + esc(line) + "</td><td>" + esc(a.version) + (a.can_use_ai ? " <span class=\"tag\">can use AI</span>" : "") + "</td></tr>";
    }).join("");
    Array.prototype.forEach.call($("org").querySelectorAll("a[data-agent]"), function (l) {
      l.addEventListener("click", function (e) { e.preventDefault(); chooseAgent(l.getAttribute("data-agent")); $("agents").scrollIntoView(); $("agent-select").focus(); });
    });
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

  // ---- agents: one agent's work, on the website and in the nightly back office ----------------
  // Which website decisions each agent takes part in. The website records decisions by case, so this map is how a case
  // is credited to the agents that worked on it (the same agents, rules and versions as in the engine).
  var ON_SITE = {
    pricing: function (i) { return i.kind === "underwriting"; },
    medical_intake: function (i) { return i.kind === "underwriting" && !!i.ai; },
    underwriting: function (i) { return i.kind === "underwriting"; },
    onboarding: function (i) { return i.kind === "onboarding" || (i.kind === "closure" && (i.summary || {}).type !== "lapsed"); },
    customer_service: function (i) { return i.kind === "customer_contact"; },
    claims: function (i) { return i.kind === "claim"; },
    finance: function (i) { return i.kind === "closure" && (i.summary || {}).type === "lapsed"; },
  };
  var MADE_BY = { rules: "published rules", ai: "AI model", recording: "recording of an identical case" };
  var state = { org: null, feed: null, feedOk: null, ops: undefined, agent: null, view: "recent" };

  function signOffText(so) {
    if (!so || !so.length) return "None needed";
    return so.map(function (s) {
      return plain(s.gate) + ": " + (s.signed_by ? esc(s.signed_by) + (s.approved ? " approved" : " did not approve") : esc(s.role) + ", waiting");
    }).join("<br>");
  }

  function renderAgentSite(id) {
    if (!ON_SITE[id]) return "<p class=\"muted\">This agent doesn't take part in visitors' cases on the website; its work is all in the back office below.</p>";
    if (state.feedOk === null) return "<p class=\"muted\">Loading…</p>";
    if (!state.feedOk) return "<p class=\"muted\">Visitors' decisions couldn't be loaded just now.</p>";
    var items = state.feed.filter(ON_SITE[id]);
    if (!items.length) return "<p class=\"muted\">No visitor decisions for this agent in the latest 100. Get a quote and apply on the website, and yours will appear here.</p>";
    return "<div class=\"table-scroll\"><table class=\"examples feedlike\"><thead><tr><th>When</th><th>What</th><th>Outcome</th><th>Person in the loop</th><th></th></tr></thead><tbody>" +
      items.slice(0, 15).map(function (i) {
        var so = i.sign_off ? plain(i.sign_off.gate) + ": " + esc(BY[i.sign_off.by] || i.sign_off.by) : "None needed";
        return "<tr><td data-label=\"When\">" + when(i.at) + "</td><td data-label=\"What\">" + esc(KIND[i.kind] || i.kind) +
          (i.policy ? "<br><span class=\"muted small\">" + esc(i.policy) + "</span>" : "") + "</td><td data-label=\"Outcome\">" + outcomeOf(i) +
          "</td><td data-label=\"Person in the loop\">" + so + "</td><td>" + (i.record ? "<button class=\"btn small secondary\" data-feed=\"" + state.feed.indexOf(i) + "\">Open record</button>" : "") + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  }

  function renderAgentNight(id) {
    if (state.ops === undefined) return "<p class=\"muted\">Loading…</p>";
    if (!state.ops) return "<p class=\"muted\">The nightly back office hasn't published its first night yet. It runs every night at 02:07 UTC.</p>";
    var a = state.ops.agents[id];
    if (!a) return "<p class=\"muted\">This agent made no decisions in the simulation so far.</p>";
    var made = Object.keys(a.made_by).map(function (k) { return esc(a.made_by[k]) + " by " + esc(MADE_BY[k] || k); }).join(", ");
    var html = "<p class=\"muted small\">Night " + esc(state.ops.night) + " (" + esc(state.ops.date) + "), simulated month " + esc(state.ops.simulated_month) +
      ". <a href=\"" + OPS + "agents.json\">Data (JSON)</a></p><div class=\"tiles\">" +
      tile("Decisions so far", esc(a.decisions), esc(a.decisions_this_month) + " this simulated month") +
      tile("Sent to a person", esc(a.sent_for_sign_off), "for sign-off before anyone was told") +
      tile("Made by", esc(Object.keys(a.made_by).length === 1 ? MADE_BY[Object.keys(a.made_by)[0]] || "" : "mixed"), made) +
      tile("Versions used", esc(a.versions.join(", ")), "Every decision records the version that made it") + "</div>";
    html += "<details><summary>Its most common reasons</summary><table class=\"examples\"><tbody>" + a.top_reasons.map(function (r) {
      return "<tr><td>" + plain(r[0]) + "</td><td>" + esc(r[1]) + "</td></tr>";
    }).join("") + "</tbody></table></details>";
    var list = state.view === "signed" ? a.recent_sign_offs : a.recent;
    html += "<div class=\"tabs\" role=\"group\" aria-label=\"Which decisions\"><button type=\"button\" data-view=\"recent\" aria-pressed=\"" + (state.view !== "signed") +
      "\">Latest decisions</button><button type=\"button\" data-view=\"signed\" aria-pressed=\"" + (state.view === "signed") +
      "\">Sent to a person</button></div>";
    if (!list.length) return html + "<p class=\"muted\">None yet.</p>";
    html += "<div class=\"table-scroll\"><table class=\"examples feedlike\"><thead><tr><th>Month</th><th>Case</th><th>Reasons</th><th>Person in the loop</th><th></th></tr></thead><tbody>" +
      list.map(function (r, n) {
        return "<tr><td data-label=\"Month\">" + esc(r.month) + "</td><td data-label=\"Case\">" + esc(r.case) + "</td><td data-label=\"Reasons\">" +
          r.reasons.map(plain).join("<br>") + "</td><td data-label=\"Person in the loop\">" + signOffText(r.sign_offs) + "</td><td><button class=\"btn small secondary\" data-dec=\"" + n +
          "\" aria-expanded=\"false\">Show decision</button></td></tr><tr class=\"decision-detail\" hidden><td colspan=\"5\">" +
          show({ decision: r.output, made_by: (MADE_BY[r.made_by] || r.made_by) + (r.model ? " (" + r.model + ")" : ""), version: r.version, ledger_entry: r.ledger_seq }) + "</td></tr>";
      }).join("") + "</tbody></table></div>";
    return html;
  }

  function renderAgent() {
    var id = state.agent, body = $("agent-body");
    if (!id || !state.org) return;
    var a = state.org.agents.filter(function (x) { return x.agent === id; })[0];
    var cards = state.org.cards.filter(function (c) { return c.agent === id; });
    body.innerHTML = "<div class=\"card agent-card\"><h3>" + esc(a.title) + "</h3><p>" + esc(a.job.charAt(0).toUpperCase() + a.job.slice(1)) + "</p>" +
      "<dl class=\"review\"><dt>Accountable</dt><dd>" + esc(a.accountable) + "</dd><dt>Version</dt><dd>" + esc(a.version) + (a.can_use_ai ? " <span class=\"tag\">can use AI</span>" : "") +
      "</dd><dt>Code</dt><dd>" + link(a.code, file(a.code)) + "</dd>" + (cards.length ? "<dt>Model card</dt><dd>" + cards.map(function (c) {
        return "<a href=\"#card-" + esc(c.id) + "\" data-card=\"" + esc(c.id) + "\">" + esc(c.name) + "</a>"; }).join("<br>") + "</dd>" : "") + "</dl></div>" +
      "<h3>On the website</h3>" + renderAgentSite(id) + "<h3>In the nightly back office</h3>" + renderAgentNight(id);
    Array.prototype.forEach.call(body.querySelectorAll("button[data-feed]"), function (b) {
      b.addEventListener("click", function () { openRecord(state.feed[Number(b.getAttribute("data-feed"))]); });
    });
    Array.prototype.forEach.call(body.querySelectorAll("button[data-view]"), function (b) {
      b.addEventListener("click", function () { state.view = b.getAttribute("data-view"); renderAgent(); body.querySelector("button[data-view=" + state.view + "]").focus(); });
    });
    Array.prototype.forEach.call(body.querySelectorAll("button[data-dec]"), function (b) {
      b.addEventListener("click", function () {
        var row = b.closest("tr").nextElementSibling, open = row.hidden;
        row.hidden = !open;
        b.setAttribute("aria-expanded", String(open));
        b.textContent = open ? "Hide decision" : "Show decision";
      });
    });
    Array.prototype.forEach.call(body.querySelectorAll("a[data-card]"), function (l) {
      l.addEventListener("click", function () { var c = $("card-" + l.getAttribute("data-card")); if (c) c.open = true; });
    });
  }

  function chooseAgent(id) {
    state.agent = id;
    state.view = "recent";
    $("agent-select").value = id;
    if (history.replaceState) history.replaceState(null, "", "#agent-" + id);
    renderAgent();
  }

  function initAgents(d) {
    state.org = d;
    var sel = $("agent-select");
    sel.innerHTML = d.agents.map(function (a) { return "<option value=\"" + esc(a.agent) + "\">" + esc(a.title) + "</option>"; }).join("");
    sel.addEventListener("change", function () { chooseAgent(sel.value); });
    var m = /^#agent-([a-z_]+)$/.exec(location.hash);
    var start = m && d.agents.some(function (a) { return a.agent === m[1]; }) ? m[1] : "underwriting";
    state.agent = start;
    sel.value = start;
    renderAgent();
    if (m) $("agents").scrollIntoView();
    window.addEventListener("hashchange", function () {
      var h = /^#agent-([a-z_]+)$/.exec(location.hash);
      if (h && h[1] !== state.agent && d.agents.some(function (a) { return a.agent === h[1]; })) { chooseAgent(h[1]); $("agents").scrollIntoView(); }
    });
  }

  // ---- company dashboard ---------------------------------------------------------------------
  function tile(label, value, sub) {
    return "<div class=\"tile\"><div class=\"tile-label\">" + esc(label) + "</div><div class=\"tile-value\">" + value + "</div>" +
      (sub ? "<div class=\"tile-sub\">" + sub + "</div>" : "") + "</div>";
  }

  var GATE_B = { passed: "Passed", failed: "Failed", not_yet_assessable: "Not yet" };

  // ---- the Collections desk (section 13) -------------------------------------------------------------------------
  var LINE = { dd_credit: "Direct Debits credited", dd_unpaid: "Direct Debit unpaid", direct_credit: "Bank transfer in",
    dd_indemnity: "Direct Debit Guarantee claim", bank_charge: "Bank charges", payment_out: "Payment out", receipt: "Receipt" };
  var ACTION = { clear_arrears: "Matched to the policy's arrears", refund_overpayment: "Paid twice: refunded",
    suspense: "No match: held in suspense", reverse_premium: "Premium reversed; back in arrears", post_expense: "Posted as an expense" };
  var CLOSE = { closed: "Closed: every check passed", closed_with_sign_off: "Closed with the CFO's signature", needs_sign_off: "Waiting for the CFO" };
  var KIND = { arrears_no_reference: "Arrears paid without a reference", arrears_transfer: "Arrears paid by transfer",
    duplicate_payment: "Customer paid twice", guarantee_claim: "Direct Debit Guarantee claim", bank_charge: "Bank charges",
    unknown_sender: "Money from someone who isn't a customer" };

  function renderCollections(c) {
    var m = c.month || {}, rc = m.reconciliation || {}, ar = m.arrears || {}, pp = c.planted_problems || {}, close = c.close_pack || {};
    var reasons = Object.keys(m.unpaid_by_reason || {}).map(function (k) { return esc(k) + " " + esc(m.unpaid_by_reason[k]); }).join(", ");
    var html = "<p>Simulated month " + esc(m.month) + ", Direct Debits collected on " + esc(m.collection_date) + ". <a href=\"" + OPS + "latest.json\">Data (JSON)</a></p>";
    html += "<div class=\"tiles\">" +
      tile("Collected first time", m.collected_first_time_rate === null || m.collected_first_time_rate === undefined ? "–" : (Math.floor(m.collected_first_time_rate * 1000) / 10) + "%", esc(m.items) + " Direct Debits, " + gbp(m.collected_gbp) + " collected") +
      tile("Unpaid", esc(m.unpaid), reasons || "None this month") +
      tile("In arrears", esc(ar.policies) + " policies", gbp(ar.gbp) + " owed; " + esc(ar.cleared_this_month) + " paid up this month") +
      tile("Lapsed this month", esc(m.lapses), "After letters, an offer of help and a 30-day grace period") +
      tile("Bank reconciliation", (rc.unexplained || []).length ? esc(rc.unexplained.length) + " unexplained" : "Nothing unexplained",
        esc(rc.bank_lines) + " bank lines, " + esc((rc.explained || []).length) + " needed explaining") +
      tile("Month-end close", esc(CLOSE[close.status] || close.status || "–"), "Bank " + gbp((c.balances || {}).bank_gbp) + ", books " + gbp((c.balances || {}).books_gbp)) +
      tile("Planted problems handled", pp.planted ? esc(pp.handled_right + pp.parked_safely) + " of " + esc(pp.planted) : "–",
        pp.planted ? (pp.wrong ? esc(pp.wrong) + " handled wrongly" : "None handled wrongly") + (pp.parked_safely ? "; " + esc(pp.parked_safely) + " held safely in suspense" : "") : "") +
      "</div>";
    html += "<div class=\"card\"><h3>This month's bank statement</h3><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Line</th><th>What</th><th>Amount</th><th>How it was cleared</th></tr></thead><tbody>";
    var how = {};
    (rc.explained || []).forEach(function (x) { how[x.line] = x; });
    var lines = (c.statement_this_month || []).filter(function (l) { return l.type !== "dd_unpaid" && l.type !== "payment_out" && l.type !== "receipt"; });
    html += lines.map(function (l) {
      var h = how[l.line], cleared = h ? esc(ACTION[h.action] || h.action) + (h.policy_id ? " (" + esc(h.policy_id) + (h.matched_by ? ", by " + esc(String(h.matched_by).replace(/_/g, " ")) : "") + ")" : "")
        : (l.type === "dd_credit" ? "Matched to the collection file" : "Matched to the books");
      return "<tr><td>" + esc(l.line) + "</td><td>" + esc(LINE[l.type] || l.type) + (l.code ? " (code " + esc(l.code) + ")" : "") + "</td><td>" + (l.amount < 0 ? "−" : "") + gbp(Math.abs(l.amount), 2) + "</td><td>" + cleared + "</td></tr>";
    }).join("") + "</tbody></table></div><p class=\"muted small\">Unpaid items, payments out and receipts the company arranged itself match the books one for one and are left out here. The full statement is in the data.</p></div>";
    html += "<div class=\"grid2\"><div class=\"card\"><h3>Month-end close checklist</h3><ul>" + (close.checklist || []).map(function (k) {
      return "<li>" + (k.passed ? "Passed" : "<strong>Failed</strong>") + " · " + plain(k.check) + ": " + esc(k.detail) + "</li>";
    }).join("") + "</ul>" + (close.signed_by ? "<p>Signed by " + esc(close.signed_by) + ".</p>" : "") +
      "</div><div class=\"card\"><h3>Suspense</h3><p class=\"muted small\">Money nobody could match. After 30 days a Finance manager decides whether to send it back.</p>" + ((c.suspense || []).length ? "<ul>" + c.suspense.map(function (x) {
        return "<li>" + gbp(x.amount, 2) + " received " + esc(x.date) + (x.review_id ? ", with a Finance manager" : "") + "</li>"; }).join("") + "</ul>"
        : "<p>Nothing in suspense.</p>") + "</div></div>";
    var kinds = pp.by_kind || {};
    html += "<details><summary>Planted problems: what the bank hid and what the team found</summary><table class=\"examples\"><thead><tr><th>Problem</th><th>Planted</th><th>Handled right</th></tr></thead><tbody>" +
      Object.keys(kinds).map(function (k) {
        return "<tr><td>" + esc(KIND[k] || k) + "</td><td>" + esc(kinds[k].planted) + "</td><td>" + esc(kinds[k].handled_right) + (kinds[k].parked_safely ? " (+" + esc(kinds[k].parked_safely) + " held in suspense)" : "") + "</td></tr>";
      }).join("") + "</tbody></table></details>";
    var hist = (c.history || []).slice(-12).reverse();
    html += "<details><summary>The last twelve simulated months</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Month</th><th>Direct Debits</th><th>Collected first time</th><th>Unpaid</th><th>Arrears</th><th>Lapses</th><th>Unexplained</th><th>Close</th></tr></thead><tbody>" +
      hist.map(function (h) {
        return "<tr><td>" + esc(h.month) + "</td><td>" + esc(h.items) + "</td><td>" + pct(h.collected_first_time_rate) + "</td><td>" + esc(h.unpaid) + "</td><td>" + gbp(h.arrears.gbp) +
          "</td><td>" + esc(h.lapses) + "</td><td>" + esc(h.reconciliation.unexplained.length) + "</td><td>" + esc(CLOSE[h.close.status] || h.close.status) + "</td></tr>";
      }).join("") + "</tbody></table></div></details>";
    html += queueHtml(c.queue);
    html += replayHtml(c.reconciliation_inputs);
    $("collections-body").className = "";
    $("collections-body").innerHTML = html;
    wireReplay(c.reconciliation_inputs);
  }

  // ---- section 17: the Finance desk (the general ledger and the month's accounts) ------------------------------------
  var CHECK = { trial_balance: "Trial balance balances", bank: "Bank account agrees with the bank",
    investments: "Cash and investments agree with the investment records", premiums_receivable: "Premiums receivable agree with the arrears on policies",
    arrears_control: "Premiums receivable agree with the arrears control account", claims_payable: "Claims owed agree with the claims register",
    claims_incurred: "Claims this month agree with the claims register", suspense: "Suspense agrees with the suspense list",
    reinsurance: "Reinsurance agrees with the bordereau", expenses: "Expenses agree with the expense schedule",
    technical_provisions: "Technical provisions agree with the actuarial valuation", own_funds: "Own funds agree with the Actuarial agent's" };
  var ASSETS = ["Cash", "Investments", "Premiums receivable", "Reinsurance balances"];
  var LIABS = ["Technical provisions", "Claims and refunds payable", "Other payables"];
  function money(n) { return (n < 0 ? "−" : "") + gbp(Math.abs(n), 2); }

  function renderFinance(f) {
    var m = f.month || {}, checks = m.checks || {}, bs = m.balance_sheet || {}, close = m.close || {};
    var keys = Object.keys(checks), agree = keys.filter(function (k) { return checks[k].agrees; }).length;
    var html = "<p>Simulated month " + esc(m.month) + ". <a href=\"" + OPS + "latest.json\">Data (JSON)</a></p>";
    html += "<div class=\"tiles\">" +
      tile("Profit this month", money(m.profit_gbp), "Before tax (section 21 adds tax)") +
      tile("Own funds", gbp(m.own_funds_gbp), "What the company owns less what it owes") +
      tile("Ledger checks", esc(agree) + " of " + esc(keys.length) + " agree", "The ledger against every record it summarises") +
      tile("Month-end close", esc(CLOSE[close.status] || close.status || "–"), close.failed && close.failed.length ? esc(close.failed.length) + " check(s) failed" : "Every check passed") +
      tile("Months checked", esc(f.months_all_agree) + " of " + esc(f.months_checked), "Months since launch where every check agreed") +
      "</div>";
    var row = function (label, v, strong) { return "<tr><td>" + (strong ? "<strong>" + esc(label) + "</strong>" : esc(label)) + "</td><td class=\"num\">" + (strong ? "<strong>" + money(v) + "</strong>" : money(v)) + "</td></tr>"; };
    var sum = function (ks) { return ks.reduce(function (a, k) { return a + (bs[k] || 0); }, 0); };
    html += "<div class=\"grid2\"><div class=\"card\"><h3>Profit and loss, this month</h3><table class=\"examples\"><tbody>" +
      Object.keys(m.pnl || {}).map(function (k) { return row(k, m.pnl[k]); }).join("") + row("Profit", m.profit_gbp, true) + "</tbody></table></div>";
    html += "<div class=\"card\"><h3>Balance sheet at month end</h3><table class=\"examples\"><tbody>" +
      ASSETS.map(function (k) { return row(k, bs[k] || 0); }).join("") + row("Total assets", sum(ASSETS), true) +
      LIABS.map(function (k) { return row(k, bs[k] || 0); }).join("") + row("Total liabilities", sum(LIABS), true) +
      row("Share capital", bs["Share capital"] || 0) + row("Retained profit", bs["Retained profit"] || 0) + row("Own funds", m.own_funds_gbp, true) +
      "</tbody></table><p class=\"muted small\">Unpaid premiums are shown net of a full allowance: a life policy's unpaid premiums can't be enforced as a debt.</p></div></div>";
    html += "<div class=\"grid2\"><div class=\"card\"><h3>From last month's own funds to this month's</h3><table class=\"examples\"><tbody>" +
      (m.bridge || []).map(function (b, i, a) { return row(b.line, b.gbp, i === 0 || i === a.length - 1); }).join("") + "</tbody></table>" +
      "<p class=\"muted small\">" + (m.bridge_agrees ? "The bridge adds up to the penny." : "<strong>The bridge does not add up.</strong>") + "</p></div>";
    html += "<div class=\"card\"><h3>The ledger against every record</h3><ul>" + keys.map(function (k) {
      var c = checks[k];
      return "<li>" + (c.agrees ? "Agrees" : "<strong>Differs</strong>") + " · " + esc(CHECK[k] || k) + ": ledger " + money(c.ledger) + ", record " + money(c.record) + "</li>";
    }).join("") + "</ul><p class=\"muted small\">Any difference stops the month-end close and goes to the Chief Finance Officer.</p></div></div>";
    var names = {};
    (f.chart || []).forEach(function (a) { names[a.account] = a.name; });
    html += "<details><summary>Trial balance</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Account</th><th>Name</th><th class=\"num\">Debit</th><th class=\"num\">Credit</th></tr></thead><tbody>" +
      (m.trial_balance || []).map(function (t) { return "<tr><td>" + esc(t.account) + "</td><td>" + esc(t.name) + "</td><td class=\"num\">" + (t.debit ? gbp(t.debit, 2) : "") + "</td><td class=\"num\">" + (t.credit ? gbp(t.credit, 2) : "") + "</td></tr>"; }).join("") +
      "<tr><td></td><td><strong>Totals</strong></td><td class=\"num\"><strong>" + gbp((m.trial_balance_totals || [])[0], 2) + "</strong></td><td class=\"num\"><strong>" + gbp((m.trial_balance_totals || [])[1], 2) + "</strong></td></tr></tbody></table></div></details>";
    html += "<details><summary>This month's journals (" + esc((f.journals || []).length) + ")</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Journal</th><th>Date</th><th>What</th><th>By</th><th>Lines (debit +, credit −)</th></tr></thead><tbody>" +
      (f.journals || []).map(function (j) {
        return "<tr><td>" + esc(j.id) + "</td><td>" + esc(j.date) + "</td><td>" + esc(j.memo) + "</td><td>" + esc(j.actor) + "</td><td>" +
          j.lines.map(function (l) { return esc(l.account) + " " + esc(l.name) + ": " + money(l.gbp); }).join("<br>") + "</td></tr>";
      }).join("") + "</tbody></table></div><p class=\"muted small\">Every journal balances to the penny; the ledger refuses one that doesn't.</p></details>";
    html += "<details><summary>Chart of accounts</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Account</th><th>Name</th><th>Type</th><th>What it holds</th></tr></thead><tbody>" +
      (f.chart || []).map(function (a) { return "<tr><td>" + esc(a.account) + "</td><td>" + esc(a.name) + "</td><td>" + esc(a.kind) + "</td><td>" + esc(a.definition) + "</td></tr>"; }).join("") +
      "</tbody></table></div></details>";
    html += "<details><summary>The last twelve simulated months</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Month</th><th class=\"num\">Profit</th><th class=\"num\">Own funds</th><th>Ledger checks</th><th>Close</th></tr></thead><tbody>" +
      (f.history || []).slice(-12).reverse().map(function (h) {
        return "<tr><td>" + esc(h.month) + "</td><td class=\"num\">" + money(h.profit_gbp) + "</td><td class=\"num\">" + gbp(h.own_funds_gbp) + "</td><td>" +
          (h.checks_failed.length ? "<strong>" + esc(h.checks_failed.map(function (k) { return CHECK[k] || k; }).join("; ")) + "</strong>" : "All agree") + "</td><td>" + esc(CLOSE[h.close] || h.close) + "</td></tr>";
      }).join("") + "</tbody></table></div></details>";
    html += payablesHtml(f.payables);
    html += capitalHtml(f.capital);
    html += "<p class=\"muted small\">Planted posting errors (a journal posted to the wrong account, a missed accrual, a reversal posted twice) are tested in the <a href=\"https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/finance.md\">finance validation report</a>; each one must stop the close.</p>";
    $("finance-body").className = "";
    $("finance-body").innerHTML = html;
  }

  // ---- section 18: paying suppliers ------------------------------------------------------------------------------
  var INV = { approved: "Approved, waiting for its payment run", paid: "Paid", pending: "With a person to decide", rejected: "Rejected",
    disputed: "Disputed: a corrected invoice was asked for" };
  var PKIND = { duplicate: "Invoice sent twice", over_contract: "More than the contract allows", uncontracted: "From a business with no contract",
    bank_change: "Email asking to change a supplier's bank details (fraud)" };
  var CAT = { running: "Running costs", administration: "Policy administration", acquisition: "Acquisition" };

  function payablesHtml(p) {
    if (!p) return "";
    var m = p.month || {}, pl = p.planted || {}, by = p.budget_year || {}, bud = by.budget_gbp || {}, app = by.approved_gbp || {};
    var html = "<h3 id=\"payables\">Paying suppliers</h3><p class=\"muted small\">Every supplier is fictional. The Payables agent checks each invoice against the contract and the budget and approves it up to £5,000; above that a Finance manager signs, above £25,000 the Chief Finance Officer. Every Friday the Finance agent pays what falls due, only to the bank details on the contract file: no one both approves and pays an invoice. A request to change bank details is only acted on after a person calls the supplier back on the number already on file.</p>";
    html += "<div class=\"tiles\">" +
      tile("Invoices this month", esc(m.invoices_received), esc(m.approved) + " approved by the agent, " + esc(m.referred) + " to a person, " + esc(m.rejected) + " rejected") +
      tile("Paid this month", gbp(m.paid_gbp, 2), esc((m.runs || []).length) + " Friday payment run(s)") +
      tile("Owed to suppliers", gbp(p.owed_gbp, 2), "Approved and not yet due") +
      tile("Planted problems handled", pl.planted ? esc(pl.handled) + " of " + esc(pl.planted) : "–", pl.paid_to_fraudster ? "<strong>" + esc(pl.paid_to_fraudster) + " paid to a fraudster</strong>" : "Nothing paid to a fraudster") +
      "</div>";
    html += "<div class=\"card\"><h3>This month's invoices</h3><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Invoice</th><th>Supplier</th><th>For</th><th class=\"num\">Amount</th><th>Check</th><th>Status</th></tr></thead><tbody>" +
      (p.invoices || []).map(function (i) {
        return "<tr><td>" + esc(i.number) + "</td><td>" + esc(i.supplier) + "</td><td>" + esc(i.what) + "</td><td class=\"num\">" + gbp(i.amount, 2) + "</td><td>" + esc(i.check) + "</td><td>" +
          esc(INV[i.status] || i.status) + (i.approved_by ? " (" + esc(i.approved_by === "payables" ? "Payables agent" : i.approved_by) + ")" : "") + (i.paid_on ? ", " + esc(i.paid_on) : "") + "</td></tr>";
      }).join("") + "</tbody></table></div></div>";
    html += "<details><summary>Budget this year against approved invoices</summary><table class=\"examples\"><thead><tr><th>Category</th><th class=\"num\">Budget so far</th><th class=\"num\">Approved</th></tr></thead><tbody>" +
      Object.keys(bud).map(function (k) { return "<tr><td>" + esc(CAT[k] || k) + "</td><td class=\"num\">" + gbp(bud[k]) + "</td><td class=\"num\">" + gbp(app[k] || 0) + "</td></tr>"; }).join("") +
      "</tbody></table><p class=\"muted small\">The budget is the published expense formula: £20,000 a month, £4 per policy a month and £150 per new policy, split between the suppliers' contracts.</p></details>";
    html += "<details><summary>Suppliers and their contracts</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Supplier</th><th>For</th><th>Price</th><th>Bank details on file</th></tr></thead><tbody>" +
      (p.suppliers || []).map(function (c) {
        var price = gbp(c.rate, 2) + (c.basis === "month" ? " a month" : c.basis === "policy" ? " per policy a month" : " per new policy");
        return "<tr><td>" + esc(c.name) + "</td><td>" + esc(c.what) + "</td><td>" + price + "</td><td>" + esc(c.bank_details) + "</td></tr>";
      }).join("") + "</tbody></table></div></details>";
    html += "<details><summary>Requests to change bank details</summary>" + ((p.requests || []).length ? "<ul>" + p.requests.map(function (r) {
      return "<li>" + esc(r.received) + ", " + esc(r.supplier_id) + ": " + esc(r.status) + (r.decided_by ? " (" + esc(r.decided_by) + ")" : "") + "</li>"; }).join("") + "</ul>" : "<p>None yet.</p>") + "</details>";
    html += "<details><summary>Planted problems: what the suppliers' world hid and what the team did</summary><table class=\"examples\"><thead><tr><th>Problem</th><th>Planted</th><th>Handled right</th></tr></thead><tbody>" +
      Object.keys(pl.by_kind || {}).map(function (k) { return "<tr><td>" + esc(PKIND[k] || k) + "</td><td>" + esc(pl.by_kind[k].planted) + "</td><td>" + esc(pl.by_kind[k].handled) + "</td></tr>"; }).join("") +
      "</tbody></table></details>";
    return html;
  }

  // ---- section 19: capital ladder, projection, cash and reinsurance --------------------------------------------------
  var STEP = { normal: "Within appetite", appetite: "Capital plan", slow: "Slow new business, reinsure more",
               recovery: "Recovery plan", regulator: "Regulator told" };
  var ACTION = { capital_plan: "Capital plan written", slow_new_business: "New business halved", reinsure_more: "Reinsure 20 points more",
                 stop_new_business: "New business stopped", raise_capital: "Capital raised from the owners",
                 notify_regulator: "Regulator told", resume_new_business: "New business resumed" };
  var BAND = { base: "Base (deaths so far, then as the basis expects)", deaths_plus_25: "Deaths 25% above the basis",
               deaths_minus_20: "Deaths 20% below the basis", gilt_shock: "Gilt yields up 1.5 points" };
  function pctx(v) { return v == null ? "–" : Math.round(v * 100) + "%"; }
  function treatyName(t) { return t ? pctx(t.quota_share) + " quota share" + (t.retention_gbp ? " + surplus over " + gbp(t.retention_gbp) : "") : "–"; }

  function capitalHtml(c) {
    if (!c) return "";
    var k = c.check || {}, liq = k.liquidity || {}, min = k.projected_min || {};
    var html = "<h3 id=\"capital\">Capital, cash and reinsurance</h3><p class=\"muted small\">Each month the Finance agent checks own funds against the capital requirement (SCR), projects the next 12 months under four bands and checks that cash covers three months of claims and costs. It acts on the worse of today and the projection, so it moves before a breach. Every move on the ladder is signed by the Chief Finance Officer and then the board, and the reinsurance choice each December by the Chief Actuary and then the CFO: all simulated people, labelled. Telling the regulator is never held for a signature. <a href=\"https://github.com/DavidALADE/lifeinsurance/blob/main/docs/finance.md#capital-cash-and-reinsurance-build-plan-section-19\">How it works</a>.</p>";
    html += "<div class=\"tiles\">" +
      tile("Solvency ratio", pctx(k.ratio), "Own funds against the SCR, " + esc(k.month)) +
      tile("Ladder step", esc(STEP[c.step] || c.step), "New business at " + pctx(c.new_business_share) + " of applicants") +
      tile("Lowest in the next 12 months", pctx(min.base), "Base band; " + pctx(min.deaths_plus_25) + " if deaths run 25% above the basis") +
      tile("Cash", liq.months_covered == null ? "–" : esc(liq.months_covered) + " months", (liq.met ? "Covers" : "<strong>Below</strong>") + " three months of claims and costs (" + gbp(liq.need_gbp) + ")") +
      tile("Reinsurer's share", pctx((c.treaty || {}).quota_share), treatyName(c.treaty) + "; " + esc(c.treaties.length - 1) + " change(s) so far") +
      "</div>";
    html += "<div class=\"card\"><h3>The capital ladder</h3><table class=\"examples\"><thead><tr><th>Step</th><th>When</th><th>What happens</th><th class=\"num\">New business</th></tr></thead><tbody>" +
      (c.ladder || []).map(function (s) {
        var here = s.step === c.step;
        return "<tr" + (here ? " class=\"current\"" : "") + "><td>" + (here ? "<strong>" : "") + esc(STEP[s.step] || s.step) + (here ? " (now)</strong>" : "") + "</td><td>" +
          (s.below ? "Below " + pctx(s.below) : "150% or more") + "</td><td>" + (s.actions.length ? s.actions.map(function (a) { return esc(ACTION[a] || a); }).join(", ") : "Nothing extra") +
          "</td><td class=\"num\">" + pctx(s.new_business) + "</td></tr>"; }).join("") + "</tbody></table></div>";
    var p = k.projection || {}, cols = [1, 3, 6, 9, 12];
    html += "<div class=\"card\"><h3>The 12-month projection</h3><p class=\"muted small\">Own funds move by their recent monthly trend (" + gbp(k.trend_gbp) + "), the SCR grows with the book (" + esc(((k.growth || 0) * 100).toFixed(1)) + "% a month), and the next yearly mortality review lands in " + esc(k.months_to_review) + " month(s), when the reserves are revalued on the band's deaths.</p><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Band</th>" +
      cols.map(function (m) { return "<th class=\"num\">Month " + m + "</th>"; }).join("") + "<th class=\"num\">Lowest</th></tr></thead><tbody>" +
      Object.keys(BAND).filter(function (b) { return p[b]; }).map(function (b) {
        return "<tr><td>" + esc(BAND[b]) + "</td>" + cols.map(function (m) { return "<td class=\"num\">" + pctx(p[b][m - 1]) + "</td>"; }).join("") + "<td class=\"num\"><strong>" + pctx(min[b]) + "</strong></td></tr>"; }).join("") +
      "</tbody></table></div></div>";
    var r = c.review;
    if (r) {
      html += "<div class=\"card\"><h3>Reinsurance review for " + esc(r.year) + "</h3><p class=\"muted small\">The rule: the cheapest option that keeps the base band at 150% or more and the deaths +25% and gilt-shock bands at 110% or more for 12 months; the treaty in force is kept if it qualifies and costs within 10% of the cheapest. Cost is the premiums passed to the reinsurer less its commission and the claims it is expected to pay. " +
        (r.signed ? "Signed by " + esc(r.signed.chief_actuary) + " and " + esc(r.signed.cfo) + "." : "Waiting for the Chief Actuary and the CFO.") + "</p><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Option</th><th class=\"num\">Cost a year</th><th class=\"num\">Ratio now</th><th class=\"num\">Base, lowest</th><th class=\"num\">Deaths +25%, lowest</th><th class=\"num\">Gilt shock, lowest</th><th>Meets the rule</th></tr></thead><tbody>" +
        (r.options || []).slice().sort(function (a, b) { return a.treaty.quota_share - b.treaty.quota_share || (a.treaty.retention_gbp || 0) - (b.treaty.retention_gbp || 0); }).map(function (o) {
          var pick = o.treaty.id === r.chosen, m = o.projected_min || {};
          return "<tr><td>" + (pick ? "<strong>" : "") + esc(treatyName(o.treaty)) + (pick ? " (chosen)</strong>" : "") + "</td><td class=\"num\">" + gbp(o.cost_year_gbp) + "</td><td class=\"num\">" + pctx(o.ratio_now) +
            "</td><td class=\"num\">" + pctx(m.base) + "</td><td class=\"num\">" + pctx(m.deaths_plus_25) + "</td><td class=\"num\">" + pctx(m.gilt_shock) + "</td><td>" + (o.meets_rule ? "Yes" : "No") + "</td></tr>"; }).join("") +
        "</tbody></table></div></div>";
    }
    html += "<details><summary>Every move on the ladder, and who signed it</summary>" + ((c.actions || []).length ? "<ul>" + c.actions.map(function (a) {
      return "<li>" + esc(a.date) + ": " + esc(STEP[a.from] || a.from) + " to " + esc(STEP[a.to] || a.to) + ". " + a.actions.map(function (x) { return esc(ACTION[x.action] || x.action) + " (" + esc(x.detail) + ")"; }).join("; ") +
        ". Signed by " + esc(a.cfo) + " and " + esc(a.board) + ".</li>"; }).join("") + "</ul>" : "<p>No moves yet.</p>") + "</details>";
    html += "<details><summary>Reinsurance treaties</summary><ul>" + (c.treaties || []).map(function (t) {
      return "<li>From " + esc(t.from) + ": " + esc(treatyName(t.treaty)) + " (" + esc(t.why) + (t.signed_by ? ", signed by " + esc(t.signed_by) : "") + (t.transfer_gbp ? "; reserves moved " + gbp(t.transfer_gbp, 2) : "") + ")</li>"; }).join("") + "</ul><p class=\"muted small\">The treaty terms are illustrative, not a reinsurer's quote. A surplus treaty also passes the cover above £500,000 on any one life.</p></details>";
    if ((c.notifications || []).length) {
      html += "<details open><summary>Told to the regulator</summary><ul>" + c.notifications.map(function (n) {
        return "<li>" + esc(n.date) + ": ratio " + pctx(n.solvency_ratio) + "</li>"; }).join("") + "</ul></details>";
    }
    if ((c.shocks || []).length) {
      html += "<details><summary>Planted shocks and what the ladder did</summary><table class=\"examples\"><thead><tr><th>Shock</th><th>Month</th><th class=\"num\">Ratio</th><th class=\"num\">Projected lowest</th><th>Rules call for</th><th>Proposed</th><th>Right step</th></tr></thead><tbody>" +
        c.shocks.map(function (s) { return "<tr><td>" + esc(s.detail) + "</td><td>" + esc(s.month) + "</td><td class=\"num\">" + pctx(s.ratio) + "</td><td class=\"num\">" + pctx(s.projected_min_base) + "</td><td>" + esc(STEP[s.step_rules_call_for]) + "</td><td>" + esc(s.step_proposed ? STEP[s.step_proposed] : "No move") + "</td><td>" + (s.right_step ? "Yes" : "<strong>No</strong>") + "</td></tr>"; }).join("") +
        "</tbody></table></details>";
    }
    return html;
  }

  // ---- section 15: the team's work queue and a reconciliation the visitor can rerun -------------------------------
  var OWNER = { credit_control: "Credit control agent", collections: "Collections agent", finance: "Finance agent" };
  function who(t) { return esc(OWNER[t.owner] || t.owner) + (t.owner_type === "person" ? " (simulated person)" : ""); }
  function onTime(v) { return v === true ? "On time" : v === false ? "<strong>Late</strong>" : "Not due yet"; }

  function queueHtml(q) {
    if (!q) return "";
    var rounds = q.rounds || [], due = 0, met = 0;
    rounds.forEach(function (r) { due += r.due; met += r.due_met; });
    var people = 0, all = 0;
    Object.keys(q.by_owner || {}).forEach(function (k) { all += q.by_owner[k].tickets; if (q.by_owner[k].owner_type === "person") people += q.by_owner[k].tickets; });
    var o = q.oldest_open;
    var html = "<h3 id=\"queue\">The team's work queue</h3><p class=\"muted small\">Every piece of work is a ticket with an owner and a due time, as of " + esc(q.as_of) +
      ". The simulation works in monthly rounds: agents do the month's work and the simulated people sign what is waiting for them, so a person's ticket is due in the next round. <a href=\"https://github.com/DavidALADE/lifeinsurance/blob/main/docs/back-office-pattern.md\">How the team is run</a>.</p>";
    html += "<div class=\"tiles\">" +
      tile("Open now", esc((q.open || []).length), esc(q.total_tickets) + " tickets since launch") +
      tile("Oldest open item", o ? esc(o.days_open) + " days" : "–", o ? esc(o.label) + ", " + who(o) : "Nothing open") +
      tile("Done on time", due ? (Math.floor(met / due * 1000) / 10) + "%" : "–", esc(met) + " of " + esc(due) + " tickets due in the last " + esc(rounds.length) + " rounds") +
      tile("Sent to a person", all ? (Math.round(people / all * 1000) / 10) + "%" : "–", esc(people) + " of " + esc(all) + " tickets") +
      "</div>";
    var row = function (t) {
      return "<tr><td>" + esc(t.id) + "</td><td>" + esc(t.label) + "</td><td>" + esc(t.subject || t.ref) + "</td><td>" + who(t) + "</td><td>" + esc(t.opened) + "</td><td>" + esc(t.due || "next round") +
        (t.due_moved ? " (moved)" : "") + "</td><td>" + (t.closed ? esc(t.closed) + ": " + esc(t.outcome) : "Open, " + esc(t.days_open) + " days") + "</td><td>" + onTime(t.on_time) + "</td></tr>";
    };
    var head = "<div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Ticket</th><th>Work</th><th>About</th><th>Owner</th><th>Opened</th><th>Due</th><th>Status</th><th>Due time</th></tr></thead><tbody>";
    html += "<div class=\"card\"><h3>Open now</h3>" + ((q.open || []).length ? head + q.open.map(row).join("") + "</tbody></table></div>" : "<p>Nothing open.</p>") + "</div>";
    html += "<details><summary>Everything from the last 30 simulated days (" + esc((q.last_30_days || []).length) + ")</summary>" + head + (q.last_30_days || []).slice().reverse().map(row).join("") + "</tbody></table></div></details>";
    html += "<details><summary>By owner</summary><table class=\"examples\"><thead><tr><th>Owner</th><th>Tickets</th><th>Open</th><th>On time</th><th>Late</th></tr></thead><tbody>" +
      Object.keys(q.by_owner || {}).map(function (k) { var b = q.by_owner[k];
        return "<tr><td>" + who({ owner: k, owner_type: b.owner_type }) + "</td><td>" + esc(b.tickets) + "</td><td>" + esc(b.open) + "</td><td>" + esc(b.on_time) + "</td><td>" + esc(b.late) + "</td></tr>"; }).join("") +
      "</tbody></table></details>";
    html += "<details><summary>Round by round</summary><div class=\"table-scroll\"><table class=\"examples\"><thead><tr><th>Round</th><th>Opened</th><th>Closed</th><th>Open at month end</th><th>Oldest open (days)</th><th>Due</th><th>Done on time</th></tr></thead><tbody>" +
      rounds.slice().reverse().map(function (r) {
        return "<tr><td>" + esc(r.date) + "</td><td>" + esc(r.opened) + "</td><td>" + esc(r.closed) + "</td><td>" + esc(r.open) + "</td><td>" + esc(r.oldest_days) + "</td><td>" + esc(r.due) + "</td><td>" + esc(r.due_met) + "</td></tr>"; }).join("") +
      "</tbody></table></div><p class=\"muted small\">More measures for this team, month by month, are on the <a href=\"analytics.html\">Company data</a> page under Running the team.</p></details>";
    return html;
  }

  function replayHtml(inp) {
    var R = window.LarkfieldReconcile;
    if (!inp || !R) return "";
    return "<div class=\"card\" id=\"replay\"><h3>Rerun last month's reconciliation yourself</h3><p>The real bank statement (" + esc(inp.statement.length) + " lines, including the month-end payments) and cash book (" +
      esc(inp.cash_book.length) + " entries) for " + esc(inp.month) + ", run through the same matching rules as the Finance agent, here in your browser. Plant problems and see whether the close would stop.</p>" +
      "<fieldset><legend>Problems to plant</legend>" + Object.keys(R.PLANTS).map(function (k) {
        return "<label><input type=\"checkbox\" name=\"plant\" value=\"" + esc(k) + "\"> " + esc(R.PLANTS[k].label) + "</label><br>"; }).join("") +
      "</fieldset><div class=\"actions\"><button type=\"button\" class=\"btn\" id=\"replay-run\">Run the reconciliation</button></div><div id=\"replay-out\" aria-live=\"polite\"></div>" +
      "<p class=\"muted small\">Same rules as <code>FinanceAgent._reconcile</code>; a test checks the browser and the engine agree on every published month and every planted problem. <a href=\"https://github.com/DavidALADE/lifeinsurance/blob/main/site/js/reconcile.js\">The code</a>.</p></div>";
  }

  function wireReplay(inp) {
    var btn = $("replay-run"), R = window.LarkfieldReconcile;
    if (!btn || !inp || !R) return;
    btn.addEventListener("click", function () {
      var kinds = Array.prototype.slice.call(document.querySelectorAll("#replay input[name=plant]:checked")).map(function (x) { return x.value; });
      var p = R.plant(inp, kinds, Date.now() % 2147483646 + 1), r = R.reconcile(p.statement, p.cash_book);
      var html = (p.notes.length ? "<p>Planted: " + p.notes.map(esc).join(" ") + "</p>" : "<p>Nothing planted: the month as it was.</p>") +
        "<p>" + esc(r.matched) + " of " + esc(r.lines) + " bank lines matched to the books; " + esc(r.to_explain.length) + " explained by the rules.</p>";
      html += r.unexplained.length
        ? "<p><strong>The close stops: " + esc(r.unexplained.length) + " difference" + (r.unexplained.length > 1 ? "s" : "") + ".</strong> It goes to the Chief Finance Officer to sign, with these listed:</p><ul>" +
          r.unexplained.map(function (u) { return "<li>" + esc(u.reference) + ", " + (u.amount < 0 ? "−" : "") + gbp(Math.abs(u.amount), 2) + ": " + esc(u.why) + "</li>"; }).join("") + "</ul>"
        : "<p><strong>Nothing unexplained: the bank reconciliation check passes.</strong></p>";
      $("replay-out").innerHTML = html;
    });
  }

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

  // Section 12: what the automated change reviewer decided about each proposed change.
  function renderChanges(c) {
    var rows = (c.changes || []).filter(function (x) { return !x.dry_run; });
    $("changes-status").textContent = rows.length ? "Newest first. Reviewer " + c.reviewer_version + "; models " + c.models.staff + " (reviewer) and " + c.models.checker + " (checker)."
      : "No change has been reviewed yet.";
    $("changes-table").querySelector("tbody").innerHTML = rows.map(function (x) {
      var failed = (x.rules || []).filter(function (r) { return !r.passed; }).map(function (r) { return r.check + (r.detail ? " (" + r.detail + ")" : ""); });
      var why = x.verdict === "approve" ? (x.staff ? x.staff.summary : x.reason) + " Both models approved; every rule passed."
        : failed.length ? "Failed rule: " + failed.join("; ") : x.reason;
      return "<tr><td>" + when(x.at) + "</td><td><a href=\"https://github.com/DavidALADE/lifeinsurance/pull/" + esc(x.pr) + "\">#" + esc(x.pr) + "</a> " + esc(x.title) +
        "</td><td>" + (x.verdict === "approve" ? "Approved by the reviewer" : "Sent to the owner") + "</td><td>" + esc(why) + "</td></tr>";
    }).join("");
  }

  // ---- start ---------------------------------------------------------------------------------
  getJSON("data/how-its-run.json").then(function (d) { renderOrg(d); renderCards(d); initAgents(d); $("validation-note").innerHTML = "Every report regenerates with one command (<code>python scripts/validate.py</code>). " +
      link("https://github.com/DavidALADE/lifeinsurance/blob/main/docs/validation/README.md", "All validation reports") + " · " +
      link("https://github.com/DavidALADE/lifeinsurance/blob/main/docs/evidence-pack.md", "Evidence pack") + " · " +
      link("https://github.com/DavidALADE/lifeinsurance/blob/main/docs/launch/README.md", "Launch checks"); })
    .catch(function () { $("org").querySelector("tbody").innerHTML = "<tr><td colspan=\"5\">The organisation chart couldn't be loaded.</td></tr>"; });

  var gw = getJSON("data/gateway.json").then(function (c) { gateway = c.url || null; }).catch(function () { gateway = null; });
  gw.then(function () {
    if (!gateway) {
      $("feed-status").textContent = "The live service isn't connected here, so there are no visitor decisions to show.";
      $("ai-body").textContent = "The live service isn't connected here.";
    }
    api("/api/feed?limit=100").then(function (f) {
      state.feed = f.items || []; state.feedOk = true;
      renderFeed(state.feed.slice(0, 50)); renderAgent();
    }).catch(function () {
      state.feedOk = false; renderAgent();
      if (gateway) $("feed-status").textContent = "Recent decisions couldn't be loaded just now.";
    });
    getJSON(OPS + "agents.json").then(function (a) { state.ops = a; }).catch(function () { state.ops = null; }).then(renderAgent);
    api("/api/changes?limit=50").then(renderChanges).catch(function () { $("changes-status").textContent = gateway ? "Changes couldn't be loaded just now." : "Changes appear when the live gateway is reachable."; });
    api("/api/usage").then(renderUsage).catch(function () { if (gateway) $("ai-body").textContent = "Usage couldn't be loaded just now."; });
    Promise.all([
      getJSON(OPS + "latest.json").catch(function () { return null; }),
      getJSON(OPS + "nights.json").catch(function () { return null; }),
      api("/api/ops/checks").catch(function () { return null; }),
    ]).then(function (x) {
      if (x[0]) renderCompany(x[0], x[1], x[2]);
      else $("company-body").textContent = "The first nightly run hasn't published yet. It runs every night at 02:07 UTC.";
      if (x[0] && x[0].collections) renderCollections(x[0].collections);
      else $("collections-body").textContent = "The Collections desk appears after the next nightly run (02:07 UTC).";
      if (x[0] && x[0].finance) renderFinance(x[0].finance);
      else $("finance-body").textContent = "The Finance desk appears after the next nightly run (02:07 UTC).";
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
