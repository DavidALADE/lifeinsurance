// Larkfield Life underwriting manual for the website and the gateway.
// A line-for-line port of manual_rating() in insurer/agents/underwriting.py
// (engine/ in this repository, manual ILLUSTRATIVE-MANUAL-0.1).
// tests/test_underwriting_matches_engine.py checks the two agree on every scripted case.
// The manual is illustrative only: it is not medical or actuarial advice.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LarkfieldUnderwriting = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var MANUAL_VERSION = "ILLUSTRATIVE-MANUAL-0.1";
  var MAX_RATING_MULTIPLIER = 3.0;
  var AUTO_ACCEPT_MAX_SUM_ASSURED = 500000;

  function conditionRule(code, years, controlled) {
    if (code === "ASTHMA") return controlled ? [0, "ASTHMA"] : [50, "ASTHMA_UNCONTROLLED"];
    if (code === "HYPERTENSION") return controlled ? [25, "HYPERTENSION_CONTROLLED"] : [75, "HYPERTENSION_UNCONTROLLED"];
    if (code === "T2_DIABETES") return controlled ? [75, "T2_DIABETES_CONTROLLED"] : ["refer", "T2_DIABETES_UNCONTROLLED"];
    if (code === "DEPRESSION") return years >= 2 ? [0, "DEPRESSION_HISTORY"] : [25, "DEPRESSION_RECENT"];
    if (code === "CANCER_HISTORY") return years < 5 ? ["postpone", "CANCER_WITHIN_5_YEARS"] : [50, "CANCER_OVER_5_YEARS"];
    if (code === "HEART_ATTACK") return years < 1 ? ["postpone", "HEART_ATTACK_WITHIN_1_YEAR"] : [150, "HEART_ATTACK_HISTORY"];
    return ["refer", "UNKNOWN_CONDITION_" + code];
  }

  // Python's round() rounds halves to even; match it so multipliers agree exactly.
  function pyRound2(x) {
    var n = x * 100, f = Math.floor(n), d = n - f;
    var r = Math.abs(d - 0.5) < 1e-9 ? (f % 2 === 0 ? f : f + 1) : Math.round(n);
    return r / 100;
  }

  // h: {bmi, units_alcohol_per_week, conditions:[{code, years_since_diagnosis, controlled}],
  //     family_history_early_heart_disease}. Returns {outcome, rating_multiplier, reasons}.
  function manualRating(h, occupationClass) {
    var points = 0, reasons = [], hard = [];
    var bmi = h.bmi;
    if (bmi >= 40) hard.push(["refer", "BMI_40_PLUS"]);
    else if (bmi >= 35) { points += 75; reasons.push("BMI_35_40:+75"); }
    else if (bmi >= 30) { points += 25; reasons.push("BMI_30_35:+25"); }
    else if (bmi < 18.5) { points += 25; reasons.push("BMI_UNDER_18_5:+25"); }

    var units = h.units_alcohol_per_week;
    if (units > 50) hard.push(["refer", "ALCOHOL_OVER_50_UNITS"]);
    else if (units > 35) { points += 50; reasons.push("ALCOHOL_35_50_UNITS:+50"); }

    h.conditions.forEach(function (c) {
      var r = conditionRule(c.code, c.years_since_diagnosis, c.controlled);
      if (typeof r[0] === "number") { points += r[0]; reasons.push(r[1] + ":+" + r[0]); }
      else hard.push(r);
    });

    if (h.family_history_early_heart_disease) { points += 25; reasons.push("FAMILY_HISTORY_HEART:+25"); }
    if (occupationClass === 4) { points += 50; reasons.push("OCCUPATION_CLASS_4:+50"); }

    var multiplier = pyRound2(1 + points / 100);
    var severity = { postpone: 3, refer: 2, decline: 4 };
    var outcome;
    if (hard.length) {
      var worst = hard[0];
      hard.forEach(function (v) { if (severity[v[0]] > severity[worst[0]]) worst = v; });
      outcome = worst[0];
      hard.forEach(function (v) { reasons.push(v[1]); });
    } else if (multiplier > MAX_RATING_MULTIPLIER) {
      outcome = "decline"; reasons.push("RATING_ABOVE_MAXIMUM");
    } else if (multiplier > 1) outcome = "rate_up";
    else outcome = "accept";
    return { outcome: outcome, rating_multiplier: multiplier, reasons: reasons };
  }

  // Which sign-off a decision needs before the customer is told (engine: UnderwritingAgent and LIMITS).
  function gateFor(outcome, sumAssured) {
    if (outcome === "decline" || outcome === "postpone") return "health_based_adverse_decision";
    if (outcome === "refer") return "underwriting_referral";
    if (sumAssured > AUTO_ACCEPT_MAX_SUM_ASSURED) return "large_sum_assured";
    return null;
  }

  // A condition outside the manual (reason UNKNOWN_CONDITION_*): the manual's points say nothing about it.
  function needsMedicalEvidence(rating) {
    return (rating.reasons || []).some(function (r) { return String(r).indexOf("UNKNOWN_CONDITION_") === 0; });
  }

  // What a simulated underwriter does with a referral, as in the engine's simulated_referral():
  // a condition outside the manual is postponed until there is medical evidence (never priced at the manual's
  // rating); otherwise accept at the manual's points rating if it is within the maximum, else decline.
  function simulatedReferralDecision(rating) {
    if (needsMedicalEvidence(rating)) return { outcome: "postpone", rating_multiplier: rating.rating_multiplier };
    if (rating.rating_multiplier <= MAX_RATING_MULTIPLIER) {
      return { outcome: rating.rating_multiplier > 1 ? "rate_up" : "accept", rating_multiplier: rating.rating_multiplier };
    }
    return { outcome: "decline", rating_multiplier: rating.rating_multiplier };
  }

  // What a reviewer's choice means. Agreeing confirms the manual; disagreeing is recorded as a human override.
  // health_based_adverse_decision: overruling offers cover at the manual's own points rating, never beyond its maximum.
  // underwriting_referral: agreeing is simulatedReferralDecision(); overruling declines, except for a condition
  //   outside the manual, where agreeing postpones for medical evidence and overruling offers cover at the
  //   manual's rating (the reviewer takes responsibility for pricing it without evidence).
  // large_sum_assured: the Chief Underwriting Officer confirms the offer, or declines that amount of cover.
  function reviewOutcome(gate, rating, agree) {
    var m = rating.rating_multiplier;
    if (gate === "underwriting_referral") {
      if (agree) return simulatedReferralDecision(rating);
      if (needsMedicalEvidence(rating) && m <= MAX_RATING_MULTIPLIER) return { outcome: m > 1 ? "rate_up" : "accept", rating_multiplier: m };
      return { outcome: "decline", rating_multiplier: m };
    }
    if (gate === "health_based_adverse_decision" && !agree) {
      return m <= MAX_RATING_MULTIPLIER ? { outcome: m > 1 ? "rate_up" : "accept", rating_multiplier: m }
        : { outcome: "decline", rating_multiplier: m };
    }
    return agree ? { outcome: rating.outcome, rating_multiplier: m } : { outcome: "decline", rating_multiplier: m };
  }

  var PLAIN = {
    BMI_40_PLUS: "your height and weight", BMI_35_40: "your height and weight", BMI_30_35: "your height and weight",
    BMI_UNDER_18_5: "your height and weight", ALCOHOL_OVER_50_UNITS: "how much alcohol you drink",
    ALCOHOL_35_50_UNITS: "how much alcohol you drink", ASTHMA_UNCONTROLLED: "your asthma",
    HYPERTENSION_CONTROLLED: "your blood pressure", HYPERTENSION_UNCONTROLLED: "your blood pressure",
    T2_DIABETES_CONTROLLED: "your diabetes", T2_DIABETES_UNCONTROLLED: "your diabetes",
    DEPRESSION_RECENT: "your recent depression or anxiety", CANCER_WITHIN_5_YEARS: "your cancer diagnosis in the last five years",
    CANCER_OVER_5_YEARS: "your past cancer", HEART_ATTACK_WITHIN_1_YEAR: "your heart attack in the last year",
    HEART_ATTACK_HISTORY: "your past heart attack", FAMILY_HISTORY_HEART: "your family history of heart disease",
    OCCUPATION_CLASS_4: "your job", RATING_ABOVE_MAXIMUM: "the combined effect of your answers",
  };

  // Plain-English list of what affected the decision, without duplicates.
  function plainReasons(reasons) {
    var out = [];
    reasons.forEach(function (r) {
      var key = r.split(":")[0];
      var text = PLAIN[key] || (key.indexOf("UNKNOWN_CONDITION_") === 0 ? "a condition we need to know more about" : null);
      if (text && out.indexOf(text) < 0) out.push(text);
    });
    return out;
  }

  // Python's round(x, 1): to the nearest tenth, an exact half going to the even digit.
  function pyRound1(x) {
    if (Number.isInteger(x * 20) && !Number.isInteger(x * 10)) { var f = Math.floor(x * 10); return (f % 2 === 0 ? f : f + 1) / 10; }
    return Number(x.toFixed(1));
  }

  // BMI as the engine's Medical Intake agent records it: rounded to one decimal place.
  function bmi(heightCm, weightKg) { return pyRound1(weightKg / Math.pow(heightCm / 100, 2)); }

  return {
    MANUAL_VERSION: MANUAL_VERSION, MAX_RATING_MULTIPLIER: MAX_RATING_MULTIPLIER,
    AUTO_ACCEPT_MAX_SUM_ASSURED: AUTO_ACCEPT_MAX_SUM_ASSURED,
    manualRating: manualRating, gateFor: gateFor, simulatedReferralDecision: simulatedReferralDecision, needsMedicalEvidence: needsMedicalEvidence,
    reviewOutcome: reviewOutcome,
    plainReasons: plainReasons, bmi: bmi, pyRound2: pyRound2,
  };
});
