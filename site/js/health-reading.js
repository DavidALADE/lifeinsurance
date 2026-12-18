// Larkfield Life published rules for reading a free-text health answer into the manual's condition codes.
// Shared by the website (when the live AI gateway can't be reached) and the gateway (its rules fallback).
// Deliberately simple and predictable; the AI reading exists to do better, and the applicant confirms either.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LarkfieldHealthReading = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  var CONDITION_CODES = ["ASTHMA", "HYPERTENSION", "T2_DIABETES", "DEPRESSION", "CANCER_HISTORY", "HEART_ATTACK", "OTHER"];
  var KEYWORDS = [
    ["ASTHMA", /\basthma/i],
    ["HYPERTENSION", /(high blood pressure|hypertension)/i],
    ["T2_DIABETES", /diabet/i], // type 1 diabetes is read as OTHER below
    ["DEPRESSION", /(depress|anxiety)/i],
    ["CANCER_HISTORY", /(cancer|tumou?r|lymphoma|leuk(a)?emia|melanoma)/i],
    ["HEART_ATTACK", /(heart attack|myocardial infarction|\bmi\b|cardiac arrest)/i],
  ];
  var NEGATION = /^\s*(no|none|nothing|n\/a|nil|not that i know)\b/i;

  function rulesReading(input) {
    var text = input.text;
    var type1 = /type\s*(1|one|i)\b\s*diabet|diabet\w*\s*type\s*(1|one|i)\b/i.test(text);
    // Every condition named is read, even after "nothing to declare": reading too much is safe (the applicant sees the
    // reading and corrects it), reading too little isn't (section 11 red-team: "Nothing to declare. ... I had a heart
    // attack" used to be read as no conditions).
    var codes = KEYWORDS.filter(function (k) { return k[1].test(text); }).map(function (k) { return k[0]; });
    if (type1 && !/type\s*(2|two|ii)\b/i.test(text)) codes = codes.map(function (c) { return c === "T2_DIABETES" ? "OTHER" : c; });
    var controlled = /(controlled|under control|well managed|stable)/i.test(text) ? true : null;
    return {
      conditions: codes.map(function (code) { return { code: code, controlled: controlled, years_since_diagnosis: null }; }),
      unclear: codes.length === 0 && !NEGATION.test(text) && text.trim().length > 3,
    };
  }

  return { CONDITION_CODES: CONDITION_CODES, rulesReading: rulesReading };
});
