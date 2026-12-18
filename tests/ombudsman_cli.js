// Prints the website's claims decision on each Financial Ombudsman test case (tests/fixtures/ombudsman_claims.json),
// encoded as in gateway/test/ombudsman.test.js, and what the Claims manager's finding reaches. Used by scripts/validate.py.
const path = require("path");
const fs = require("fs");
const C = require(path.join(__dirname, "..", "site", "js", "claims.js"));
const RB = JSON.parse(fs.readFileSync(path.join(__dirname, "..", "site", "data", "rating-basis.json"), "utf8"));
const SET = JSON.parse(fs.readFileSync(path.join(__dirname, "fixtures", "ombudsman_claims.json"), "utf8")).cases;
const DECLARED = { height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 1, family_history_early_heart_disease: false, conditions: [] };
const POLICY = { start_date: "2027-01-01", end_date: "2052-01-01", status: "in_force", sum_assured: 250000, term_years: 25,
  age_next_birthday: 31, rating_multiplier: 1.0, smoker: false, premiums_paid_gbp: 215.39 };
const STANDS_FOR = { decline: { code: "HEART_ATTACK", years_since_diagnosis: 0, controlled: false },
  rate_up: { code: "T2_DIABETES", years_since_diagnosis: 3, controlled: true } };
console.log(JSON.stringify({ version: C.VERSION, results: SET.map((c) => {
  const f = c.facts_for_our_rules;
  const evidence = C.simulatedGpRecord(DECLARED, f.undeclared_matter_discussed_with_gp_before_applying ? "deliberate" : "careless",
    STANDS_FOR[f.insurer_would_have]);
  const p = C.decide(RB, POLICY, "2027-08-01", DECLARED, evidence);
  // Where the rules differ, can the Claims manager reach the Ombudsman's outcome by finding the omission deliberate?
  const finding = C.canFindDeliberate(p) ? C.reviewOutcome(p, POLICY.sum_assured, false, "deliberate_or_reckless").decision : null;
  return { ref: c.ref, url: c.url, ombudsman: c.outcome_the_ombudsman_accepted, ombudsman_finding: c.ombudsman_finding,
    rules: p.decision, manager_finding_gives: finding,
    agrees_by_rules: p.decision === c.outcome_the_ombudsman_accepted,
    agrees_with_manager: p.decision === c.outcome_the_ombudsman_accepted || finding === c.outcome_the_ombudsman_accepted };
}) }));
