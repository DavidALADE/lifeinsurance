// Refuse anything that looks like real personal data. Visitors use made-up details only.
// Shared by the website and the live AI gateway.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LarkfieldGuard = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";
  function luhnValid(num) {
    var sum = 0;
    [...num].reverse().forEach((ch, i) => {
      var v = Number(ch);
      if (i % 2 === 1) { v *= 2; if (v > 9) v -= 9; }
      sum += v;
    });
    return sum % 10 === 0;
  }

  function nhsValid(num) {
    var d = num.split("").map(Number);
    var total = d.slice(0, 9).reduce((s, v, i) => s + v * (10 - i), 0);
    var check = 11 - (total % 11);
    if (check === 11) check = 0;
    return check !== 10 && check === d[9];
  }

  // Returns a reason string, or null if nothing looks real.
  function realDataReason(value) {
    var text = typeof value === "string" ? value : JSON.stringify(value ?? "");
    for (var m of text.matchAll(/(?:\d[ -]?){10,19}/g)) {
      var digits = m[0].replace(/\D/g, "");
      if (digits.length === 10 && nhsValid(digits)) return "looks like an NHS number";
      if (digits.length >= 13 && digits.length <= 19 && luhnValid(digits)) return "looks like a payment card number";
    }
    if (/\b[A-CEGHJ-PR-TW-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b/i.test(text)) return "looks like a National Insurance number";
    if (/\b\d{2}-\d{2}-\d{2}\b[^\d]{0,20}\b\d{8}\b/.test(text)) return "looks like a bank sort code and account number";
    return null;
  }

  return { realDataReason: realDataReason };
});
