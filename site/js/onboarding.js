// Larkfield Life onboarding rules (build plan section 4), shared by the website and the live AI gateway.
// The policy dates and the identity and sanctions check are a port of the engine's Onboarding and Policy
// Admin agent (engine/insurer/agents/onboarding.py, version 0.1.0); tests/test_onboarding_matches_engine.py
// checks they agree. Everything else here (Direct Debit, demands and needs, trust) is new in section 4.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.LarkfieldOnboarding = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  var VERSION = "0.1.0"; // the engine agent's version
  // The engine's fake sanctions list, so the check can be tested. No real list or identity service is used.
  var FAKE_SANCTIONS_LIST = [["TEST", "SANCTIONED"]];
  // The only bank details this demonstration accepts. Anything else is refused, so nobody types in a real account.
  var DEMO_BANK = { bank: "Demo Bank", sort_code: "00-00-00", account_number: "12345678" };
  var OFFER_VALID_DAYS = 30;
  var COOLING_OFF_DAYS = 30;
  var FIRST_COLLECTION_NOTICE_DAYS = 14; // at least 10 working days' notice before the first Direct Debit
  var PURPOSES = { mortgage: "pay off a mortgage", family: "support your family", both: "pay off a mortgage and support your family",
    other: "leave a lump sum for another reason" };
  var SHAPES = { level: "stay the same", decreasing: "go down as a repayment mortgage is paid off", increasing: "rise with inflation" };

  function pad(n) { return (n < 10 ? "0" : "") + n; }
  function iso(y, m, d) { return y + "-" + pad(m) + "-" + pad(d); }
  function parts(s) { var p = s.split("-").map(Number); return { y: p[0], m: p[1], d: p[2] }; }
  function addDays(s, n) {
    var t = new Date(s + "T00:00:00Z");
    t.setUTCDate(t.getUTCDate() + n);
    return t.toISOString().slice(0, 10);
  }
  function validDate(s) {
    if (typeof s !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(s)) return false;
    var t = new Date(s + "T00:00:00Z");
    return !isNaN(t) && t.toISOString().slice(0, 10) === s;
  }

  function leap(y) { return (y % 4 === 0 && y % 100 !== 0) || y % 400 === 0; }

  // Same as the engine: the policy ends on the same day, term years later (28 February when a 29 February start
  // lands in a year that isn't a leap year),
  // and the cancellation window ends 30 days after the start.
  function policyDates(start, termYears) {
    var p = parts(start), y = p.y + termYears;
    var end = (p.m === 2 && p.d === 29 && !leap(y)) ? iso(y, 2, 28) : iso(y, p.m, p.d);
    return { start_date: start, end_date: end, cancellation_window_ends: addDays(start, COOLING_OFF_DAYS) };
  }

  function ageNextBirthday(dob, today) {
    var b = parts(dob), t = parts(today);
    var age = t.y - b.y - ((t.m < b.m || (t.m === b.m && t.d < b.d)) ? 1 : 0);
    return age + 1;
  }

  // The identity and sanctions check. Simulated: it passes unless the name is on the fake list, or the date of
  // birth doesn't give the age the price was worked out for.
  function idCheck(holder, quotedAgeNextBirthday, today) {
    var first = String(holder.first_name || "").trim().toUpperCase(), last = String(holder.last_name || "").trim().toUpperCase();
    var hit = FAKE_SANCTIONS_LIST.some(function (n) { return n[0] === first && n[1] === last; });
    if (hit) return { passed: false, reasons: ["SANCTIONS_MATCH"] };
    if (ageNextBirthday(holder.date_of_birth, today) !== quotedAgeNextBirthday) return { passed: false, reasons: ["DOB_DOES_NOT_MATCH_QUOTE"] };
    return { passed: true, reasons: ["ID_CHECK_PASSED_SYNTHETIC", "SANCTIONS_CLEAR_SYNTHETIC"] };
  }

  function normSortCode(s) { return String(s || "").replace(/[\s-]/g, ""); }

  // Returns a problem string, or null. Only the demonstration bank details are accepted.
  function bankProblem(dd) {
    if (!dd) return "Enter the Direct Debit details.";
    if (!String(dd.account_holder || "").trim()) return "Enter the account holder's name.";
    if (normSortCode(dd.sort_code) !== normSortCode(DEMO_BANK.sort_code) ||
        String(dd.account_number || "").replace(/\s/g, "") !== DEMO_BANK.account_number) {
      return "This demonstration only accepts the demo bank details shown (sort code 00-00-00, account 12345678). Please don't enter real bank details.";
    }
    if (!Number.isInteger(dd.payment_day) || dd.payment_day < 1 || dd.payment_day > 28) return "Choose a payment day between the 1st and the 28th.";
    if (dd.mandate !== true) return "Confirm the Direct Debit instruction.";
    return null;
  }

  // The first collection is on the chosen day of the month, at least 14 days after the policy starts.
  function firstCollection(start, paymentDay) {
    var earliest = addDays(start, FIRST_COLLECTION_NOTICE_DAYS), e = parts(earliest);
    var d = iso(e.y, e.m, paymentDay);
    if (d < earliest) d = e.m === 12 ? iso(e.y + 1, 1, paymentDay) : iso(e.y, e.m + 1, paymentDay);
    return d;
  }

  function needsProblem(n) {
    if (!n || !PURPOSES[n.purpose]) return "Tell us what the cover is for.";
    if (!SHAPES[n.shape]) return "Tell us how you'd like the amount of cover to behave.";
    if (n.understands_no_cash_value !== true) return "Confirm you understand the policy has no cash value.";
    return null;
  }

  // The demands-and-needs statement for a non-advised sale: what the customer told us, and whether level term meets it.
  function demandsNeeds(n, sum, term) {
    var lines = ["You told us you want life cover to " + PURPOSES[n.purpose] + " if you die within the next " + term + " years.",
      "You told us you'd like the amount of cover to " + SHAPES[n.shape] + "."];
    var notes = [];
    if (n.shape === "decreasing") notes.push("Decreasing cover, which falls as a repayment mortgage is paid off, is usually cheaper. We only offer level cover, so you may pay more than you need to. You can compare decreasing cover elsewhere.");
    if (n.shape === "increasing") notes.push("Our cover stays at £" + sum.toLocaleString("en-GB") + " and does not rise with inflation, so it will buy less in future. You told us you understand this.");
    var meets = n.shape === "level" || n.shape === "decreasing";
    return { lines: lines, notes: notes, meets: meets,
      conclusion: meets ? "Level term life insurance meets these demands and needs." :
        "Level term life insurance meets your need for a lump sum, but not your wish for cover that rises with inflation." };
  }

  // Optional trust: the policyholder and at least one other trustee; beneficiaries' shares add up to 100%.
  function trustProblem(t) {
    if (t === null || t === undefined) return null;
    if (!Array.isArray(t.trustees) || t.trustees.length < 1 || t.trustees.length > 3) return "Name one to three trustees as well as yourself.";
    if (t.trustees.some(function (x) { return !String(x || "").trim() || String(x).length > 80; })) return "Give each trustee's name.";
    if (!Array.isArray(t.beneficiaries) || t.beneficiaries.length < 1 || t.beneficiaries.length > 5) return "Name one to five beneficiaries.";
    var total = 0;
    for (var i = 0; i < t.beneficiaries.length; i++) {
      var b = t.beneficiaries[i];
      if (!b || !String(b.name || "").trim() || String(b.name).length > 80) return "Give each beneficiary's name.";
      if (!String(b.relationship || "").trim() || String(b.relationship).length > 40) return "Give each beneficiary's relationship to you.";
      if (!Number.isInteger(b.share) || b.share < 1 || b.share > 100) return "Each beneficiary's share should be a whole percentage.";
      total += b.share;
    }
    if (total !== 100) return "The beneficiaries' shares should add up to 100%. They add up to " + total + "%.";
    return null;
  }

  function holderProblem(h) {
    if (!h) return "Enter your details.";
    if (!String(h.first_name || "").trim() || String(h.first_name).length > 40) return "Enter a first name.";
    if (!String(h.last_name || "").trim() || String(h.last_name).length > 40) return "Enter a last name.";
    if (!validDate(h.date_of_birth)) return "Enter a date of birth.";
    if (!/^[A-Za-z]{1,2}\d[A-Za-z\d]?\s*\d[A-Za-z]{2}$/.test(String(h.postcode || "").trim())) return "Enter a UK postcode.";
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(String(h.email || "").trim()) || String(h.email).length > 80) return "Enter an email address.";
    if (String(h.address_line || "").length > 120) return "The address is too long.";
    return null;
  }

  // The policy record: everything the documents are made from. Bank details are kept only as the last two digits.
  function buildPolicy(o) {
    var dates = policyDates(o.today, o.term);
    var trust = o.trust ? { trustees: o.trust.trustees.slice(), beneficiaries: o.trust.beneficiaries.map(function (b) {
      return { name: b.name, relationship: b.relationship, share: b.share }; }) } : null;
    return {
      policy_number: o.policy_number, product: "Level term life insurance", status: "in_force",
      start_date: dates.start_date, end_date: dates.end_date, cancellation_window_ends: dates.cancellation_window_ends,
      sum_assured: o.sum_assured, term_years: o.term, smoker: o.smoker, monthly_premium: o.monthly,
      standard_monthly: o.standard_monthly, underwriting_outcome: o.outcome, underwriting_id: o.underwriting_id,
      basis: o.basis, onboarding_version: VERSION,
      // Kept so the premium can be worked out again when the customer reduces their cover (section 5).
      age_next_birthday_at_start: o.age_next_birthday, rating_multiplier: o.rating_multiplier,
      holder: { first_name: o.holder.first_name.trim(), last_name: o.holder.last_name.trim(), date_of_birth: o.holder.date_of_birth,
        address_line: String(o.holder.address_line || "").trim(), postcode: o.holder.postcode.trim().toUpperCase(), email: o.holder.email.trim() },
      direct_debit: { bank: DEMO_BANK.bank, account_holder: o.direct_debit.account_holder.trim(),
        account_ending: DEMO_BANK.account_number.slice(-2), payment_day: o.direct_debit.payment_day,
        first_collection: firstCollection(dates.start_date, o.direct_debit.payment_day) },
      needs: { purpose: o.needs.purpose, shape: o.needs.shape },
      trust: trust, checks: o.checks,
    };
  }

  return {
    VERSION: VERSION, FAKE_SANCTIONS_LIST: FAKE_SANCTIONS_LIST, DEMO_BANK: DEMO_BANK, OFFER_VALID_DAYS: OFFER_VALID_DAYS,
    COOLING_OFF_DAYS: COOLING_OFF_DAYS, PURPOSES: PURPOSES, SHAPES: SHAPES,
    addDays: addDays, validDate: validDate, policyDates: policyDates, ageNextBirthday: ageNextBirthday, idCheck: idCheck,
    bankProblem: bankProblem, firstCollection: firstCollection, needsProblem: needsProblem, demandsNeeds: demandsNeeds,
    trustProblem: trustProblem, holderProblem: holderProblem, buildPolicy: buildPolicy,
  };
});
