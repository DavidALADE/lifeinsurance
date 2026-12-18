// Larkfield Life rating engine for the website.
// A line-for-line port of insurer/agents/pricing.py in the simulation engine
// (github.com/DavidALADE/Claud_works). tests/test_rating_matches_engine.py
// checks the two agree to the penny across ages, terms and cover amounts.
(function (root) {
  "use strict";

  function qx(table, age) {
    var a = Math.min(Math.max(Math.floor(age), 0), table.length - 1);
    return table[a];
  }

  function mortality(rb, age, multiplier, smoker) {
    var b = rb.basis;
    var pop = (qx(rb.qx_male, age) + qx(rb.qx_female, age)) / 2;
    var ns = pop * b.selection / (1 + b.smoker_share * (b.smoker_factor - 1));
    var q = ns * (b.mortality_scale === undefined ? 1 : b.mortality_scale);
    q *= multiplier * (smoker ? b.smoker_factor : 1);
    return Math.min(q, 1);
  }

  function annualPremium(rb, age, term, sumAssured, multiplier, smoker) {
    var b = rb.basis;
    var v = 1 / (1 + b.interest);
    var alive = 1, pvClaims = 0, pvAnnuity = 0;
    for (var t = 0; t < term; t++) {
      var q = mortality(rb, age + t, multiplier, smoker);
      pvAnnuity += alive * Math.pow(v, t);
      pvClaims += alive * q * Math.pow(v, t + 1) * sumAssured;
      alive *= 1 - q;
    }
    return pvClaims / pvAnnuity * b.loading;
  }

  function monthlyPremium(rb, ageNextBirthday, term, sumAssured, smoker) {
    var annual = annualPremium(rb, ageNextBirthday, term, sumAssured, 1.0, smoker);
    return Math.max(Math.round(annual / 12 * 100) / 100, rb.min_monthly_premium);
  }

  // Price for a case rated by underwriting: the same formula with the manual's multiplier.
  function ratedMonthlyPremium(rb, ageNextBirthday, term, sumAssured, smoker, multiplier) {
    var annual = annualPremium(rb, ageNextBirthday, term, sumAssured, multiplier, smoker);
    return Math.max(Math.round(annual / 12 * 100) / 100, rb.min_monthly_premium);
  }

  function ageLastBirthday(dob, today) {
    var age = today.getFullYear() - dob.getFullYear();
    var m = today.getMonth() - dob.getMonth();
    if (m < 0 || (m === 0 && today.getDate() < dob.getDate())) age--;
    return age;
  }

  // Same eligibility rules as the Sales agent (insurer/agents/sales.py).
  function eligibility(rb, age, term, sumAssured) {
    var L = rb.limits, problems = [];
    var ageOk = age >= L.min_entry_age && age <= L.max_entry_age;
    if (!ageOk)
      problems.push("We can cover people aged " + L.min_entry_age + " to " + L.max_entry_age + " when the policy starts.");
    if (term < L.min_term_years || term > L.max_term_years)
      problems.push("Choose a term between " + L.min_term_years + " and " + L.max_term_years + " years.");
    else if (ageOk && age + term > L.max_expiry_age)
      problems.push("Cover must end by age " + L.max_expiry_age + ". The longest term we can offer you is " + Math.max(L.max_expiry_age - age, 0) + " years.");
    if (sumAssured < L.min_sum_assured || sumAssured > L.max_sum_assured)
      problems.push("Choose cover between £" + L.min_sum_assured.toLocaleString("en-GB") + " and £" + L.max_sum_assured.toLocaleString("en-GB") + ".");
    return problems;
  }

  var api = { mortality: mortality, annualPremium: annualPremium, monthlyPremium: monthlyPremium,
              ratedMonthlyPremium: ratedMonthlyPremium,
              ageLastBirthday: ageLastBirthday, eligibility: eligibility };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.LarkfieldRating = api;
})(this);
