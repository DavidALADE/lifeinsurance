// Section 6 "done when": scripted claims covering clean, careless and deliberate non-disclosure give the expected
// outcome; nobody can claim on a policy without the claim being recorded and checked.
import assert from "node:assert/strict";
import { test } from "node:test";

import C from "../../site/js/claims.js";
import D from "../../site/js/documents.js";
import RB from "../../site/data/rating-basis.json" with { type: "json" };
import { handle } from "../src/index.js";
import { env, req } from "./fakes.js";

const T0 = new Date("2027-03-01T10:00:00Z");
const at = (s) => new Date(T0.getTime() + s * 1000);
const post = async (e, path, body, now = T0) => {
  const r = await handle(req(path, { method: "POST", body }), e, now);
  return { status: r.status, body: await r.json() };
};
const get = async (e, path, now = T0) => {
  const r = await handle(req(path), e, now);
  return { status: r.status, body: await r.json() };
};

const HOLDER = { first_name: "Sam", last_name: "Example", date_of_birth: "1996-07-14", postcode: "LS1 4AP", email: "sam@example.com" };
async function policy(e, { sum_assured = 250000, trust = null } = {}) {
  const quote = { sum_assured, term: 25, smoker: false, age_next_birthday: 31 };
  const answers = { height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 1,
    family_history_early_heart_disease: false, conditions: [] };
  let o = (await post(e, "/api/underwrite", { quote, answers })).body;
  if (o.stage !== "decided") o = (await get(e, `/api/underwriting/${o.id}`, at(120))).body;
  const r = await post(e, "/api/onboard", { underwriting_id: o.id, passcode: "larkfield-demo", documents_read: true, holder: HOLDER,
    needs: { purpose: "family", shape: "level", understands_no_cash_value: true },
    direct_debit: { account_holder: "Sam Example", sort_code: "00-00-00", account_number: "12345678", payment_day: 1, mandate: true }, trust });
  assert.equal(r.body.issued, true, JSON.stringify(r.body));
  return r.body.record;
}

const claimFor = (p, extra = {}) => ({ policy_number: p.policy_number,
  deceased: { first_name: "sam", last_name: "EXAMPLE ", date_of_birth: HOLDER.date_of_birth },
  claimant: { name: "Alex Example", relationship: "executor", email: "alex@example.com" },
  date_of_death: "2027-09-10", death_certificate: true, passcode: "claim-demo", ...extra });
const follow = (e, c, now) => post(e, "/api/claims/open", { claim_id: c.claim_id, passcode: "claim-demo" }, now);

test("a clean claim: checked, GP record requested in the first two years, paid in full with a letter and payment confirmation", async () => {
  const e = env({});
  const p = await policy(e);
  const made = await post(e, "/api/claims", claimFor(p));
  assert.equal(made.status, 200, JSON.stringify(made.body));
  assert.match(made.body.claim_id, /^CL-\d{8}$/);
  assert.equal(made.body.stage, "gp_record");
  assert.deepEqual(made.body.evidence_needed, ["death_certificate", "gp_record"]);

  const done = await follow(e, made.body, at(25));
  assert.equal(done.body.stage, "decided");
  assert.equal(done.body.decision.decision, "pay_full");
  assert.equal(done.body.decision.amount_gbp, 250000);
  assert.equal(done.body.decision.signed_by, null, "a clean claim up to £250,000 needs no sign-off");
  const letters = D.claimLetters(done.body.record);
  assert.deepEqual(letters.map((l) => l.key), [`claim_decision_${made.body.claim_id}`, `claim_payment_${made.body.claim_id}`]);
  const html = D.toHtml(letters[0], done.body.record);
  assert.ok(html.includes("£250,000") && html.includes("sorry for your loss"));
  assert.equal(JSON.stringify(done.body.record).match(/LS1|sam@example|Alex/), null, "the claimant sees no address or contact details");

  // One claim per policy; the policy has ended and can't be changed.
  assert.equal((await post(e, "/api/claims", claimFor(p), at(30))).status, 409);
  const ch = await post(e, "/api/account/change", { policy_number: p.policy_number, passcode: "larkfield-demo",
    change: { type: "payment_day", payment_day: 9 } }, at(30));
  assert.match(ch.body.error, /isn't in force/);
  const acct = await post(e, "/api/policies/open", { policy_number: p.policy_number, passcode: "larkfield-demo" }, at(30));
  assert.equal(acct.body.record.status, "claim_paid");

  // The professional record: evidence and decision, no names or contact details.
  const rec = await get(e, `/api/claims/${made.body.claim_id}/record`, at(30));
  assert.equal(rec.body.proposal.decision, "pay_full");
  assert.deepEqual(rec.body.proposal.reasons, ["DEATH_WITHIN_TERM", "DECLARATION_MATCHES_RECORD"]);
  assert.equal(rec.body.claimant_relationship, "executor");
  assert.equal(JSON.stringify(rec.body).match(/Alex|Sam|Example|claim-demo/i), null);
});

test("nobody can claim without matching the policy; guesses are limited", async () => {
  const e = env({});
  const p = await policy(e);
  const wrong = await post(e, "/api/claims", claimFor(p, { deceased: { first_name: "Kim", last_name: "Example", date_of_birth: HOLDER.date_of_birth } }));
  assert.equal(wrong.status, 404);
  assert.equal((await post(e, "/api/claims", claimFor(p, { death_certificate: false }))).status, 400);
  assert.equal((await post(e, "/api/claims", claimFor(p, { policy_number: "LL-12345678" }))).status, 400);
  assert.match((await post(e, "/api/claims", claimFor(p, { claimant: { name: "Alex", relationship: "executor", email: "a@example.com AB123456C" } }))).body.error, /made-up/);
  for (let i = 0; i < 9; i++) await post(e, "/api/claims", claimFor(p, { deceased: { ...HOLDER, date_of_birth: "1990-01-01" } }));
  assert.equal((await post(e, "/api/claims", claimFor(p))).status, 429);
  assert.equal(e.DB.raw.prepare("SELECT COUNT(*) AS n FROM claims").get().n, 0);
  // A follow-up with the wrong passcode is refused.
  const e2 = env({});
  const p2 = await policy(e2);
  const made = (await post(e2, "/api/claims", claimFor(p2))).body;
  assert.equal((await post(e2, "/api/claims/open", { claim_id: made.claim_id, passcode: "not-mine" })).status, 401);
});

test("careless non-disclosure where we'd have charged more: a proportionate payment, signed by the simulated Claims manager", async () => {
  const e = env({});
  const p = await policy(e);
  const gp_record = { scenario: "careless", condition: { code: "T2_DIABETES", years_since_diagnosis: 3, controlled: true } };
  const made = (await post(e, "/api/claims", claimFor(p, { gp_record }))).body;
  const held = await follow(e, made, at(25));
  assert.equal(held.body.stage, "awaiting_sign_off");
  assert.equal(held.body.review_role, "Claims manager");
  const still = await follow(e, made, at(25 + 30));
  assert.equal(still.body.stage, "awaiting_sign_off");
  const done = await follow(e, made, at(20 + 46));
  assert.equal(done.body.decision.decision, "pay_proportionate");
  assert.equal(done.body.decision.signed_by, "Claims manager (simulated)");
  const ex = C.explain(RB, { age_next_birthday: 31, term_years: 25, sum_assured: 250000, smoker: false, rating_multiplier: 1 },
    { conditions: [], height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 1, family_history_early_heart_disease: false },
    C.simulatedGpRecord({ conditions: [] }, "careless", gp_record.condition));
  assert.ok(ex.correct_monthly > ex.charged_monthly);
  assert.ok(done.body.decision.amount_gbp < 250000 && done.body.decision.amount_gbp > 0);
  const letter = D.toHtml(D.claimLetters(done.body.record)[0], done.body.record);
  assert.ok(letter.includes("type 2 diabetes") && letter.includes(D.gbp(ex.correct_monthly)) && letter.includes("honest mistake"));
  const rec = (await get(e, `/api/claims/${made.claim_id}/record`, at(70))).body;
  assert.equal(rec.signer_type, "simulated_human");
  assert.deepEqual(rec.explanation.undeclared, [{ code: "T2_DIABETES", discussed_with_patient: false }]);
});

test("careless non-disclosure where we couldn't have offered cover: premiums refunded", async () => {
  const e = env({});
  const p = await policy(e);
  const made = (await post(e, "/api/claims", claimFor(p, { date_of_death: "2027-12-20",
    gp_record: { scenario: "careless", condition: { code: "HEART_ATTACK", years_since_diagnosis: 0, controlled: false } } }))).body;
  const done = await follow(e, made, at(20 + 46));
  assert.equal(done.body.decision.decision, "avoid_refund_premiums");
  // Collections on the 1st from 1 April to 1 December 2027: nine payments.
  assert.equal(done.body.decision.premium_refund_gbp, Math.round(9 * p.monthly_premium * 100) / 100);
  const letters = D.claimLetters(done.body.record);
  assert.equal(letters.length, 2, "the refund has a payment confirmation");
});

test("a condition the GP had discussed: careless by default; only the Claims manager can find it deliberate, with reasons", async () => {
  const e = env({});
  const p = await policy(e);
  const gp_record = { scenario: "deliberate", condition: { code: "T2_DIABETES", years_since_diagnosis: 3, controlled: true } };
  const made = (await post(e, "/api/claims", claimFor(p, { gp_record }))).body;
  const auth = { claim_id: made.claim_id, passcode: "claim-demo" };
  const kase = await post(e, "/api/claims/review-case", auth, at(25));
  assert.equal(kase.body.proposal.decision, "pay_proportionate", "the insurer must show deliberate (CIDRA s.5(4))");
  assert.ok(kase.body.proposal.reasons.includes("GP_DISCUSSED_BEFORE_APPLYING"));
  assert.equal(kase.body.can_find_deliberate, true);
  const noReasons = await post(e, "/api/claims/review", { ...auth, agree: false, finding: "deliberate_or_reckless" }, at(30));
  assert.equal(noReasons.status, 400);
  const signed = await post(e, "/api/claims/review", { ...auth, agree: false, finding: "deliberate_or_reckless",
    note: "Diagnosed and treated; answered no to a direct question" }, at(30));
  assert.equal(signed.body.decision.decision, "avoid_keep_premiums");
  assert.equal(signed.body.decision.signed_by, "Visitor acting as Claims manager");
  assert.equal(D.claimLetters(signed.body.record).length, 1, "nothing paid");
  const rec = (await get(e, `/api/claims/${made.claim_id}/record`, at(31))).body;
  assert.match(rec.sign_off_note, /^Found the misrepresentation deliberate or reckless: Diagnosed/);
  assert.equal((await post(e, "/api/claims/review", { ...auth, agree: true }, at(31))).status, 409);
});

test("a deliberate finding is refused where the GP hadn't discussed it; the Claims manager can overrule in the family's favour", async () => {
  const e = env({});
  const p = await policy(e);
  const gp_record = { scenario: "careless", condition: { code: "T2_DIABETES", years_since_diagnosis: 3, controlled: true } };
  const made = (await post(e, "/api/claims", claimFor(p, { gp_record }))).body;
  const auth = { claim_id: made.claim_id, passcode: "claim-demo" };
  await post(e, "/api/claims/open", auth, at(25));
  assert.equal((await post(e, "/api/claims/review", { ...auth, agree: false, finding: "deliberate_or_reckless", note: "x" }, at(30))).status, 400);
  const signed = await post(e, "/api/claims/review", { ...auth, agree: false, note: "Benefit of the doubt" }, at(30));
  assert.equal(signed.body.decision.decision, "pay_full");
  assert.ok(D.toHtml(D.claimLetters(signed.body.record)[0], signed.body.record).includes("decided to pay it in full"));
});

test("after two years no GP record is needed; a death after the end date is declined and signed", async () => {
  const e = env({});
  const p = await policy(e);
  const late = (await post(e, "/api/claims", claimFor(p, { date_of_death: "2030-05-05",
    gp_record: { scenario: "deliberate", condition: { code: "DEPRESSION", years_since_diagnosis: 2, controlled: true } } }))).body;
  assert.equal(late.stage, "decided");
  assert.deepEqual(late.evidence_needed, ["death_certificate"]);
  assert.equal(late.decision.decision, "pay_full");

  const e2 = env({});
  const p2 = await policy(e2);
  const after = (await post(e2, "/api/claims", claimFor(p2, { date_of_death: "2052-06-01" }))).body;
  assert.equal(after.stage, "awaiting_sign_off");
  const done = await post(e2, "/api/claims/review", { claim_id: after.claim_id, passcode: "claim-demo", agree: true }, at(5));
  assert.equal(done.body.decision.decision, "decline_not_covered");
  assert.equal(D.claimLetters(done.body.record).length, 1, "nothing paid, so no payment confirmation");
  assert.equal((await post(e2, "/api/claims", claimFor(p2, { date_of_death: "2060-01-01" }))).status, 409);
});

test("a claim over £250,000 is signed by the Claims manager even when it is clean", async () => {
  const e = env({});
  const p = await policy(e, { sum_assured: 400000 });
  const made = (await post(e, "/api/claims", claimFor(p, { date_of_death: "2030-01-01" }))).body;
  assert.equal(made.stage, "awaiting_sign_off");
  const done = await follow(e, made, at(50));
  assert.equal(done.body.decision.amount_gbp, 400000);
  assert.equal(done.body.decision.signed_by, "Claims manager (simulated)");
});
