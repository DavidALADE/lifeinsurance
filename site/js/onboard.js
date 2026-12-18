/* Larkfield Life: set up a policy from an offer (build plan section 4).
 * The live service issues the policy from its own underwriting record, so the price can't be changed here.
 * If the service can't be reached (or the offer was made in this browser), the same rules run in the browser
 * and the policy is kept in this browser only. */
(function () {
  "use strict";
  var O = window.LarkfieldOnboarding, D = window.LarkfieldDocuments, G = window.LarkfieldGuard, GW = window.LarkfieldGateway;
  var V = window.LarkfieldPolicyView, el = V.el;
  var $ = function (id) { return document.getElementById(id); };
  var offer, step = 1;
  var LOCAL_KEY = "larkfield_local_policies";

  // Today's date where the visitor is, as the quote used it.
  function today() { var d = new Date(); return d.getFullYear() + "-" + String(d.getMonth() + 1).padStart(2, "0") + "-" + String(d.getDate()).padStart(2, "0"); }

  function showErrors(list) {
    var box = $("errors");
    box.innerHTML = "";
    if (!list.length) { box.classList.remove("show"); return; }
    var ul = el("ul");
    list.forEach(function (m) { ul.appendChild(el("li", {}, m)); });
    box.appendChild(el("p", {}, "Please check the following:"));
    box.appendChild(ul);
    box.classList.add("show");
    box.focus();
  }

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

  function radio(name) { var r = document.querySelector("input[name=" + name + "]:checked"); return r ? r.value : null; }

  function holder() {
    return { first_name: $("first-name").value.trim(), last_name: $("last-name").value.trim(), date_of_birth: $("dob").value,
      address_line: $("address").value.trim(), postcode: $("postcode").value.trim(), email: $("email").value.trim() };
  }
  function needs() { return { purpose: radio("purpose"), shape: radio("shape"), understands_no_cash_value: $("no-cash").checked }; }
  function directDebit() {
    return { account_holder: $("acct-name").value.trim(), sort_code: $("sort-code").value.trim(), account_number: $("acct-number").value.trim(),
      payment_day: Number($("pay-day").value), mandate: $("mandate").checked };
  }
  function trust() {
    if (radio("trust") !== "yes") return null;
    return {
      trustees: [].map.call(document.querySelectorAll(".trustee"), function (i) { return i.value.trim(); }).filter(Boolean),
      beneficiaries: [].map.call(document.querySelectorAll(".ben"), function (row) {
        return { name: row.querySelector(".ben-name").value.trim(), relationship: row.querySelector(".ben-rel").value.trim(),
          share: Number(row.querySelector(".ben-share").value) };
      }).filter(function (b) { return b.name || b.relationship || b.share; }),
    };
  }

  function realData(value) {
    var r = G.realDataReason(value);
    return r ? ["Please use made-up details only: something you entered " + r + "."] : [];
  }

  function checkStep(n) {
    var p;
    if (n === 1) {
      var h = holder();
      p = O.holderProblem(h);
      if (p) return [p];
      if (O.ageNextBirthday(h.date_of_birth, today()) !== offer.age_next_birthday) {
        return ["That date of birth makes you " + (O.ageNextBirthday(h.date_of_birth, today()) - 1) + ", but your price is for age " +
          (offer.age_next_birthday - 1) + ". Please check it, or get a new quote."];
      }
      return realData(h);
    }
    if (n === 2) { p = O.needsProblem(needs()); return p ? [p] : []; }
    if (n === 3) { p = O.bankProblem(directDebit()); return p ? [p] : realData($("acct-name").value); }
    if (n === 4) { p = O.trustProblem(trust()); return p ? [p] : realData(trust()); }
    return [];
  }

  // The record as it will be, for the key facts and statement the customer reads before accepting.
  function preview(number) {
    return O.buildPolicy({ policy_number: number || "(given when you accept)", today: today(), term: offer.term, sum_assured: offer.sum,
      smoker: offer.smoker, monthly: offer.monthly, standard_monthly: offer.standard_monthly, outcome: offer.outcome,
      underwriting_id: offer.id, basis: offer.basis, age_next_birthday: offer.age_next_birthday,
      rating_multiplier: offer.rating_multiplier === undefined ? null : offer.rating_multiplier, holder: holder(), direct_debit: directDebit(), needs: needs(), trust: trust(),
      checks: ["ID_CHECK_PASSED_SYNTHETIC", "SANCTIONS_CLEAR_SYNTHETIC"] });
  }

  function buildReview() {
    var r = preview(), dl = $("review");
    dl.innerHTML = "";
    [["Name", r.holder.first_name + " " + r.holder.last_name], ["Date of birth", D.longDate(r.holder.date_of_birth)],
      ["Cover", "£" + r.sum_assured.toLocaleString("en-GB") + " for " + r.term_years + " years"], ["Monthly premium", D.gbp(r.monthly_premium)],
      ["Cover starts", D.longDate(r.start_date) + " (today)"], ["First payment", D.longDate(r.direct_debit.first_collection)],
      ["In trust", r.trust ? "Yes, " + r.trust.beneficiaries.map(function (b) { return b.name + " " + b.share + "%"; }).join(", ") : "No"]]
      .forEach(function (x) { dl.appendChild(el("dt", {}, x[0])); dl.appendChild(el("dd", {}, x[1])); });
  }

  // ---- trust rows ---------------------------------------------------------------------------------------------
  function addBeneficiary() {
    var n = document.querySelectorAll(".ben").length + 1;
    if (n > 5) return;
    var row = el("div", { "class": "pair ben" });
    [["Name", "ben-name", "text", 80], ["Relationship", "ben-rel", "text", 40], ["Share (%)", "ben-share", "number", 3]].forEach(function (f) {
      var label = el("label", {}, f[0] + " (person " + n + ")");
      var input = el("input", { type: f[2], "class": f[1], autocomplete: "off", maxlength: String(f[3]) });
      if (f[2] === "number") { input.setAttribute("min", "1"); input.setAttribute("max", "100"); input.setAttribute("inputmode", "numeric"); }
      label.appendChild(input);
      row.appendChild(label);
    });
    $("beneficiaries").appendChild(row);
    if (n === 5) $("add-ben").hidden = true;
  }
  function addTrustee() {
    var n = document.querySelectorAll(".trustee").length + 1;
    if (n > 3) return;
    $("trustees").appendChild(el("input", { type: "text", "class": "trustee", autocomplete: "off", maxlength: "80", "aria-label": "Trustee " + n }));
    if (n === 3) $("add-trustee").hidden = true;
  }

  // ---- issuing ---------------------------------------------------------------------------------------------------
  function luhn(digits) {
    var sum = 0;
    digits.slice().reverse().forEach(function (d, i) { var v = i % 2 === 0 ? d * 2 : d; if (v > 9) v -= 9; sum += v; });
    return (10 - (sum % 10)) % 10;
  }
  function localNumber() {
    var d = [].map.call(crypto.getRandomValues(new Uint8Array(7)), function (b) { return b % 10; });
    return "LL-" + d.join("") + luhn(d);
  }
  function sha(text) {
    return crypto.subtle.digest("SHA-256", new TextEncoder().encode(text)).then(function (b) {
      return [].map.call(new Uint8Array(b), function (x) { return x.toString(16).padStart(2, "0"); }).join("");
    });
  }

  // The same checks and record as the live service, kept in this browser.
  function issueLocally(body) {
    var check = O.idCheck(body.holder, offer.age_next_birthday, today());
    if (!check.passed) {
      var msg = check.reasons[0] === "SANCTIONS_MATCH" ? "We need to check a few more details before we can set up your policy. In a real firm, someone from our team would contact you. In this demonstration, the name TEST SANCTIONED is on our simulated sanctions list."
        : "The date of birth you gave doesn't match the age your price was worked out for. Please get a new quote with your correct age.";
      return Promise.resolve({ httpStatus: 200, issued: false, message: msg });
    }
    var number = localNumber(), record = preview(number);
    record.checks = check.reasons;
    return sha(number + "|" + body.passcode).then(function (h) {
      var all = {};
      try { all = JSON.parse(localStorage.getItem(LOCAL_KEY) || "{}"); } catch (e) { /* ignore */ }
      all[number] = { hash: h, record: record, local: true };
      try { localStorage.setItem(LOCAL_KEY, JSON.stringify(all)); } catch (e) { /* ignore */ }
      return { httpStatus: 200, issued: true, policy_number: number, record: record, local: true };
    });
  }

  function accept() {
    var p = [];
    if (!$("docs-read").checked) p.push("Confirm you've read the key facts and the demands and needs statement.");
    var pc = $("passcode").value;
    if (pc.length < 6) p.push("Choose a passcode of at least 6 characters.");
    else if (pc !== $("passcode2").value) p.push("The two passcodes don't match.");
    if (p.length) { showErrors(p); return; }
    var body = { underwriting_id: offer.id, passcode: pc, documents_read: true, holder: holder(), needs: needs(),
      direct_debit: directDebit(), trust: trust() };
    $("accept").disabled = true;
    var live = /^U-[0-9a-f]{16}$/.test(offer.id);
    (live ? GW.onboard(body) : Promise.resolve(null)).then(function (r) {
      if (r && r.httpStatus >= 400 && r.httpStatus < 500) { $("accept").disabled = false; showErrors([r.error]); return null; }
      return r && r.httpStatus === 200 ? r : issueLocally(body);
    }).then(function (r) { if (r) renderResult(r); });
  }

  function renderResult(r) {
    var out = $("result");
    $("onboard-form").hidden = true; $("offer-box").hidden = true; out.hidden = false; out.innerHTML = "";
    if (!r.issued) {
      out.appendChild(el("h2", { "class": "outcome-head" }, "We need a few more details"));
      out.appendChild(el("p", {}, r.message));
      out.appendChild(el("p", { "class": "muted" }, "Your cover has not started and no payment will be taken."));
      return;
    }
    var rec = r.record;
    try { sessionStorage.removeItem("larkfield_offer"); } catch (e) { /* ignore */ }
    out.appendChild(el("h2", { "class": "outcome-head" }, "Your cover has started"));
    var num = el("p", { "class": "policy-number" });
    num.appendChild(document.createTextNode("Your policy number is "));
    num.appendChild(el("strong", { id: "policy-number" }, rec.policy_number));
    out.appendChild(num);
    out.appendChild(el("p", {}, "Please keep it with your passcode: you'll need both to see your policy. We've also sent your documents to " + rec.holder.email + " (in this demonstration, no email is sent)."));
    out.appendChild(V.summary(rec));
    out.appendChild(el("h3", {}, "Your documents"));
    out.appendChild(V.documentsList(rec));
    if (r.local) out.appendChild(el("p", { "class": "note" }, "Our online service couldn't be reached, so your policy is saved in this browser only."));
    out.appendChild(el("p", { "class": "muted" }, "Changed your mind? You can cancel for a full refund until " + D.longDate(rec.cancellation_window_ends) + "."));
    out.focus();
  }

  // ---- start -----------------------------------------------------------------------------------------------------
  function paymentDays() {
    for (var d = 1; d <= 28; d++) $("pay-day").appendChild(el("option", { value: String(d) }, String(d)));
    var upd = function () {
      $("first-payment").textContent = "Your first payment would be on " + D.longDate(O.firstCollection(today(), Number($("pay-day").value))) + ".";
    };
    $("pay-day").addEventListener("change", upd);
    upd();
  }

  function start() {
    try { offer = JSON.parse(sessionStorage.getItem("larkfield_offer") || "null"); } catch (e) { offer = null; }
    if (!offer) { $("no-offer").hidden = false; $("head-note").hidden = true; return; }
    var who = {};
    try { who = JSON.parse(sessionStorage.getItem("larkfield_applicant") || "{}"); } catch (e) { /* ignore */ }
    var q = {};
    try { q = JSON.parse(sessionStorage.getItem("larkfield_quote") || "{}"); } catch (e) { /* ignore */ }
    $("first-name").value = who.first_name || ""; $("last-name").value = who.last_name || "";
    $("dob").value = q.date_of_birth || "";
    $("postcode").value = who.postcode || ""; $("email").value = who.email || "";
    $("acct-name").value = ((who.first_name || "") + " " + (who.last_name || "")).trim();
    $("quoted-age").textContent = "age " + offer.age_next_birthday;
    $("offer-price").appendChild(document.createTextNode(D.gbp(offer.monthly)));
    $("offer-price").appendChild(el("small", {}, " a month"));
    [["Cover", "£" + offer.sum.toLocaleString("en-GB")], ["Term", offer.term + " years"], ["Smoker", offer.smoker ? "Yes" : "No"]]
      .forEach(function (r) { var li = el("li"); li.appendChild(el("span", {}, r[0])); li.appendChild(el("strong", {}, r[1])); $("offer-summary").appendChild(li); });
    $("offer-ref").textContent = offer.id;
    paymentDays();
    addBeneficiary();
    $("add-ben").addEventListener("click", addBeneficiary);
    $("add-trustee").addEventListener("click", addTrustee);
    document.querySelectorAll("input[name=trust]").forEach(function (i) {
      i.addEventListener("change", function () { $("trust-box").hidden = radio("trust") !== "yes"; });
    });
    document.querySelectorAll("input[name=shape]").forEach(function (i) {
      i.addEventListener("change", function () {
        var d = O.demandsNeeds({ purpose: "family", shape: radio("shape") }, offer.sum, offer.term);
        $("shape-note").textContent = d.notes.join(" ");
        $("shape-note").hidden = !d.notes.length;
      });
    });
    $("read-key-facts").addEventListener("click", function () { V.openDocument(preview(), "key_facts"); });
    $("read-needs").addEventListener("click", function () { V.openDocument(preview(), "demands_needs"); });
    document.querySelectorAll("[data-back]").forEach(function (b) { b.addEventListener("click", function () { show(step - 1); }); });
    document.querySelectorAll("[data-next]").forEach(function (b) {
      b.addEventListener("click", function () {
        var p = checkStep(step);
        if (p.length) { showErrors(p); return; }
        if (step === 4) buildReview();
        show(step + 1);
      });
    });
    $("onboard-form").addEventListener("submit", function (e) { e.preventDefault(); accept(); });
    $("result").setAttribute("tabindex", "-1");
    $("offer-box").hidden = false;
    $("onboard-form").hidden = false;
    show(1);
  }

  start();
})();
