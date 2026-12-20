/* Larkfield Life: my account (build plan sections 4 and 5). Sign in with the policy number and passcode; see the
 * policy and documents, make changes, and message customer service. Changes use the published rules in
 * js/servicing.js; the online service checks them again before anything is saved. */
(function () {
  "use strict";
  var GW = window.LarkfieldGateway, V = window.LarkfieldPolicyView, el = V.el, D = window.LarkfieldDocuments;
  var SV = window.LarkfieldServicing, O = window.LarkfieldOnboarding, G = window.LarkfieldGuard, CL = window.LarkfieldClosure;
  var $ = function (id) { return document.getElementById(id); };
  var auth = null, record = null, local = false, rb = null, pollTimer = null;
  var LOCAL_KEY = "larkfield_local_policies";
  var WHO = { customer: "You", larkfield: "Larkfield customer service", care_lead: "Customer care team", complaints_handler: "Complaints team" };

  function today() { var d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }

  function errors(box, msg) {
    box.innerHTML = "";
    if (!msg) { box.classList.remove("show"); return; }
    box.appendChild(el("p", {}, msg));
    box.classList.add("show");
    box.focus();
  }

  function sha(text) {
    return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)).then(function (b) {
      return [].map.call(new Uint8Array(b), function (x) { return x.toString(16).padStart(2, "0"); }).join("");
    });
  }

  // Policies set up while the online service couldn't be reached live in this browser only.
  function localStore() { try { return JSON.parse(localStorage.getItem(LOCAL_KEY) || "{}"); } catch (e) { return {}; } }
  function openLocally(number, passcode) {
    var p = localStore()[number];
    if (!p) return Promise.resolve(null);
    return sha(number + "|" + passcode).then(function (h) { return h === p.hash ? { record: p.record, local: true } : null; });
  }
  function saveLocally(rec) {
    var all = localStore();
    all[rec.policy_number].record = rec;
    try { localStorage.setItem(LOCAL_KEY, JSON.stringify(all)); } catch (e) { /* ignore */ }
  }

  // ---- tabs -----------------------------------------------------------------------------------------------------
  function tab(name) {
    ["policy", "change", "messages", "end"].forEach(function (t) {
      $("tab-" + t).setAttribute("aria-selected", String(t === name));
      $("panel-" + t).hidden = t !== name;
    });
    errors($("acct-errors"), "");
  }

  // ---- render ----------------------------------------------------------------------------------------------------
  function renderPolicy() {
    var p = $("panel-policy");
    p.innerHTML = "";
    p.appendChild(el("h2", {}, record.holder.first_name + " " + record.holder.last_name));
    if (record.closure && !record.claim) {
      p.appendChild(el("p", { "class": "note", id: "ended-note" }, "This policy has ended. " + CL.PLAIN[record.closure.type] + ", " + D.longDate(record.closure.date) + "."));
    }
    if (record.claim) {
      var ended = { claim_paid: "This policy has ended: a claim was paid.", avoided: "This policy has ended: a claim was made and the policy was cancelled from the start.",
        claim_declined: "A claim on this policy was declined." }[record.status] || "A claim has been made on this policy and is being looked at.";
      p.appendChild(el("p", { "class": "note" }, ended + " Claim reference " + record.claim.id + "."));
    }
    p.appendChild(V.summary(record));
    var help = arrearsBox();
    if (help) p.appendChild(help);
    p.appendChild(paymentsBox());
    p.appendChild(el("h3", {}, "Your documents"));
    p.appendChild(V.documentsList(record));
    if (local) p.appendChild(el("p", { "class": "note" }, "This policy is saved in this browser only, because our online service couldn't be reached when you set it up. You can make changes here; messages need the online service."));
  }

  function round2(x) { return Math.round(x * 100) / 100; }

  // Section 14: what's owed, the help on offer, and restarting cover after a lapse.
  function arrearsBox() {
    if (local) return null;
    var a = record.arrears, box = el("div", { "class": "note", id: "arrears" });
    var msg = function (r) {
      if (!r) { errors($("acct-errors"), "Sorry, we couldn't do that just now. Please try again."); return; }
      if (r.httpStatus !== 200) { errors($("acct-errors"), r.error); return; }
      errors($("acct-errors"), "");
      refresh();
    };
    if (record.status === "in_force" && CL.arrearsOpen(record)) {
      box.appendChild(el("h3", {}, "A premium hasn't been paid"));
      box.appendChild(el("p", {}, "You owe " + D.gbp(a.owed) + ". Your cover carries on until " + D.longDate(a.grace_ends) + ". Your letters about it are under \"Your documents\"."));
      if (a.awaiting) { box.appendChild(el("p", {}, "A member of our customer care team is looking at your account before anything changes.")); return box; }
      if (a.pending) { box.appendChild(el("p", {}, CL.LETTERS.CC_SUPPORT_REFERRED)); return box; }
      box.appendChild(el("p", {}, "If money is tight, we can help. None of these has a fee:"));
      var acts = el("div", { "class": "actions" });
      var months = el("select", { id: "holiday-months", "aria-label": "Months" });
      [1, 2, 3, 4, 5, 6].forEach(function (m) { months.appendChild(el("option", { value: String(m) }, m + " month" + (m > 1 ? "s" : "") + (m > 3 ? " (our team decides)" : ""))); });
      months.value = "3";
      var hol = el("button", { type: "button", "class": "btn small", id: "support-holiday" }, CL.SUPPORT.payment_holiday);
      hol.addEventListener("click", function () { GW.arrears(auth, { action: "support", option: "payment_holiday", months: Number(months.value) }).then(msg); });
      acts.appendChild(hol); acts.appendChild(document.createTextNode(" for ")); acts.appendChild(months);
      box.appendChild(acts);
      var more = el("p", { "class": "actions" });
      (CL.payments(record).mandate !== "active" ? ["new_mandate", "spread_arrears"] : ["spread_arrears"]).forEach(function (o) {
        var b = el("button", { type: "button", "class": "btn small secondary", id: "support-" + o }, CL.SUPPORT[o]);
        b.addEventListener("click", function () { GW.arrears(auth, { action: "support", option: o }).then(msg); });
        more.appendChild(b);
      });
      box.appendChild(more);
      box.appendChild(el("p", { "class": "muted" }, "You can also lower your cover or shorten your term under \"Make a change\", with no health questions, or tell us what's happening under \"Messages\". MoneyHelper (moneyhelper.org.uk) offers free, impartial help with money worries."));
      return box;
    }
    if (record.status === "lapsed" && record.lapse && record.lapse.status === "lapsed") {
      var pv = CL.reinstatePreview(record, today());
      if (pv.error || pv.decision === "too_late") return null;
      box.appendChild(el("h3", {}, "Restart your cover"));
      box.appendChild(el("p", {}, "Your cover ended on " + D.longDate(record.lapse.on) + ". You can restart it on the same terms by paying " + D.gbp(pv.owed_gbp) + "."));
      var q = null;
      if (pv.decision === "needs_declaration") {
        q = el("label", { "class": "cond-check" });
        var cb = el("input", { type: "checkbox", id: "health-unchanged" });
        q.appendChild(cb); q.appendChild(document.createTextNode(" My health hasn't changed since my cover ended: no new symptoms, diagnoses, tests or treatment."));
        box.appendChild(q);
      }
      var go = el("button", { type: "button", "class": "btn small", id: "reinstate-go" }, "Pay " + D.gbp(pv.owed_gbp) + " and restart my cover");
      go.addEventListener("click", function () {
        GW.arrears(auth, { action: "reinstate", health_unchanged: q ? $("health-unchanged").checked : undefined }).then(msg);
      });
      var pa = el("p", { "class": "actions" }); pa.appendChild(go); box.appendChild(pa);
      box.appendChild(el("p", { "class": "muted" }, "Demonstration: no money is taken."));
      return box;
    }
    if (record.status === "lapsed" && record.lapse && record.lapse.status === "referred") {
      box.appendChild(el("p", {}, "An underwriter is looking at your request to restart your cover."));
      return box;
    }
    return null;
  }

  // Section 13: the payment history, newest first, and the next collection.
  function paymentsBox() {
    var box = el("div", { id: "payments" });
    box.appendChild(el("h3", {}, "Your payments"));
    var pay = CL.payments(record);
    if (record.status === "in_force") {
      var plan = record.instalments, hol = record.holiday && record.holiday.months_left > 0 ? record.holiday.months_left : 0;
      var next = round2(record.monthly_premium + (plan && plan.left > 0 ? (plan.left === 1 ? plan.owed : plan.amount) : 0));
      box.appendChild(el("p", {}, hol
        ? "Payment holiday: nothing is collected on your next " + (hol > 1 ? hol + " payment dates" : "payment date") + ", from " + D.longDate(CL.nextDue(record)) + ". Your cover carries on."
        : "Next Direct Debit: " + D.gbp(next) + " on " + D.longDate(CL.nextDue(record)) + "."));
      if (plan && plan.left > 0) box.appendChild(el("p", {}, "This includes " + D.gbp(plan.left === 1 ? plan.owed : plan.amount) + " a month towards " +
        D.gbp(plan.owed) + " you missed, over the next " + plan.left + " payment" + (plan.left > 1 ? "s" : "") + " we collect. There's no fee or interest."));
    }
    if (!pay.history.length) { box.appendChild(el("p", { "class": "muted" }, "No premiums have been collected yet.")); return box; }
    var t = el("table", { "class": "examples", id: "payment-history" });
    t.innerHTML = "<thead><tr><th>Date</th><th>Amount</th><th>Result</th></tr></thead>";
    var tb = el("tbody");
    pay.history.slice(-12).reverse().forEach(function (h) {
      var tr = el("tr");
      tr.appendChild(el("td", {}, D.longDate(h.date)));
      tr.appendChild(el("td", {}, D.gbp(h.amount)));
      tr.appendChild(el("td", {}, h.holiday ? "Payment holiday" : h.reinstatement ? "Paid to restart cover" : h.paid ? (h.represented ? "Collected on the second try" : "Collected")
        : "Not paid: " + h.reason.toLowerCase() + (h.represented ? " (second try)" : "")));
      tb.appendChild(tr);
    });
    t.appendChild(tb);
    var wrap = el("div", { "class": "table-scroll" });
    wrap.appendChild(t);
    box.appendChild(wrap);
    return box;
  }

  function renderMessages(data) {
    var chat = $("chat");
    chat.innerHTML = "";
    (record.messages || []).forEach(function (m) {
      var li = el("li", { "class": m.from === "customer" ? "customer" : "staff" });
      li.appendChild(el("span", { "class": "who" }, WHO[m.from] + (m.signed_by && /simulated/.test(m.signed_by) ? " (simulated)" : "")));
      li.appendChild(document.createTextNode(m.text));
      chat.appendChild(li);
    });
    var w = $("waiting");
    w.innerHTML = "";
    clearTimeout(pollTimer);
    var waiting = (data && data.waiting) || [];
    waiting.forEach(function (item) {
      var box = el("div", { "class": "demo-box" });
      box.appendChild(el("h3", {}, "Demonstration: waiting for the " + item.role));
      var WHY = {
        vulnerable_customer: "A person looks at messages that suggest someone may need extra support.",
        complaint_rejection: "A person signs any final response that rejects a complaint.",
        lapse_flagged_customer: "This customer told us things are difficult, so a person decides before their cover ends. The agent proposes ending it, as the published rules allow.",
        credit_control_exception: "A holiday over 3 months, or a second within 12 months, goes beyond the published rules, so a person decides. The agent proposes agreeing it.",
        health_based_adverse_decision: "Restarting after 3 months with a change in health is a decision based on health data, so a person decides. The agent proposes a new application instead.",
      };
      var BUTTONS = {
        complaint_rejection: [["Agree: don't uphold", true], ["Overrule: uphold the complaint", false]],
        lapse_flagged_customer: [["Agree: end the cover", true], ["Overrule: keep it going another 30 days", false]],
        credit_control_exception: [["Agree the request", true], ["Offer the 3 months the rules allow", false]],
        health_based_adverse_decision: [["Agree: apply again", true], ["Overrule: restart the cover", false]],
      };
      box.appendChild(el("p", {}, (WHY[item.gate] || "") + " A labelled simulated " + item.role + " will act within a minute, agreeing with the agent, or you can play the " + item.role + " yourself."));
      var actions = el("p", { "class": "actions" });
      (BUTTONS[item.gate] || [["Offer support", true]]).forEach(function (o) {
        var b = el("button", { type: "button", "class": "btn secondary" }, o[0]);
        b.addEventListener("click", function () {
          GW.reviewContact(auth, item.id, o[1]).then(function (r) { if (r && r.httpStatus === 200) show(r); });
        });
        actions.appendChild(b);
      });
      box.appendChild(actions);
      box.appendChild(el("p", { "class": "muted" }, "Your decision is recorded as made by a visitor acting as the " + item.role + "."));
      w.appendChild(box);
    });
    if (waiting.length) pollTimer = setTimeout(refresh, 10000);
    $("message-form").hidden = local;
  }

  function show(data) {
    record = data.record;
    renderPolicy();
    renderMessages(data);
    renderEnd();
  }

  // ---- cancelling, and the demonstration control (section 7) ----------------------------------------------------------
  var lastEvents = null;
  var EVENT_TEXT = { collected: "Premium collected", missed: "Premium not paid: letters sent, cover carries on for 30 days",
    represented: "Premium collected on the second try", holiday: "Payment holiday: nothing collected, cover carries on",
    lapsed: "Grace period ended with premiums unpaid: cover ended", held: "Grace period extended: something was missing from the record",
    held_for_care_lead: "Grace period ended: waiting for the Customer care lead before anything changes",
    passed_to_claims: "Bank says the payer has died: no chasing, passed to claims", expired: "Policy reached its end date" };

  function eventsList() {
    var ul = el("ul", { id: "time-events" });
    var collected = lastEvents.filter(function (e) { return e.type === "collected"; }).length;
    if (collected) ul.appendChild(el("li", {}, collected + " premium" + (collected > 1 ? "s" : "") + " collected"));
    lastEvents.filter(function (e) { return e.type !== "collected"; }).forEach(function (e) { ul.appendChild(el("li", {}, D.longDate(e.date) + ": " + EVENT_TEXT[e.type])); });
    if (!lastEvents.length) ul.appendChild(el("li", {}, "No payments were due."));
    return ul;
  }

  function renderEnd() {
    var p = $("panel-end");
    p.innerHTML = "";
    if (local) { p.appendChild(el("p", { "class": "note" }, "Cancelling needs our online service, which couldn't be reached when this policy was set up.")); return; }
    if (record.status !== "in_force") {
      p.appendChild(el("h2", {}, "Your policy has ended"));
      var why = record.closure ? CL.PLAIN[record.closure.type] + ", " + D.longDate(record.closure.date) + "." : "A claim has been made on this policy.";
      p.appendChild(el("p", { id: "end-status" }, why));
      if (record.closure && record.closure.refund_gbp) p.appendChild(el("p", {}, "Refund: " + D.gbp(record.closure.refund_gbp) + "."));
      p.appendChild(el("p", {}, "Your letters are under \"Your policy\"."));
      if (lastEvents) p.appendChild(eventsList());
      return;
    }
    p.appendChild(el("h2", {}, "Cancel your policy"));
    p.appendChild(el("p", {}, CL.policyDate(record, today()) <= record.cancellation_window_ends
      ? "You can cancel at any time. Until " + D.longDate(record.cancellation_window_ends) + " we'll refund every premium you've paid. After that there's no refund, because the policy has no cash value."
      : "You can cancel at any time. Your 30-day cancellation period ended on " + D.longDate(record.cancellation_window_ends) + ", so there's no refund, because the policy has no cash value."));
    var sel = el("select", { id: "cancel-reason" });
    sel.appendChild(el("option", { value: "" }, "Choose one"));
    Object.keys(CL.REASONS).forEach(function (k) { sel.appendChild(el("option", { value: k }, CL.REASONS[k])); });
    p.appendChild(field("Why are you cancelling?", sel));
    var help = el("p", { "class": "note", id: "afford-help", hidden: "" },
      "If it's the cost, you could keep some cover for less by reducing your cover or shortening your term under \"Make a change\". MoneyHelper (moneyhelper.org.uk) offers free, impartial help with money worries.");
    p.appendChild(help);
    sel.addEventListener("change", function () { help.hidden = sel.value !== "afford"; });
    var acts = el("p", { "class": "actions" });
    var go = el("button", { type: "button", "class": "btn secondary", id: "cancel-go" }, "Cancel my policy");
    acts.appendChild(go); p.appendChild(acts);
    go.addEventListener("click", function () {
      var reason = sel.value;
      var problem = CL.cancelProblem(record, reason);
      if (problem) { errors($("acct-errors"), problem); return; }
      GW.cancel(auth, reason, false).then(function (r) {
        if (!r) { errors($("acct-errors"), "Sorry, we couldn't do that just now. Please try again."); return; }
        if (r.httpStatus !== 409) { errors($("acct-errors"), r.error); return; }
        errors($("acct-errors"), "");
        var old = $("cancel-confirm"); if (old) old.remove();
        var box = el("div", { "class": "note", id: "cancel-confirm" });
        box.appendChild(el("p", {}, r.preview.within_cancellation_window
          ? "Your policy will be cancelled from the start" + (r.preview.refund_gbp ? " and we'll refund " + D.gbp(r.preview.refund_gbp) + "." : ". No premiums have been collected yet, so there's nothing to refund.") + " You won't be covered."
          : "Your cover will end on " + D.longDate(r.preview.date) + ". There's no refund. You won't be covered from then on."));
        var yes = el("button", { type: "button", "class": "btn", id: "cancel-yes" }, "Yes, cancel my policy");
        yes.addEventListener("click", function () {
          GW.cancel(auth, reason, true).then(function (c) {
            if (c && c.httpStatus === 200) { refresh(); tab("end"); }
            else errors($("acct-errors"), (c && c.error) || "Sorry, we couldn't do that just now.");
          });
        });
        box.appendChild(yes);
        p.appendChild(box);
      });
    });

    // The demonstration control: clearly labelled, and only for this policy.
    var demo = el("div", { "class": "demo-box", id: "time-box" });
    demo.appendChild(el("h3", {}, "Demonstration: move this policy forward in time"));
    demo.appendChild(el("p", {}, "See what happens later in a policy's life without waiting. This only changes this policy's demonstration date (now " +
      D.longDate(CL.policyDate(record, today())) + "). Next payment due " + D.longDate(CL.nextDue(record)) + "."));
    var miss = el("label", { "class": "cond-check" }); var missBox = el("input", { type: "checkbox", id: "miss-next" });
    miss.appendChild(missBox); miss.appendChild(document.createTextNode(" Miss the next payment"));
    var stop = el("label", { "class": "cond-check" }); var stopBox = el("input", { type: "checkbox", id: "stop-paying" });
    stop.appendChild(stopBox); stop.appendChild(document.createTextNode(" Stop paying"));
    demo.appendChild(miss); demo.appendChild(stop);
    var why = el("p", {}); var whyLabel = el("label", { "for": "fail-reason" }, "If a payment fails, the bank says: ");
    var whySel = el("select", { id: "fail-reason" });
    var WHY = { "0": "Not enough money in the account (refer to payer)", "1": "The Direct Debit was cancelled (instruction cancelled)",
      "2": "The account holder has died (payer deceased)", B: "The account has closed (account closed)" };
    Object.keys(CL.REASON_CODES).forEach(function (k) { whySel.appendChild(el("option", { value: k }, WHY[k] || CL.REASON_CODES[k])); });
    why.appendChild(whyLabel); why.appendChild(whySel);
    demo.appendChild(why);
    var steps = el("p", { "class": "actions" });
    [["month", "Move forward a month"], ["year", "Move forward a year"], ["end", "Move to the end of the term"]].forEach(function (s) {
      var b = el("button", { type: "button", "class": "btn small secondary", id: "time-" + s[0] }, s[1]);
      b.addEventListener("click", function () {
        GW.demoTime(auth, s[0], { miss_next: missBox.checked, stop_paying: stopBox.checked, fail_reason: whySel.value }).then(function (r) {
          if (!r || r.httpStatus !== 200) { errors($("acct-errors"), (r && r.error) || "Sorry, we couldn't do that just now."); return; }
          lastEvents = r.events;
          refresh();
        });
      });
      steps.appendChild(b);
    });
    demo.appendChild(steps);
    if (lastEvents) demo.appendChild(eventsList());
    p.appendChild(demo);
  }

  function refresh() {
    GW.openPolicy(auth.number, auth.passcode).then(function (r) { if (r && r.httpStatus === 200) show(r); });
  }

  // ---- changes ---------------------------------------------------------------------------------------------------
  function field(label, input, hint) {
    var f = el("div", { "class": "field" });
    var l = el("label", { "class": "q", "for": input.id }, label);
    f.appendChild(l);
    if (hint) f.appendChild(el("p", { "class": "hint" }, hint));
    f.appendChild(input);
    return f;
  }
  function input(id, type, value, attrs) {
    var i = el("input", Object.assign({ id: id, type: type, autocomplete: "off" }, attrs || {}));
    if (value !== undefined && value !== null) i.value = value;
    return i;
  }

  function trustRows(box, trust) {
    var t = trust || { trustees: [""], beneficiaries: [{ name: "", relationship: "", share: 100 }] };
    var tr = el("div", { id: "ch-trustees" });
    t.trustees.concat([""]).slice(0, 3).forEach(function (name, i) {
      tr.appendChild(input("ch-trustee-" + i, "text", name, { "class": "trustee", maxlength: "80", "aria-label": "Trustee " + (i + 1) }));
    });
    box.appendChild(field("Trustees (as well as you)", tr, trust ? "Trustees can be added here but not removed." : "At least one other person, made-up names please."));
    var bens = el("div", { id: "ch-bens" });
    t.beneficiaries.concat([{ name: "", relationship: "", share: "" }]).slice(0, 5).forEach(function (b, i) {
      var row = el("div", { "class": "pair ben" });
      [["Name", "ben-name", b.name], ["Relationship", "ben-rel", b.relationship], ["Share (%)", "ben-share", b.share]].forEach(function (f) {
        var lab = el("label", {}, f[0] + " (person " + (i + 1) + ")");
        lab.appendChild(input("", f[1] === "ben-share" ? "number" : "text", f[2], { "class": f[1] }));
        row.appendChild(lab);
      });
      bens.appendChild(row);
    });
    box.appendChild(field("Beneficiaries", bens, "Shares must add up to 100%."));
  }
  function readTrust() {
    return {
      trustees: [].map.call(document.querySelectorAll("#ch-trustees .trustee"), function (i) { return i.value.trim(); }).filter(Boolean),
      beneficiaries: [].map.call(document.querySelectorAll("#ch-bens .ben"), function (row) {
        return { name: row.querySelector(".ben-name").value.trim(), relationship: row.querySelector(".ben-rel").value.trim(),
          share: Number(row.querySelector(".ben-share").value) };
      }).filter(function (b) { return b.name || b.relationship; }),
    };
  }

  function readChange(type) {
    if (type === "contact") return { type: type, address_line: $("ch-address").value, postcode: $("ch-postcode").value, email: $("ch-email").value };
    if (type === "payment_day") return { type: type, payment_day: Number($("ch-day").value) };
    if (type === "reduce_cover") return { type: type, sum_assured: Math.round(Number($("ch-sum").value)) };
    if (type === "shorten_term") return { type: type, term_years: Number($("ch-term").value) };
    return { type: "trust", trust: readTrust() };
  }

  function buildChangeForm() {
    var type = $("change-type").value, box = $("change-form");
    box.innerHTML = "";
    $("change-done").hidden = true;
    if (!type) return;
    if (type === "contact") {
      box.appendChild(field("First line of address", input("ch-address", "text", record.holder.address_line, { maxlength: "120" })));
      box.appendChild(field("Postcode", input("ch-postcode", "text", record.holder.postcode, { maxlength: "8", "class": "short" })));
      box.appendChild(field("Email address", input("ch-email", "email", record.holder.email, { maxlength: "80" })));
    } else if (type === "payment_day") {
      var sel = el("select", { id: "ch-day", "class": "short" });
      for (var d = 1; d <= 28; d++) sel.appendChild(el("option", { value: String(d) }, String(d)));
      sel.value = String(record.direct_debit.payment_day);
      box.appendChild(field("New payment day", sel, "Your next payment moves to this day, at least 14 days from today."));
    } else if (type === "reduce_cover") {
      box.appendChild(field("New amount of cover (£)", input("ch-sum", "number", "", { min: "1", inputmode: "numeric", "class": "short" }),
        "Now £" + record.sum_assured.toLocaleString("en-GB") + ". Your premium goes down; you don't need to answer any health questions."));
    } else if (type === "shorten_term") {
      var ts = el("select", { id: "ch-term", "class": "short" });
      for (var t = record.term_years - 1; t >= 5; t--) ts.appendChild(el("option", { value: String(t) }, t + " years"));
      box.appendChild(field("New term", ts, "Now " + record.term_years + " years, ending " + D.longDate(record.end_date) + "."));
    } else {
      trustRows(box, record.trust);
    }
    var priced = type === "reduce_cover" || type === "shorten_term";
    var actions = el("p", { "class": "actions" });
    var go = el("button", { type: "button", "class": "btn", id: "change-go" }, priced ? "See my new premium" : "Save this change");
    actions.appendChild(go);
    box.appendChild(actions);
    go.addEventListener("click", function () { submitChange(type, priced); });
  }

  function submitChange(type, priced) {
    var c = readChange(type), box = $("acct-errors");
    var problem = SV.changeProblem(record, c, rb, today());
    if (!problem && G.realDataReason(c)) problem = "Please use made-up details only: something you entered " + G.realDataReason(c) + ".";
    if (problem) { errors(box, problem); return; }
    errors(box, "");
    if (priced && !$("change-confirm")) {
      var p = SV.preview(record, c, rb);
      var note = el("div", { "class": "note", id: "change-confirm" });
      note.appendChild(el("p", {}, "Your new premium would be " + D.gbp(p.monthly_premium) + " a month (now " + D.gbp(record.monthly_premium) + ")" +
        (p.end_date ? ", and your cover would end on " + D.longDate(p.end_date) : "") + ". The change starts today."));
      var ok = el("button", { type: "button", "class": "btn" }, "Confirm this change");
      ok.addEventListener("click", function () { save(c, p.monthly_premium); });
      note.appendChild(ok);
      $("change-form").appendChild(note);
      return;
    }
    save(c, undefined);
  }

  function save(c, expected) {
    var done = function (rec) {
      record = rec;
      renderPolicy();
      $("change-form").innerHTML = "";
      $("change-type").value = "";
      $("change-done").textContent = "Done. Your change is saved and your documents have been updated.";
      $("change-done").hidden = false;
    };
    if (local) {
      var rec = SV.applyChange(record, c, rb, today());
      saveLocally(rec);
      done(rec);
      return;
    }
    GW.change(auth, c, expected).then(function (r) {
      if (!r) { errors($("acct-errors"), "Sorry, we couldn't save that just now. Please try again."); return; }
      if (r.httpStatus !== 200) { errors($("acct-errors"), r.error); return; }
      done(r.record);
    });
  }

  // ---- sign in ---------------------------------------------------------------------------------------------------
  function signedIn(r, number, passcode) {
    auth = { number: number, passcode: passcode };
    local = !!r.local;
    $("open-form").hidden = true;
    $("account").hidden = false;
    show(r);
    tab("policy");
  }

  function start() {
    window.loadRatingBasis().then(function (b) { rb = b; });
    ["policy", "change", "messages", "end"].forEach(function (t) { $("tab-" + t).addEventListener("click", function () { tab(t); }); });
    $("change-type").addEventListener("change", buildChangeForm);
    $("sign-out").addEventListener("click", function () { window.location.reload(); });
    $("message-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var text = $("message").value.trim();
      if (!text) return;
      var real = G.realDataReason(text);
      if (real) { errors($("acct-errors"), "Please use made-up details only: your message " + real + "."); return; }
      $("send").disabled = true;
      GW.message(auth, text).then(function (r) {
        $("send").disabled = false;
        if (!r) { errors($("acct-errors"), "Sorry, we couldn't send that just now. Please try again."); return; }
        if (r.httpStatus !== 200) { errors($("acct-errors"), r.error); return; }
        $("message").value = "";
        errors($("acct-errors"), "");
        refresh();
      });
    });
    $("open-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var number = $("policy-number").value.trim().toUpperCase(), passcode = $("passcode").value;
      if (!/^LL-\d{8}$/.test(number)) { errors($("errors"), "Enter your policy number, for example LL-12345674."); return; }
      if (!passcode) { errors($("errors"), "Enter your passcode."); return; }
      errors($("errors"), "");
      GW.openPolicy(number, passcode).then(function (r) {
        if (r && r.httpStatus === 200) return r;
        return openLocally(number, passcode).then(function (l) {
          if (l) return l;
          errors($("errors"), r && r.httpStatus === 429 ? r.error : "That policy number and passcode don't match.");
          return null;
        });
      }).then(function (r) { if (r) signedIn(r, number, passcode); });
    });
  }

  start();
})();
