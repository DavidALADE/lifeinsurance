// Larkfield Life policy changes (build plan section 5), shared by the website and the gateway.
// Customers can change their contact details, payment day and trust, reduce their cover or shorten their term.
// Reducing cover needs no new underwriting: the premium is worked out again on the original basis, entry age and
// rating, exactly as the Pricing agent priced the policy. Increasing cover would need a new application.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./rating.js"), require("./onboarding.js"));
  else root.LarkfieldServicing = factory(root.LarkfieldRating, root.LarkfieldOnboarding);
})(typeof self !== "undefined" ? self : this, function (R, O) {
  "use strict";

  var VERSION = "0.1.0";
  var TYPES = ["contact", "payment_day", "trust", "reduce_cover", "shorten_term"];

  function clone(x) { return JSON.parse(JSON.stringify(x)); }

  function canReprice(record, rb) {
    if (record.basis !== rb.basis.id) return "Your premium can't be worked out online at the moment. Please message us instead.";
    if (typeof record.rating_multiplier !== "number" || typeof record.age_next_birthday_at_start !== "number") {
      return "Your premium can't be worked out online for this policy. Please message us instead.";
    }
    return null;
  }

  function priceFor(record, sum, term, rb) {
    return R.ratedMonthlyPremium(rb, record.age_next_birthday_at_start, term, sum, record.smoker, record.rating_multiplier);
  }

  // Returns a problem string, or null.
  function changeProblem(record, change, rb, today) {
    if (!record || record.status !== "in_force") return "This policy can't be changed because it isn't in force.";
    if (!change || TYPES.indexOf(change.type) < 0) return "Choose what you'd like to change.";
    var p;
    if (change.type === "contact") {
      var h = { first_name: record.holder.first_name, last_name: record.holder.last_name, date_of_birth: record.holder.date_of_birth,
        address_line: change.address_line, postcode: change.postcode, email: change.email };
      return O.holderProblem(h);
    }
    if (change.type === "payment_day") {
      if (!Number.isInteger(change.payment_day) || change.payment_day < 1 || change.payment_day > 28) return "Choose a payment day between the 1st and the 28th.";
      if (change.payment_day === record.direct_debit.payment_day) return "That's already your payment day.";
      return null;
    }
    if (change.type === "trust") {
      if (change.trust === null) return record.trust ? "A trust can't be undone online. Please message us and we'll explain your options." : "Tell us who the trustees and beneficiaries are.";
      p = O.trustProblem(change.trust);
      if (p) return p;
      if (record.trust && record.trust.trustees.some(function (t) { return change.trust.trustees.indexOf(t) < 0; })) {
        return "Trustees can be added online, but not removed. Please message us to remove a trustee.";
      }
      return null;
    }
    p = canReprice(record, rb);
    if (p) return p;
    var age = record.age_next_birthday_at_start - 1;
    if (change.type === "reduce_cover") {
      if (!Number.isInteger(change.sum_assured) || change.sum_assured >= record.sum_assured) return "The new amount of cover should be less than £" + record.sum_assured.toLocaleString("en-GB") + ".";
      var e = R.eligibility(rb, age, record.term_years, change.sum_assured);
      return e.length ? e[0] : null;
    }
    // shorten_term
    if (!Number.isInteger(change.term_years) || change.term_years >= record.term_years) return "The new term should be shorter than " + record.term_years + " years.";
    var e2 = R.eligibility(rb, age, change.term_years, record.sum_assured);
    if (e2.length) return e2[0];
    if (O.policyDates(record.start_date, change.term_years).end_date <= today) return "That term would already have ended.";
    return null;
  }

  // What the change does, before the customer confirms it: the new premium for cover changes.
  function preview(record, change, rb) {
    if (change.type === "reduce_cover") return { monthly_premium: priceFor(record, change.sum_assured, record.term_years, rb) };
    if (change.type === "shorten_term") {
      return { monthly_premium: priceFor(record, record.sum_assured, change.term_years, rb),
        end_date: O.policyDates(record.start_date, change.term_years).end_date };
    }
    return {};
  }

  // Applies a valid change. Returns the new record; the old values are kept in its history.
  function applyChange(record, change, rb, today) {
    var r = clone(record), before, after;
    if (change.type === "contact") {
      before = { address_line: r.holder.address_line, postcode: r.holder.postcode, email: r.holder.email };
      r.holder.address_line = String(change.address_line || "").trim();
      r.holder.postcode = change.postcode.trim().toUpperCase();
      r.holder.email = change.email.trim();
      after = { address_line: r.holder.address_line, postcode: r.holder.postcode, email: r.holder.email };
    } else if (change.type === "payment_day") {
      before = { payment_day: r.direct_debit.payment_day };
      r.direct_debit.payment_day = change.payment_day;
      r.direct_debit.next_collection = O.firstCollection(today, change.payment_day);
      after = { payment_day: change.payment_day, next_collection: r.direct_debit.next_collection };
    } else if (change.type === "trust") {
      before = { trust: r.trust };
      r.trust = { trustees: change.trust.trustees.map(String), beneficiaries: change.trust.beneficiaries.map(function (b) {
        return { name: b.name, relationship: b.relationship, share: b.share }; }) };
      after = { trust: r.trust };
    } else {
      var p = preview(r, change, rb);
      before = { sum_assured: r.sum_assured, term_years: r.term_years, end_date: r.end_date, monthly_premium: r.monthly_premium };
      if (change.type === "reduce_cover") r.sum_assured = change.sum_assured;
      else { r.term_years = change.term_years; r.end_date = p.end_date; }
      r.monthly_premium = p.monthly_premium;
      after = { sum_assured: r.sum_assured, term_years: r.term_years, end_date: r.end_date, monthly_premium: r.monthly_premium };
    }
    r.history = (r.history || []).concat([{ date: today, type: change.type, before: before, after: after, servicing_version: VERSION }]);
    return r;
  }

  return { VERSION: VERSION, TYPES: TYPES, changeProblem: changeProblem, preview: preview, applyChange: applyChange, priceFor: priceFor };
});
