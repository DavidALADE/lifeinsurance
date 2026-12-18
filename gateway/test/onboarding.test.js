// Section 4 "done when": every document matches the decision record; no real-looking bank or ID details are accepted;
// the price comes from the underwriting record, not the browser; an offer becomes at most one policy.
import assert from "node:assert/strict";
import { test } from "node:test";

import D from "../../site/js/documents.js";
import O from "../../site/js/onboarding.js";
import { handle } from "../src/index.js";
import { sha256 } from "../src/crypto.js";
import { env, req } from "./fakes.js";

const T0 = new Date("2027-03-01T10:00:00Z");
const at = (days) => new Date(T0.getTime() + days * 86400000);
const call = async (e, path, opts = {}, now = T0) => {
  const r = await handle(req(path, opts), e, now);
  return { status: r.status, body: await r.json() };
};

const healthy = { height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 1,
  family_history_early_heart_disease: false, conditions: [] };
const rated = { ...healthy, weight_kg: 115 }; // BMI 36.3: rated up, no sign-off needed
const quote = { sum_assured: 250000, term: 25, smoker: false, age_next_birthday: 31 };

async function offer(e, answers = healthy) {
  const r = await call(e, "/api/underwrite", { method: "POST", body: { quote, answers } });
  assert.equal(r.body.stage, "decided");
  return r.body;
}

const holder = { first_name: "Sam", last_name: "Example", date_of_birth: "1996-07-14", address_line: "1 Test Street, Leeds",
  postcode: "LS1 4AP", email: "sam@example.com" };
const application = (id, extra = {}) => ({
  underwriting_id: id, passcode: "larkfield-demo", documents_read: true, holder,
  needs: { purpose: "family", shape: "level", understands_no_cash_value: true },
  direct_debit: { account_holder: "Sam Example", sort_code: "00-00-00", account_number: "12345678", payment_day: 1, mandate: true },
  trust: null, ...extra,
});
const onboard = (e, body, now = T0) => call(e, "/api/onboard", { method: "POST", body }, now);

test("an accepted offer becomes a policy whose documents match the decision record", async () => {
  const e = env({});
  const o = await offer(e);
  const r = await onboard(e, application(o.id));
  assert.equal(r.status, 200, JSON.stringify(r.body));
  assert.equal(r.body.issued, true);
  const rec = r.body.record;
  assert.match(rec.policy_number, /^LL-\d{8}$/);
  assert.equal(rec.monthly_premium, o.monthly);
  assert.equal(rec.monthly_premium, 30.77);
  assert.deepEqual([rec.start_date, rec.end_date, rec.cancellation_window_ends], ["2027-03-01", "2052-03-01", "2027-03-31"]);
  assert.equal(rec.direct_debit.first_collection, "2027-04-01");
  assert.equal(rec.direct_debit.account_ending, "78");
  assert.equal(JSON.stringify(rec).includes("12345678"), false, "the full account number is never stored");
  assert.deepEqual(rec.checks, ["ID_CHECK_PASSED_SYNTHETIC", "SANCTIONS_CLEAR_SYNTHETIC"]);

  // Each document carries the record's figures, and its fingerprint is in the onboarding record.
  const docs = D.all(rec);
  assert.deepEqual(docs.map((d) => d.key), ["schedule", "key_facts", "demands_needs", "cancellation"]);
  const schedule = D.toHtml(docs[0], rec);
  for (const s of [rec.policy_number, "£250,000", "£30.77", "1 March 2027", "1 March 2052", "31 March 2027", "1 April 2027"]) {
    assert.ok(schedule.includes(s), `schedule shows ${s}`);
  }
  assert.ok(D.toHtml(docs[3], rec).includes("31 March 2027"));
  const prof = await call(e, `/api/onboarding/${rec.policy_number}/record`);
  assert.equal(prof.status, 200);
  for (const [i, d] of docs.entries()) assert.equal(prof.body.documents[i].sha256, await sha256(D.toHtml(d, rec)));
  assert.equal(prof.body.policy.monthly_premium, 30.77);
  for (const secret of ["Sam", "Example", "LS1", "example.com", "1996"]) {
    assert.equal(JSON.stringify(prof.body).includes(secret), false, `professional record leaves out ${secret}`);
  }

  // The visitor can come back with the policy number and passcode.
  const back = await call(e, "/api/policies/open", { method: "POST", body: { policy_number: rec.policy_number, passcode: "larkfield-demo" } });
  assert.equal(back.status, 200);
  assert.deepEqual(back.body.record, rec);
});

test("a rated-up offer keeps its higher price, and the schedule says why", async () => {
  const e = env({});
  const o = await offer(e, rated);
  assert.equal(o.outcome, "rate_up");
  const r = await onboard(e, application(o.id));
  assert.equal(r.body.record.monthly_premium, o.monthly);
  assert.ok(o.monthly > 30.77);
  assert.ok(D.toHtml(D.all(r.body.record)[0], r.body.record).includes("higher than our standard premium of £30.77"));
});

test("only the demo bank details are accepted; anything that could be real is refused", async () => {
  const e = env({});
  const o = await offer(e);
  for (const dd of [{ sort_code: "20-00-00", account_number: "12345678" }, { sort_code: "00-00-00", account_number: "55779911" }]) {
    const r = await onboard(e, application(o.id, { direct_debit: { ...application(o.id).direct_debit, ...dd } }));
    assert.equal(r.status, 400);
    assert.match(r.body.error, /only accepts the demo bank details/);
  }
  const card = await onboard(e, application(o.id, { holder: { ...holder, address_line: "4111 1111 1111 1111" } }));
  assert.equal(card.status, 400);
  assert.match(card.body.error, /made-up details/);
  const noMandate = await onboard(e, application(o.id, { direct_debit: { ...application(o.id).direct_debit, mandate: false } }));
  assert.equal(noMandate.status, 400);
});

test("the identity check: the simulated sanctions list stops the policy; a date of birth must match the quote", async () => {
  const e = env({});
  const o = await offer(e);
  const hit = await onboard(e, application(o.id, { holder: { ...holder, first_name: "Test", last_name: "Sanctioned" } }));
  assert.equal(hit.status, 200);
  assert.equal(hit.body.issued, false);
  assert.match(hit.body.message, /simulated sanctions list/);
  const rec = await call(e, `/api/onboarding/${hit.body.onboarding_id}/record`);
  assert.deepEqual(rec.body.checks, ["SANCTIONS_MATCH"]);
  const older = await onboard(e, application(o.id, { holder: { ...holder, date_of_birth: "1980-01-01" } }));
  assert.equal(older.body.issued, false);
  assert.match(older.body.message, /doesn't match the age/);
  // A failed check doesn't use up the offer.
  assert.equal((await onboard(e, application(o.id))).body.issued, true);
});

test("an offer becomes at most one policy, only within 30 days, and only if there is an offer", async () => {
  const e = env({});
  const o = await offer(e);
  assert.equal((await onboard(e, application(o.id))).status, 200);
  const again = await onboard(e, application(o.id));
  assert.equal(again.status, 409);
  const o2 = await offer(e);
  assert.equal((await onboard(e, application(o2.id), at(31))).status, 409);
  assert.equal((await onboard(e, application(o2.id), at(29))).status, 200);
  const declined = await call(e, "/api/underwrite", { method: "POST", body: { quote, answers: { ...healthy,
    conditions: [{ code: "HEART_ATTACK", years_since_diagnosis: 0, controlled: true }] } } });
  assert.equal((await onboard(e, application(declined.body.id))).status, 409);
  assert.equal((await onboard(e, application("U-0000000000000000"))).status, 404);
});

test("a trust needs a trustee and shares adding up to 100%", async () => {
  const e = env({});
  const o = await offer(e);
  const bad = await onboard(e, application(o.id, { trust: { trustees: ["Alex Example"],
    beneficiaries: [{ name: "Jo Example", relationship: "Daughter", share: 60 }, { name: "Max Example", relationship: "Son", share: 30 }] } }));
  assert.equal(bad.status, 400);
  assert.match(bad.body.error, /add up to 100%/);
  const good = await onboard(e, application(o.id, { trust: { trustees: ["Alex Example"],
    beneficiaries: [{ name: "Jo Example", relationship: "Daughter", share: 50 }, { name: "Max Example", relationship: "Son", share: 50 }] } }));
  assert.equal(good.status, 200);
  const html = D.toHtml(D.all(good.body.record)[0], good.body.record);
  assert.ok(html.includes("discretionary trust") && html.includes("Jo Example (Daughter)") && html.includes("to the trustees"));
});

test("documents escape what visitors type", () => {
  const rec = O.buildPolicy({ policy_number: "LL-00000000", today: "2027-03-01", term: 10, sum_assured: 100000, smoker: false,
    monthly: 10, standard_monthly: 10, outcome: "accept", underwriting_id: "U-0", basis: "X",
    holder: { ...holder, first_name: "<script>alert(1)</script>" },
    direct_debit: { account_holder: "A", payment_day: 28 }, needs: { purpose: "other", shape: "increasing" }, trust: null, checks: [] });
  const html = D.all(rec).map((d) => D.toHtml(d, rec)).join("");
  assert.equal(html.includes("<script>"), false);
  assert.ok(html.includes("does not rise with inflation"));
});
