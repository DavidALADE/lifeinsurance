// Reads [{application}, ...] as JSON on stdin; prints the website manual's decision for each.
const path = require("path");
const fs = require("fs");
const U = require(path.join(__dirname, "..", "site", "js", "underwriting.js"));
const apps = JSON.parse(fs.readFileSync(0, "utf8"));
console.log(JSON.stringify(apps.map((a) => {
  const h = { bmi: U.bmi(a.height_cm, a.weight_kg), units_alcohol_per_week: a.units_alcohol_per_week,
    conditions: a.conditions, family_history_early_heart_disease: a.family_history_early_heart_disease };
  const r = U.manualRating(h, a.occupation_class);
  const gate = U.gateFor(r.outcome, a.sum_assured);
  const after = r.outcome === "refer" ? U.simulatedReferralDecision(r).outcome : r.outcome;
  return { ...r, gate, after_sign_off: after };
})));
