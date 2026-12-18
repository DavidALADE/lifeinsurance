// Larkfield Life claims rules (build plan section 6), shared by the website and the gateway.
// A port of the engine's Claims agent (engine/insurer/agents/claims.py, version 1.0.0);
// tests/test_claims_matches_engine.py checks they agree. The decision follows these published rules, never a model.
//
// Non-disclosure follows the shape of the Consumer Insurance (Disclosure and Representations) Act 2012 (CIDRA),
// simplified, not legal advice. Careless misrepresentation depends on what the insurer would have done had it known
// (no cover: avoid and refund premiums; a higher price: pay in proportion; the same price: pay in full).
// Deliberate or reckless misrepresentation lets the insurer avoid the policy and keep the premiums, but it is for the
// insurer to show it (CIDRA s.5(4)). So these rules never presume it: every undeclared condition is treated as
// careless, and one the GP had discussed with the person before they applied is flagged GP_DISCUSSED_BEFORE_APPLYING
// for the Claims manager, who alone may find it deliberate or reckless, with reasons (version 1.1.0, after the
// Ombudsman test set in docs/ombudsman-test-set.md).
// Every claim not paid in full, and every claim above £250,000, is signed by a Claims manager.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./rating.js"), require("./underwriting.js"));
  else root.LarkfieldClaims = factory(root.LarkfieldRating, root.LarkfieldUnderwriting);
})(typeof self !== "undefined" ? self : this, function (R, U) {
  "use strict";

  var VERSION = "1.1.0";
  var CLAIM_AUTO_PAY_MAX = 250000;
  var MAX_RATING_MULTIPLIER = 3.0;
  var EVIDENCE_YEARS = 2; // the GP record is asked for when the policy is under two years old at death

  function round2(x) { return U.pyRound2 ? U.pyRound2(x) : Math.round(x * 100) / 100; }

  function health(answers, conditions) {
    return { bmi: U.bmi(answers.height_cm, answers.weight_kg), units_alcohol_per_week: answers.units_alcohol_per_week,
      conditions: conditions, family_history_early_heart_disease: answers.family_history_early_heart_disease };
  }

  function result(decision, amount, reasons, refund) {
    var gate = decision !== "pay_full" || amount > CLAIM_AUTO_PAY_MAX ? "claim_decision" : null;
    return { decision: decision, amount_gbp: amount, premium_refund_gbp: refund || 0, reasons: reasons, gate: gate };
  }

  // policy: { start_date, end_date, status, sum_assured, term_years, age_next_birthday, rating_multiplier, smoker,
  //           occupation_class, premiums_paid_gbp }
  // declared: the underwriting answers; evidence: { conditions_on_record: [...] } from the (simulated) GP record.
  function decide(rb, policy, dateOfDeath, declared, evidence) {
    var reasons = [];
    if (!(policy.start_date <= dateOfDeath && dateOfDeath <= policy.end_date)) return result("decline_not_covered", 0, ["DEATH_OUTSIDE_COVER_PERIOD"]);
    if (policy.status !== "in_force") return result("decline_not_covered", 0, ["POLICY_NOT_IN_FORCE"]);
    reasons.push("DEATH_WITHIN_TERM");
    var declaredCodes = declared.conditions.map(function (c) { return c.code; });
    var missing = ((evidence && evidence.conditions_on_record) || []).filter(function (c) {
      return declaredCodes.indexOf(c.code) < 0 && c.years_before_application >= 0;
    });
    var sa = policy.sum_assured;
    if (!missing.length) { reasons.push("DECLARATION_MATCHES_RECORD"); return result("pay_full", sa, reasons); }
    missing.forEach(function (c) { reasons.push("UNDISCLOSED_" + c.code); });
    if (missing.some(function (c) { return c.discussed_with_patient; })) reasons.push("GP_DISCUSSED_BEFORE_APPLYING");
    reasons.push("MISREPRESENTATION_CARELESS");
    var trueConditions = declared.conditions.concat(missing.map(function (c) {
      return { code: c.code, years_since_diagnosis: c.years_since_diagnosis_at_application, controlled: c.controlled };
    }));
    var r = U.manualRating(health(declared, trueConditions), declared.occupation_class);
    if (["decline", "postpone", "refer"].indexOf(r.outcome) >= 0 || r.rating_multiplier > MAX_RATING_MULTIPLIER) {
      reasons.push("WOULD_HAVE_" + r.outcome.toUpperCase());
      return result("avoid_refund_premiums", 0, reasons, policy.premiums_paid_gbp);
    }
    var charged = R.annualPremium(rb, policy.age_next_birthday, policy.term_years, sa, policy.rating_multiplier, policy.smoker);
    var correct = R.annualPremium(rb, policy.age_next_birthday, policy.term_years, sa, r.rating_multiplier, policy.smoker);
    if (correct <= charged * 1.0001) { reasons.push("WOULD_HAVE_CHARGED_SAME"); return result("pay_full", sa, reasons); }
    var amount = round2(sa * charged / correct);
    reasons.push("PROPORTIONATE_" + Math.round(100 * charged / correct) + "PCT");
    return result("pay_proportionate", amount, reasons);
  }

  // Premiums collected by the date of death: one on each collection date from the first, monthly.
  function premiumsPaid(firstCollection, paymentDay, monthly, dateOfDeath) {
    var p = firstCollection.split("-").map(Number), n = 0, y = p[0], m = p[1];
    for (;;) {
      var d = y + "-" + String(m).padStart(2, "0") + "-" + String(paymentDay).padStart(2, "0");
      if (d > dateOfDeath) break;
      n++; m++; if (m > 12) { m = 1; y++; }
      if (n > 600) break;
    }
    return round2(n * monthly);
  }

  function yearsBetween(a, b) { return (Date.parse(b) - Date.parse(a)) / (365.25 * 86400000); }
  function needsGpRecord(startDate, dateOfDeath) { return yearsBetween(startDate, dateOfDeath) < EVIDENCE_YEARS; }

  // What the simulated GP record shows. The visitor chooses, so every outcome can be tried:
  // "matches" (most claims), "careless" (a condition not declared) or "deliberate" (one the GP had discussed with them).
  function simulatedGpRecord(declared, scenario, extra) {
    var on = declared.conditions.map(function (c) {
      return { code: c.code, years_before_application: c.years_since_diagnosis, years_since_diagnosis_at_application: c.years_since_diagnosis,
        controlled: c.controlled, discussed_with_patient: false };
    });
    if (scenario === "careless" || scenario === "deliberate") {
      on.push({ code: extra.code, years_before_application: extra.years_since_diagnosis, years_since_diagnosis_at_application: extra.years_since_diagnosis,
        controlled: extra.controlled, discussed_with_patient: scenario === "deliberate" });
    }
    return { conditions_on_record: on, source: "simulated GP record" };
  }

  // Claims manager review. Agree: as proposed. Overrule: in the family's favour, the full sum assured (as in the engine).
  // finding "deliberate_or_reckless": only where the rules flagged GP_DISCUSSED_BEFORE_APPLYING; avoid, keep premiums.
  function canFindDeliberate(proposal) { return proposal.reasons.indexOf("GP_DISCUSSED_BEFORE_APPLYING") >= 0; }
  function reviewOutcome(proposal, sumAssured, agree, finding) {
    if (finding === "deliberate_or_reckless" && canFindDeliberate(proposal)) return { decision: "avoid_keep_premiums", amount_gbp: 0, premium_refund_gbp: 0 };
    if (agree) return { decision: proposal.decision, amount_gbp: proposal.amount_gbp, premium_refund_gbp: proposal.premium_refund_gbp };
    return { decision: "pay_full", amount_gbp: sumAssured, premium_refund_gbp: 0 };
  }

  // What the letters and the claim record explain: which conditions were not declared and, for a careless
  // mistake, the monthly price charged against the price that would have been charged had we known.
  function undeclared(declared, evidence) {
    var codes = declared.conditions.map(function (c) { return c.code; });
    return ((evidence && evidence.conditions_on_record) || []).filter(function (c) {
      return codes.indexOf(c.code) < 0 && c.years_before_application >= 0;
    });
  }
  function explain(rb, policy, declared, evidence) {
    var missing = undeclared(declared, evidence);
    var out = { undeclared: missing.map(function (c) { return { code: c.code, discussed_with_patient: !!c.discussed_with_patient }; }) };
    if (!missing.length) return out;
    var trueConditions = declared.conditions.concat(missing.map(function (c) {
      return { code: c.code, years_since_diagnosis: c.years_since_diagnosis_at_application, controlled: c.controlled };
    }));
    var r = U.manualRating(health(declared, trueConditions), declared.occupation_class);
    out.would_have = r.outcome;
    out.would_have_multiplier = r.rating_multiplier;
    out.charged_monthly = R.ratedMonthlyPremium(rb, policy.age_next_birthday, policy.term_years, policy.sum_assured, policy.smoker, policy.rating_multiplier);
    if (r.outcome === "accept" || r.outcome === "rate_up") {
      out.correct_monthly = R.ratedMonthlyPremium(rb, policy.age_next_birthday, policy.term_years, policy.sum_assured, policy.smoker, r.rating_multiplier);
    }
    return out;
  }

  var CONDITION_NAMES = { ASTHMA: "asthma", HYPERTENSION: "high blood pressure", T2_DIABETES: "type 2 diabetes", DEPRESSION: "depression",
    CANCER_HISTORY: "a past cancer", HEART_ATTACK: "a heart attack", OTHER: "another medical condition" };

  var PLAIN = {
    pay_full: "We will pay the claim in full.",
    pay_proportionate: "We will pay part of the claim.",
    avoid_refund_premiums: "We can't pay the claim, and we will refund the premiums that were paid.",
    avoid_keep_premiums: "We can't pay the claim.",
    decline_not_covered: "We can't pay the claim because the death wasn't covered by the policy.",
  };

  return { VERSION: VERSION, CLAIM_AUTO_PAY_MAX: CLAIM_AUTO_PAY_MAX, decide: decide, premiumsPaid: premiumsPaid, needsGpRecord: needsGpRecord,
    simulatedGpRecord: simulatedGpRecord, reviewOutcome: reviewOutcome, canFindDeliberate: canFindDeliberate, explain: explain, CONDITION_NAMES: CONDITION_NAMES,
    EVIDENCE_YEARS: EVIDENCE_YEARS, PLAIN: PLAIN };
});
