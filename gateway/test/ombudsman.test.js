// Section 6 "done when": the Ombudsman test set shows where Larkfield's claims decision agrees or differs.
// Each published decision (linked, not copied) is encoded as Larkfield's rules see it: was the undeclared matter
// discussed with the GP before applying, and would the insurer have declined or charged more. The rules then decide,
// and the result is compared with the outcome the Ombudsman accepted. docs/ombudsman-test-set.md publishes the table.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

import C from "../../site/js/claims.js";
import RB from "../../site/data/rating-basis.json" with { type: "json" };

const SET = JSON.parse(readFileSync(new URL("../../tests/fixtures/ombudsman_claims.json", import.meta.url), "utf8")).cases;
const DECLARED = { height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 1, family_history_early_heart_disease: false, conditions: [] };
const POLICY = { start_date: "2027-01-01", end_date: "2052-01-01", status: "in_force", sum_assured: 250000, term_years: 25,
  age_next_birthday: 31, rating_multiplier: 1.0, smoker: false, premiums_paid_gbp: 215.39 };
// A condition the published manual declines (a recent, uncontrolled heart attack), or rates up (controlled diabetes).
const STANDS_FOR = { decline: { code: "HEART_ATTACK", years_since_diagnosis: 0, controlled: false },
  rate_up: { code: "T2_DIABETES", years_since_diagnosis: 3, controlled: true } };

function larkfieldDecision(c) {
  const f = c.facts_for_our_rules;
  const scenario = f.undeclared_matter_discussed_with_gp_before_applying ? "deliberate" : "careless";
  const evidence = C.simulatedGpRecord(DECLARED, scenario, STANDS_FOR[f.insurer_would_have]);
  return C.decide(RB, POLICY, "2027-08-01", DECLARED, evidence);
}

const PAYS = (d) => d === "pay_full" || d === "pay_proportionate";

test("the Ombudsman test set: whether to pay agrees in every case; the full outcome in six, and the Claims manager can reach the other two", () => {
  assert.equal(SET.length, 8);
  const rows = SET.map((c) => ({ ref: c.ref, proposal: larkfieldDecision(c), theirs: c.outcome_the_ombudsman_accepted }));
  for (const r of rows) assert.equal(PAYS(r.proposal.decision), PAYS(r.theirs), `${r.ref}: whether the claim is paid`);
  const agree = rows.filter((r) => r.proposal.decision === r.theirs).map((r) => r.ref);
  assert.deepEqual(agree, ["DRN-4559985", "DRN-4652778", "DRN-5154864", "DRN-5341163", "DRN-5417880", "DRN-5456097"]);
  // The two the Ombudsman found deliberate or reckless: the rules propose careless (the insurer must show deliberate,
  // CIDRA s.5(4)) and flag the claim, so the Claims manager can make that finding with reasons.
  for (const r of rows.filter((x) => x.proposal.decision !== x.theirs)) {
    assert.equal(r.theirs, "avoid_keep_premiums", r.ref);
    assert.equal(r.proposal.decision, "avoid_refund_premiums", r.ref);
    assert.ok(C.canFindDeliberate(r.proposal), r.ref);
    assert.deepEqual(C.reviewOutcome(r.proposal, POLICY.sum_assured, false, "deliberate_or_reckless").decision, r.theirs);
  }
});
