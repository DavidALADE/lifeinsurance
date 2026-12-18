/* Larkfield Life application (build plan section 3).
 * Answers go to the underwriting manual (js/underwriting.js, the engine's manual). A free-text health answer is read by
 * the live AI gateway (or the published rules if it can't be reached) and the applicant confirms the reading.
 * Declines, postponements, referrals and cover over £500,000 are signed by a reviewer before the result is shown:
 * a labelled simulated reviewer, or the visitor playing the reviewer. */
(function () {
  "use strict";
  var U = window.LarkfieldUnderwriting, R = window.LarkfieldRating, HR = window.LarkfieldHealthReading;
  var G = window.LarkfieldGuard, GW = window.LarkfieldGateway;
  var $ = function (id) { return document.getElementById(id); };
  var LABELS = { ASTHMA: "Asthma", HYPERTENSION: "High blood pressure", T2_DIABETES: "Type 2 diabetes",
    DEPRESSION: "Depression or anxiety", CANCER_HISTORY: "Cancer", HEART_ATTACK: "Heart attack", OTHER: "Another condition you described" };
  var OCCUPATION_TEXT = {};
  var quote, rb, step = 1, applicationId = null, readingFor = null, readingDecisionId = null, local = null;

  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function showErrors(list) {
    var box = $("errors");
    box.innerHTML = "";
    if (!list.length) { box.classList.remove("show"); return; }
    var ul = el("ul");
    list.forEach(function (m) { ul.appendChild(el("li", {}, m)); });
    box.appendChild(ul); box.classList.add("show"); box.focus();
  }

  // ---- conditions list -------------------------------------------------------------------------------------
  function conditionRow(code) {
    var row = el("div", { "class": "cond", "data-code": code });
    var lab = el("label"), box = el("input", { type: "checkbox", id: "c-" + code });
    lab.appendChild(box); lab.appendChild(document.createTextNode(LABELS[code]));
    var badge = el("span", { "class": "from-ai", hidden: "" }, "From your description");
    lab.appendChild(badge);
    row.appendChild(lab);
    var f = el("div", { "class": "follow" });
    var r1 = el("div", { "class": "row" });
    var yl = el("label", { "for": "y-" + code }, "How many years ago was it diagnosed? ");
    r1.appendChild(yl);
    r1.appendChild(el("input", { type: "number", id: "y-" + code, min: "0", max: "80", inputmode: "numeric" }));
    r1.appendChild(el("span", { "class": "hint" }, "Enter 0 if it was this year."));
    f.appendChild(r1);
    var r2 = el("div", { "class": "row", role: "group", "aria-label": "Is it under control or fully treated now?" });
    r2.appendChild(el("span", {}, "Is it under control or fully treated now?"));
    var ch = el("div", { "class": "choice" });
    ["yes", "no"].forEach(function (v) {
      var l = el("label"), i = el("input", { type: "radio", name: "ctl-" + code, value: v });
      l.appendChild(i); l.appendChild(document.createTextNode(v === "yes" ? "Yes" : "No")); ch.appendChild(l);
    });
    r2.appendChild(ch); f.appendChild(r2);
    row.appendChild(f);
    box.addEventListener("change", function () { row.classList.toggle("on", box.checked); });
    return row;
  }

  function buildConditions() {
    var host = $("conditions");
    ["ASTHMA", "HYPERTENSION", "T2_DIABETES", "DEPRESSION", "CANCER_HISTORY", "HEART_ATTACK"].forEach(function (c) {
      host.appendChild(conditionRow(c));
    });
  }

  function ensureRow(code) {
    var row = document.querySelector('.cond[data-code="' + code + '"]');
    if (!row) { row = conditionRow(code); $("conditions").appendChild(row); }
    return row;
  }

  function tick(code, on) {
    var row = ensureRow(code), box = $("c-" + code);
    box.checked = on; row.classList.toggle("on", on);
    return row;
  }

  function readConditions(problems) {
    var out = [];
    document.querySelectorAll(".cond").forEach(function (row) {
      var code = row.getAttribute("data-code");
      if (!$("c-" + code).checked) return;
      var y = $("y-" + code).value, ctl = document.querySelector('input[name="ctl-' + code + '"]:checked');
      var years = parseInt(y, 10);
      if (y === "" || !(years >= 0 && years <= 80) || String(years) !== String(Number(y))) {
        problems.push(LABELS[code] + ": tell us how many years ago it was diagnosed.");
      }
      if (!ctl) problems.push(LABELS[code] + ": tell us whether it's under control now.");
      out.push({ code: code, years_since_diagnosis: years, controlled: ctl ? ctl.value === "yes" : null });
    });
    return out;
  }

  // ---- reading the free-text answer ----------------------------------------------------------------------
  function readFreeText(text) {
    var rules = function () { return { source: "rules", result: HR.rulesReading({ text: text }), decision_id: null }; };
    var start = applicationId ? Promise.resolve({ application_id: applicationId }) : GW.startApplication();
    return start.then(function (app) {
      if (app && app.application_id) applicationId = app.application_id;
      return GW.runTask("read_health_answer", { text: text }, applicationId);
    }).then(function (r) {
      if (!r || r.httpStatus !== 200 || !r.result) return rules();
      return r;
    }).catch(rules);
  }

  function applyReading(reading) {
    var found = reading.result.conditions.slice();
    // Unclear (including an AI reading that wasn't confirmed): an underwriter looks at the words as well.
    if (reading.result.unclear && !found.some(function (c) { return c.code === "OTHER"; })) found.push({ code: "OTHER", years_since_diagnosis: null, controlled: null });
    readingDecisionId = reading.decision_id || null;
    var note = $("reading");
    if (!found.length) {
      note.textContent = "We didn't find a medical condition in what you wrote, so we haven't added anything.";
      note.hidden = false;
      return [];
    }
    found.forEach(function (c) {
      var row = tick(c.code, true);
      row.querySelector(".from-ai").hidden = false;
      if (c.years_since_diagnosis !== null && $("y-" + c.code).value === "") $("y-" + c.code).value = c.years_since_diagnosis;
      if (c.controlled !== null && !document.querySelector('input[name="ctl-' + c.code + '"]:checked')) {
        document.querySelector('input[name="ctl-' + c.code + '"][value="' + (c.controlled ? "yes" : "no") + '"]').checked = true;
      }
    });
    note.textContent = "From what you wrote, we've added: " + found.map(function (c) { return LABELS[c.code]; }).join(", ") +
      ". Please check these in your answers below." + (found.some(function (c) { return c.code === "OTHER"; })
        ? " We couldn't match part of what you wrote to our list, so an underwriter will look at it." : "");
    note.hidden = false;
    return found;
  }

  // ---- steps ---------------------------------------------------------------------------------------------
  function show(n) {
    step = n;
    document.querySelectorAll("fieldset[data-step]").forEach(function (f) { f.hidden = Number(f.getAttribute("data-step")) !== n; });
    document.querySelectorAll(".steps li").forEach(function (li) {
      var s = Number(li.getAttribute("data-step"));
      li.className = s === n ? "current" : s < n ? "done" : "";
      if (s === n) li.setAttribute("aria-current", "step"); else li.removeAttribute("aria-current");
    });
    showErrors([]);
    var h = document.querySelector('fieldset[data-step="' + n + '"] h2');
    if (h) { h.setAttribute("tabindex", "-1"); h.focus(); }
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function textFields() { return ["first-name", "last-name", "email", "postcode", "other-health"].map(function (id) { return $(id).value; }); }

  function checkRealData() {
    var problems = [];
    textFields().forEach(function (v) {
      var r = G.realDataReason(v);
      if (r && problems.indexOf(r) < 0) problems.push("Please use made-up details only: something you entered " + r + ".");
    });
    return problems;
  }

  function validateStep1() {
    var p = [];
    if (!$("first-name").value.trim()) p.push("Enter a first name (a made-up one is fine).");
    if (!$("last-name").value.trim()) p.push("Enter a last name.");
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test($("email").value.trim())) p.push("Enter an email address, for example sam@example.com.");
    if (!/^[A-Za-z]{1,2}\d[A-Za-z\d]?\s*\d[A-Za-z]{2}$/.test($("postcode").value.trim())) p.push("Enter a UK postcode, for example LS1 4AP.");
    if (!$("occupation").value) p.push("Choose the kind of work you do.");
    return p.concat(checkRealData());
  }

  function healthAnswers(problems) {
    var h = Number($("height").value), w = Number($("weight").value), u = $("units").value;
    if (!(h >= 120 && h <= 230)) problems.push("Enter your height in centimetres, between 120 and 230.");
    if (!(w >= 30 && w <= 300)) problems.push("Enter your weight in kilograms, between 30 and 300.");
    var units = parseInt(u, 10);
    if (u === "" || !(units >= 0 && units <= 200)) problems.push("Enter how many units of alcohol you drink a week (0 if none).");
    var sm = document.querySelector("input[name=smoker]:checked"), fam = document.querySelector("input[name=family]:checked");
    if (!sm) problems.push("Tell us whether you've smoked or used nicotine in the last 12 months.");
    if (!fam) problems.push("Answer the question about your family's heart health.");
    var conditions = readConditions(problems);
    return { height_cm: h, weight_kg: w, units_alcohol_per_week: units, occupation_class: Number($("occupation").value),
      family_history_early_heart_disease: fam ? fam.value === "yes" : null, conditions: conditions,
      smoker: sm ? sm.value === "yes" : null };
  }

  function step2Next() {
    var text = $("other-health").value.trim();
    var real = checkRealData();
    if (real.length) { showErrors(real); return; }
    var go = function () {
      var problems = [];
      healthAnswers(problems);
      if (problems.length) { showErrors(problems); return; }
      buildReview(); show(3);
    };
    if (text && text !== readingFor) {
      var btn = document.querySelector('fieldset[data-step="2"] [data-next]');
      btn.disabled = true; btn.textContent = "Checking your answers…";
      readFreeText(text).then(function (reading) {
        readingFor = text;
        var found = applyReading(reading);
        btn.disabled = false; btn.textContent = "Continue";
        var problems = [];
        healthAnswers(problems);
        if (found.length && problems.length) {
          showErrors(["We've added what you described to the list above. Please answer the questions for each one."].concat(problems));
          return;
        }
        go();
      });
      return;
    }
    if (!text) { readingFor = null; readingDecisionId = null; $("reading").hidden = true; }
    go();
  }

  function buildReview() {
    var a = healthAnswers([]), dl = $("review");
    dl.innerHTML = "";
    var occ = $("occupation");
    var rows = [
      ["Name", $("first-name").value.trim() + " " + $("last-name").value.trim()], ["Email", $("email").value.trim()],
      ["Postcode", $("postcode").value.trim().toUpperCase()], ["Work", occ.options[occ.selectedIndex].text],
      ["Height and weight", a.height_cm + "cm, " + a.weight_kg + "kg"], ["Smoked or used nicotine in the last 12 months", a.smoker ? "Yes" : "No"],
      ["Alcohol", a.units_alcohol_per_week + " units a week"],
      ["Conditions", a.conditions.length ? a.conditions.map(function (c) {
        return LABELS[c.code] + " (diagnosed " + (c.years_since_diagnosis === 0 ? "this year" : c.years_since_diagnosis + " year" + (c.years_since_diagnosis === 1 ? "" : "s") + " ago") +
          ", " + (c.controlled ? "under control" : "not under control") + ")";
      }).join("; ") : "None"],
      ["Anything else", $("other-health").value.trim() || "Nothing"],
      ["Family history of early heart disease", a.family_history_early_heart_disease ? "Yes" : "No"],
    ];
    rows.forEach(function (r) { dl.appendChild(el("dt", {}, r[0])); dl.appendChild(el("dd", {}, r[1])); });
  }

  // ---- decision ----------------------------------------------------------------------------------------------
  function requestBody() {
    var a = healthAnswers([]);
    return {
      application_id: applicationId, reading_decision_id: readingDecisionId,
      quote: { sum_assured: quote.sum, term: quote.term, smoker: a.smoker, age_next_birthday: quote.age_next_birthday },
      answers: { height_cm: a.height_cm, weight_kg: a.weight_kg, units_alcohol_per_week: a.units_alcohol_per_week,
        occupation_class: a.occupation_class, family_history_early_heart_disease: a.family_history_early_heart_disease,
        conditions: a.conditions },
    };
  }

  // Used only when the gateway can't be reached: the same manual and the same sign-off rules, in the browser.
  var Local = {
    TIMING: { gp: 20, sign: 45 },
    underwrite: function (body) {
      var a = body.answers, q = body.quote;
      var rating = U.manualRating({ bmi: U.bmi(a.height_cm, a.weight_kg), units_alcohol_per_week: a.units_alcohol_per_week,
        conditions: a.conditions, family_history_early_heart_disease: a.family_history_early_heart_disease }, a.occupation_class);
      var gate = U.gateFor(rating.outcome, q.sum_assured);
      local = { id: "U-OFFLINE-" + Math.random().toString(16).slice(2, 10), at: Date.now(), quote: q, rating: rating, gate: gate,
        stage: gate === "underwriting_referral" ? "gp_report" : gate ? "awaiting_sign_off" : "decided" };
      if (!gate) local.final = { outcome: rating.outcome, rating_multiplier: rating.rating_multiplier };
      return Promise.resolve(Local.view());
    },
    status: function () {
      var age = (Date.now() - local.at) / 1000;
      if (local.stage === "gp_report" && age >= Local.TIMING.gp) local.stage = "awaiting_sign_off";
      else if (local.stage === "awaiting_sign_off" && age >= Local.TIMING.sign) Local.sign(true, "simulated");
      return Promise.resolve(Local.view());
    },
    sign: function (agree, who) {
      local.final = U.reviewOutcome(local.gate, local.rating, agree);
      local.stage = "decided"; local.signer = who;
    },
    reviewCase: function () {
      return Promise.resolve({ httpStatus: 200, stage: local.stage, gate: local.gate, role: local.gate === "large_sum_assured" ? "Chief Underwriting Officer" : "Underwriter",
        proposal: local.rating, if_agree: U.reviewOutcome(local.gate, local.rating, true), if_overrule: U.reviewOutcome(local.gate, local.rating, false) });
    },
    review: function (id, agree) {
      if (local.stage !== "awaiting_sign_off") return Promise.resolve({ httpStatus: 409, error: "This application is not waiting for a reviewer." });
      Local.sign(agree, "visitor");
      return Promise.resolve(Local.view());
    },
    view: function () {
      var v = { httpStatus: 200, id: local.id, stage: local.stage };
      if (local.stage !== "decided") return v;
      var f = local.final, offered = f.outcome === "accept" || f.outcome === "rate_up", q = local.quote;
      v.outcome = f.outcome;
      v.standard_monthly = R.ratedMonthlyPremium(rb, q.age_next_birthday, q.term, q.sum_assured, q.smoker, 1.0);
      v.monthly = offered ? R.ratedMonthlyPremium(rb, q.age_next_birthday, q.term, q.sum_assured, q.smoker, f.rating_multiplier) : null;
      v.reasons = f.outcome === "accept" ? [] : U.plainReasons(local.rating.reasons);
      if (f.outcome === "postpone" && U.needsMedicalEvidence(local.rating)) v.evidence_needed = true;
      return v;
    },
  };

  var api = GW;
  function decide() {
    var body = requestBody();
    var out = $("outcome");
    $("apply-form").hidden = true; out.hidden = false;
    renderWaiting("Thanks. We're looking at your application now.");
    GW.underwrite(body).then(function (r) {
      if (r && r.httpStatus === 400) {
        $("apply-form").hidden = false; out.hidden = true; show(2); showErrors([r.error]); return null;
      }
      if (!r || r.httpStatus !== 200) { api = Local; return Local.underwrite(body); }
      return r;
    }).then(function (r) { if (r) follow(r); });
  }

  var pollTimer = null;
  function follow(r) {
    if (r.stage === "decided") { renderDecision(r); return; }
    renderPending(r);
    clearTimeout(pollTimer);
    pollTimer = setTimeout(function () {
      (api === Local ? Local.status() : GW.underwritingStatus(r.id)).then(function (s) { follow(s && s.httpStatus === 200 ? s : r); });
    }, 3000);
  }

  function renderWaiting(text) {
    var out = $("outcome");
    out.innerHTML = "";
    var w = el("div", { "class": "waiting" });
    w.appendChild(el("span", { "class": "spinner", "aria-hidden": "true" }));
    w.appendChild(el("p", {}, text));
    out.appendChild(w);
  }

  var reviewerOpen = false;
  function renderPending(r) {
    if (reviewerOpen) return;
    renderWaiting(r.stage === "gp_report"
      ? "We've asked your GP for a short report (in this demonstration, a simulated one). This page will update by itself."
      : "One of our underwriters is reviewing your application. This usually takes about a minute, and this page will update by itself.");
    var out = $("outcome");
    out.appendChild(el("p", { "class": "muted" }, "Application reference " + r.id));
    if (r.stage === "awaiting_sign_off") {
      var box = el("div", { "class": "demo-box" });
      box.appendChild(el("h3", {}, "Demonstration: you can play the underwriter"));
      box.appendChild(el("p", {}, "At Larkfield Life, decisions like this one are checked by a person before you're told. In this demo a simulated reviewer signs within a minute, or you can review it yourself."));
      var b = el("button", { "class": "btn secondary", type: "button" }, "Review this application");
      b.addEventListener("click", function () { openReviewer(r.id); });
      var a = el("p", { "class": "actions" }); a.appendChild(b); box.appendChild(a);
      out.appendChild(box);
    }
  }

  var OUTCOME_TEXT = { accept: "offer cover at the quoted price", rate_up: "offer cover at a higher price",
    postpone: "postpone the decision", decline: "decline the application" };

  function openReviewer(id) {
    (api === Local ? Local.reviewCase() : GW.reviewCase(id)).then(function (c) {
      if (!c || c.httpStatus !== 200 || c.stage !== "awaiting_sign_off") return;
      reviewerOpen = true;
      var out = $("outcome");
      out.innerHTML = "";
      out.appendChild(el("h2", {}, "Review as the " + c.role + " (demonstration)"));
      out.appendChild(el("p", {}, "The underwriting manual proposes: " + OUTCOME_TEXT[c.proposal.outcome] +
        (c.proposal.outcome === "rate_up" ? " (" + Math.round((c.proposal.rating_multiplier - 1) * 100) + "% extra risk)" : "") + "."));
      var reasons = U.plainReasons(c.proposal.reasons);
      if (reasons.length) out.appendChild(el("p", {}, "Because of: " + reasons.join(", ") + "."));
      if (c.gate === "large_sum_assured") out.appendChild(el("p", {}, "This needs the Chief Underwriting Officer because the cover is over £500,000."));
      out.appendChild(el("p", { "class": "muted" }, "If you agree: " + OUTCOME_TEXT[c.if_agree.outcome] + ". If you overrule: " + OUTCOME_TEXT[c.if_overrule.outcome] + "."));
      var note = el("textarea", { rows: "2", maxlength: "300", "aria-label": "Your note (optional)", placeholder: "Your note (optional)" });
      out.appendChild(note);
      var actions = el("p", { "class": "actions" });
      [["Agree with the manual", true], ["Overrule", false]].forEach(function (o) {
        var btn = el("button", { "class": o[1] ? "btn" : "btn secondary", type: "button" }, o[0]);
        btn.addEventListener("click", function () {
          (api === Local ? Local.review(id, o[1]) : GW.review(id, o[1], note.value)).then(function (r) {
            reviewerOpen = false;
            if (r && r.httpStatus === 200) { clearTimeout(pollTimer); follow(r); }
            else follow({ id: id, stage: "awaiting_sign_off" });
          });
        });
        actions.appendChild(btn);
      });
      out.appendChild(actions);
      out.appendChild(el("p", { "class": "muted" }, "Your decision is recorded as made by a visitor acting as the " + c.role + "."));
    });
  }

  function renderDecision(r) {
    clearTimeout(pollTimer);
    var out = $("outcome");
    out.innerHTML = "";
    $("quote-box").hidden = true;
    var p = function (t, cls) { out.appendChild(el("p", cls ? { "class": cls } : {}, t)); };
    if (r.outcome === "accept" || r.outcome === "rate_up") {
      out.appendChild(el("h2", { "class": "outcome-head" }, "Good news: we can offer you cover"));
      out.appendChild(el("p", { "class": "price" }, window.formatGBP(r.monthly))).appendChild(el("small", {}, " a month"));
      p("£" + quote.sum.toLocaleString("en-GB") + " of level term life cover for " + quote.term + " years.");
      if (r.outcome === "rate_up") {
        p("This is more than our standard price of " + window.formatGBP(r.standard_monthly) + " a month because of " + r.reasons.join(", ") + ".");
        p("If your health changes, you can ask us to look at your price again.", "muted");
      } else p("That's the price you were quoted.");
      var smoker = document.querySelector("input[name=smoker]:checked").value === "yes";
      try {
        sessionStorage.setItem("larkfield_offer", JSON.stringify({ id: r.id, monthly: r.monthly, standard_monthly: r.standard_monthly,
          outcome: r.outcome, sum: quote.sum, term: quote.term, smoker: smoker, age_next_birthday: quote.age_next_birthday,
          basis: rb.basis.id, decided_at: new Date().toISOString(),
          rating_multiplier: api === Local && local && local.final ? local.final.rating_multiplier : null }));
      } catch (e) { /* ignore */ }
      p("Your offer is valid for 30 days. Setting up your policy takes about five minutes: we'll confirm your identity, set up your Direct Debit and give you your documents.");
      var go = el("p", { "class": "actions" });
      go.appendChild(el("a", { "class": "btn", href: "onboard.html", id: "accept-offer" }, "Accept and set up your policy"));
      out.appendChild(go);
    } else if (r.outcome === "postpone") {
      out.appendChild(el("h2", { "class": "outcome-head" }, "We can't offer cover at the moment"));
      if (r.evidence_needed) {
        p("Because of " + r.reasons.join(", ") + ", we need more medical information before we can make a decision. This is a postponement, not a refusal.");
        p("Our underwriting manual doesn't cover this condition, so an underwriter won't set a price without a report from a specialist or your GP. In this demonstration no report is requested. You're welcome to apply again.");
      } else {
        p("We're sorry. Because of " + r.reasons.join(", ") + ", we need to wait before we can make a decision. This is a postponement, not a refusal.");
        p("You're welcome to apply again later. For a recent heart attack that's usually after a year; after cancer, usually five years from diagnosis.");
      }
      signpost(out);
    } else {
      out.appendChild(el("h2", { "class": "outcome-head" }, "We're sorry, we can't offer you cover"));
      p("Because of " + r.reasons.join(", ") + ", we're unable to offer life cover on this application. An underwriter reviewed this decision.");
      p("You can ask us to explain the decision in more detail, or ask for it to be looked at again.");
      signpost(out);
    }
    p("Application reference " + r.id, "muted");
  }

  function signpost(out) {
    var s = el("p", { "class": "note" });
    s.appendChild(document.createTextNode("Other insurers may be able to help. "));
    var a = el("a", { href: "https://www.moneyhelper.org.uk/en/everyday-money/insurance/life-insurance" }, "MoneyHelper");
    s.appendChild(a);
    s.appendChild(document.createTextNode(", a free government-backed service, explains your options, including specialist brokers."));
    out.appendChild(s);
  }

  // ---- start -----------------------------------------------------------------------------------------------
  function start() {
    try { quote = JSON.parse(sessionStorage.getItem("larkfield_quote") || "null"); } catch (e) { quote = null; }
    if (!quote) { $("no-quote").hidden = false; $("head-note").hidden = true; return; }
    window.loadRatingBasis().then(function (basis) {
      rb = basis;
      $("quote-box").hidden = false;
      $("quote-price").innerHTML = "";
      $("quote-price").appendChild(document.createTextNode(window.formatGBP(quote.monthly)));
      $("quote-price").appendChild(el("small", {}, " a month"));
      [["Cover", "£" + quote.sum.toLocaleString("en-GB")], ["Term", quote.term + " years"], ["Smoker", quote.smoker ? "Yes" : "No"]]
        .forEach(function (r) { var li = el("li"); li.appendChild(el("span", {}, r[0])); li.appendChild(el("strong", {}, r[1])); $("quote-summary").appendChild(li); });
      $("quote-ref").textContent = quote.ref;
      buildConditions();
      document.querySelector('input[name=smoker][value="' + (quote.smoker ? "yes" : "no") + '"]').checked = true;
      document.querySelectorAll("input[name=smoker]").forEach(function (i) {
        i.addEventListener("change", function () {
          var now = i.value === "yes", n = $("smoker-change");
          if (now === quote.smoker) { n.hidden = true; return; }
          var m = R.monthlyPremium(rb, quote.age_next_birthday, quote.term, quote.sum, now);
          n.textContent = "This changes your standard price to " + window.formatGBP(m) + " a month.";
          n.hidden = false;
        });
      });
      $("apply-form").hidden = false;
      show(1);
    });
    document.querySelectorAll("[data-back]").forEach(function (b) { b.addEventListener("click", function () { show(step - 1); }); });
    document.querySelectorAll("[data-next]").forEach(function (b) {
      b.addEventListener("click", function () {
        if (step === 1) { var p = validateStep1(); if (p.length) showErrors(p); else show(2); }
        else if (step === 2) step2Next();
        else if (step === 3) show(4);
      });
    });
    $("apply-form").addEventListener("submit", function (e) {
      e.preventDefault();
      var p = [];
      if (!$("decl-true").checked) p.push("Confirm that your answers are true and complete.");
      if (!$("decl-gp").checked) p.push("Confirm that we may ask your GP for a report.");
      if (!$("decl-demo").checked) p.push("Confirm that you understand this is a demonstration.");
      if (p.length) { showErrors(p); return; }
      try {
        sessionStorage.setItem("larkfield_applicant", JSON.stringify({ first_name: $("first-name").value.trim(),
          last_name: $("last-name").value.trim(), email: $("email").value.trim(), postcode: $("postcode").value.trim() }));
      } catch (e) { /* ignore */ }
      decide();
    });
  }

  start();
})();
