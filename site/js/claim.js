/* Larkfield Life: make a claim and follow it (build plan section 6).
 * The decision follows the published claims rules on our online service, never this page. Claims need the online
 * service: a claim has to be recorded and checked against the policy before anything else happens. */
(function () {
  "use strict";
  var D = window.LarkfieldDocuments, G = window.LarkfieldGateway;
  var $ = function (id) { return document.getElementById(id); };
  var auth = null, timer = null, reviewing = false;

  function el(tag, attrs, text) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function showErrors(box, msg) {
    box.innerHTML = "";
    if (!msg) { box.classList.remove("show"); return; }
    box.appendChild(el("p", {}, msg));
    box.classList.add("show");
    box.focus();
  }

  // Tabs
  function tab(which) {
    ["new", "follow"].forEach(function (t) {
      $("tab-" + t).setAttribute("aria-selected", String(t === which));
      $("panel-" + t).hidden = t !== which;
    });
  }
  $("tab-new").addEventListener("click", function () { tab("new"); });
  $("tab-follow").addEventListener("click", function () { tab("follow"); });

  // The demonstration GP record
  Array.prototype.forEach.call(document.querySelectorAll("input[name=gp]"), function (r) {
    r.addEventListener("change", function () { $("gp-condition").hidden = gpScenario() === "matches"; });
  });
  function gpScenario() { return document.querySelector("input[name=gp]:checked").value; }

  function claimBody() {
    var scenario = gpScenario();
    var gp = { scenario: scenario };
    if (scenario !== "matches") {
      gp.condition = { code: $("gp-code").value, years_since_diagnosis: parseInt($("gp-years").value, 10), controlled: $("gp-controlled").value === "yes" };
    }
    return {
      policy_number: $("policy-number").value.trim().toUpperCase(),
      deceased: { first_name: $("first-name").value, last_name: $("last-name").value, date_of_birth: $("dob").value },
      claimant: { name: $("claimant-name").value, relationship: $("relationship").value, email: $("claimant-email").value },
      date_of_death: $("dod").value, death_certificate: $("certificate").checked, gp_record: gp, passcode: $("claim-passcode").value,
    };
  }

  function offline() { $("offline").hidden = false; }

  $("panel-new").addEventListener("submit", function (ev) {
    ev.preventDefault();
    showErrors($("errors"), null);
    var body = claimBody();
    $("submit").disabled = true;
    G.claim(body).then(function (r) {
      $("submit").disabled = false;
      if (!r) return offline();
      if (r.error) return showErrors($("errors"), r.error);
      auth = { id: r.claim_id, passcode: body.passcode };
      try { sessionStorage.setItem("larkfield_claim", JSON.stringify(auth)); } catch (e) { /* private browsing */ }
      $("panel-new").hidden = true;
      $("panel-follow").hidden = true;
      document.querySelector(".tabs").hidden = true;
      render(r, true);
    });
  });

  $("panel-follow").addEventListener("submit", function (ev) {
    ev.preventDefault();
    showErrors($("follow-errors"), null);
    var a = { id: $("claim-id").value.trim().toUpperCase(), passcode: $("follow-passcode").value };
    G.openClaim(a).then(function (r) {
      if (!r) return offline();
      if (r.error) return showErrors($("follow-errors"), r.error);
      auth = a;
      $("panel-follow").hidden = true;
      document.querySelector(".tabs").hidden = true;
      render(r, false);
    });
  });

  function progress(c) {
    var gp = c.evidence_needed.indexOf("gp_record") >= 0, decided = c.stage === "decided";
    var signed = c.decision && c.decision.signed_by;
    var steps = [["done", "Claim received and checked against the policy"], ["done", "Death certificate received"]];
    if (!gp) steps.push(["done skip", "GP record not needed (the policy was more than two years old)"]);
    else steps.push(c.stage === "gp_record" ? ["now", "GP record requested"] : ["done", "GP record received"]);
    if (c.stage === "awaiting_sign_off") steps.push(["now", "Being reviewed by our claims team"]);
    else if (signed) steps.push(["done", "Reviewed by our claims team"]);
    steps.push([decided ? "done" : "", "Decision sent"]);
    var ol = el("ol", { "class": "progress", "aria-label": "Your claim so far" });
    steps.forEach(function (s) { ol.appendChild(el("li", { "class": s[0] }, s[1])); });
    return ol;
  }

  function documents(c) {
    var ul = el("ul", { "class": "doc-list" });
    D.claimLetters(c.record).forEach(function (doc) {
      var url = URL.createObjectURL(new Blob([D.toHtml(doc, c.record)], { type: "text/html" }));
      var a = el("a", { href: url, download: "Larkfield-" + c.claim_id + "-" + doc.key.split("_").slice(0, 2).join("-") + ".html", "data-doc": doc.key },
        "Download " + doc.title.charAt(0).toLowerCase() + doc.title.slice(1));
      var li = el("li"); li.appendChild(a); ul.appendChild(li);
    });
    return ul;
  }

  function render(c, justMade) {
    var box = $("claim");
    if (reviewing) return;
    box.hidden = false;
    box.innerHTML = "";
    box.appendChild(el("h2", {}, justMade ? "Thank you. We've received your claim." : "Your claim"));
    var ref = el("p", { "class": "claim-ref" });
    ref.appendChild(document.createTextNode("Claim reference "));
    ref.appendChild(el("strong", { id: "claim-ref" }, c.claim_id));
    box.appendChild(ref);
    box.appendChild(el("p", { "class": "muted" }, "Please keep this reference and your passcode to follow the claim. Policy " + c.policy_number + ", date of death " + D.longDate(c.date_of_death) + "."));
    box.appendChild(progress(c));
    if (c.stage === "decided") {
      var d = c.decision;
      box.appendChild(el("h3", { id: "decision" }, d.plain));
      var amount = d.amount_gbp + d.premium_refund_gbp;
      if (amount > 0) box.appendChild(el("p", {}, (d.amount_gbp > 0 ? "Amount paid: " : "Premiums refunded: ") + D.gbp(amount) + ". It will arrive within two working days. (In this demonstration no money moves.)"));
      box.appendChild(el("p", {}, "Our letter explains the decision."));
      box.appendChild(documents(c));
      stop();
      return;
    }
    if (c.next) {
      var w = el("div", { "class": "waiting" });
      w.appendChild(el("span", { "class": "spinner", "aria-hidden": "true" }));
      w.appendChild(el("p", {}, c.next));
      box.appendChild(w);
    }
    if (c.review_role) reviewBox(box);
    poll();
  }

  function poll() {
    stop();
    timer = setTimeout(function () {
      G.openClaim(auth).then(function (r) { if (r && !r.error) render(r, false); else poll(); });
    }, 5000);
  }
  function stop() { if (timer) clearTimeout(timer); timer = null; }

  var NAMES = { ASTHMA: "Asthma", HYPERTENSION: "High blood pressure", T2_DIABETES: "Type 2 diabetes", DEPRESSION: "Depression",
    CANCER_HISTORY: "A past cancer", HEART_ATTACK: "A heart attack", OTHER: "Another condition" };
  var PROPOSALS = { pay_full: "Pay in full", pay_proportionate: "Pay part of the claim", avoid_refund_premiums: "Don't pay; refund the premiums",
    avoid_keep_premiums: "Don't pay; keep the premiums", decline_not_covered: "Decline: not covered" };

  function reviewBox(box) {
    var demo = el("div", { "class": "demo-box", id: "review-box" });
    demo.appendChild(el("h3", {}, "Demonstration: review this claim yourself"));
    demo.appendChild(el("p", {}, "At Larkfield Life, a claims manager signs every decline, every reduced payment and every claim above £250,000 before the family is told. In this demo a simulated claims manager signs within a minute, or you can play the claims manager."));
    var open = el("button", { type: "button", "class": "btn small secondary", id: "open-review" }, "Review the claim");
    var p = el("p", { "class": "actions" }); p.appendChild(open); demo.appendChild(p);
    open.addEventListener("click", function () {
      reviewing = true; stop();
      G.claimCase(auth).then(function (k) {
        if (!k || k.error) { reviewing = false; return poll(); }
        if (k.stage !== "awaiting_sign_off") { reviewing = false; return G.openClaim(auth).then(function (r) { render(r, false); }); }
        demo.innerHTML = "";
        demo.appendChild(el("h3", {}, "Claim " + k.id + ": for the claims manager"));
        var dl = el("dl", { "class": "review" });
        var ev = k.evidence ? k.evidence.conditions_on_record.map(function (x) {
          return NAMES[x.code] + ", " + x.years_before_application + " years before applying" + (x.discussed_with_patient ? ", discussed with the patient" : "");
        }).join("; ") || "No conditions" : "Not requested (policy over two years old)";
        [["Cover", "£" + k.policy.sum_assured.toLocaleString("en-GB") + ", " + D.longDate(k.policy.start_date) + " to " + D.longDate(k.policy.end_date)],
          ["Date of death", D.longDate(k.date_of_death)],
          ["Declared conditions", k.declared_conditions.map(function (x) { return NAMES[x]; }).join(", ") || "None"],
          ["GP record shows", ev],
          ["Premiums paid", D.gbp(k.policy.premiums_paid_gbp)],
          ["Claims agent proposes", PROPOSALS[k.proposal.decision] + (k.proposal.amount_gbp ? ": " + D.gbp(k.proposal.amount_gbp) : "") + (k.proposal.premium_refund_gbp ? ": refund " + D.gbp(k.proposal.premium_refund_gbp) : "")],
          ["Reasons", k.proposal.reasons.join(", ")]]
          .forEach(function (r) { dl.appendChild(el("dt", {}, r[0])); dl.appendChild(el("dd", {}, r[1])); });
        if (k.explanation && k.explanation.correct_monthly) {
          dl.appendChild(el("dt", {}, "Price had we known")); dl.appendChild(el("dd", {}, D.gbp(k.explanation.correct_monthly) + " a month, against " + D.gbp(k.explanation.charged_monthly) + " charged"));
        }
        demo.appendChild(dl);
        var nl = el("label", { "for": "review-note", "class": "q" }, "Note (optional)");
        var note = el("textarea", { id: "review-note", rows: "2", maxlength: "300" });
        demo.appendChild(nl); demo.appendChild(note);
        var acts = el("p", { "class": "actions" });
        var agree = el("button", { type: "button", "class": "btn small", id: "agree" }, "Agree with the proposal");
        var over = el("button", { type: "button", "class": "btn small secondary", id: "overrule" }, "Overrule: pay in full");
        acts.appendChild(agree); acts.appendChild(over);
        var deliberate = null;
        if (k.can_find_deliberate) {
          demo.insertBefore(el("p", { "class": "hint" }, "The GP had discussed this condition before the application. Our rules treat it as an honest mistake, because the law puts it on us to show it was deliberate or reckless. If you find it was, say why in the note."), nl);
          deliberate = el("button", { type: "button", "class": "btn small secondary", id: "deliberate" }, "Find it deliberate: keep the premiums");
          acts.appendChild(deliberate);
        }
        demo.appendChild(acts);
        var err = el("p", { "class": "errors", role: "alert" });
        demo.appendChild(err);
        function sign(yes, finding) {
          [agree, over, deliberate].forEach(function (b) { if (b) b.disabled = true; });
          G.reviewClaim(auth, yes, note.value, finding).then(function (r) {
            if (r && r.httpStatus === 400) {
              [agree, over, deliberate].forEach(function (b) { if (b) b.disabled = false; });
              err.textContent = r.error; err.classList.add("show"); return;
            }
            reviewing = false;
            if (r && !r.error) return render(r, false);
            G.openClaim(auth).then(function (o) { render(o, false); });
          });
        }
        agree.addEventListener("click", function () { sign(true); });
        over.addEventListener("click", function () { sign(false); });
        if (deliberate) deliberate.addEventListener("click", function () { sign(false, "deliberate_or_reckless"); });
      });
    });
    box.appendChild(demo);
  }

  // Coming back in the same tab: show the claim again.
  try {
    var saved = JSON.parse(sessionStorage.getItem("larkfield_claim") || "null");
    if (saved) { $("claim-id").value = saved.id; }
  } catch (e) { /* ignore */ }
})();
