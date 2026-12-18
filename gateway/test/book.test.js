// Section 8 "done when": visitor data never leaves the gateway except as anonymised policy records.
import assert from "node:assert/strict";
import { test } from "node:test";

import { policyNumber } from "../src/crypto.js";
import { handle } from "../src/index.js";
import { env, req } from "./fakes.js";

const T0 = new Date("2027-03-01T10:00:00Z");
const call = async (e, path, body, now = T0) => {
  const r = await handle(req(path, body === undefined ? {} : { method: "POST", body }), e, now);
  return { status: r.status, body: await r.json() };
};
const HOLDER = { first_name: "Sam", last_name: "Example", date_of_birth: "1996-07-14", postcode: "LS1 4AP", email: "sam@example.com" };

async function policy(e) {
  const o = (await call(e, "/api/underwrite", { quote: { sum_assured: 250000, term: 25, smoker: false, age_next_birthday: 31 },
    answers: { height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 2, family_history_early_heart_disease: false, conditions: [] } })).body;
  const r = await call(e, "/api/onboard", { underwriting_id: o.id, passcode: "larkfield-demo", documents_read: true, holder: HOLDER,
    needs: { purpose: "family", shape: "level", understands_no_cash_value: true },
    direct_debit: { account_holder: "Sam Example", sort_code: "00-00-00", account_number: "12345678", payment_day: 1, mandate: true }, trust: null });
  return r.body.record;
}

test("the book export has policy facts only, under ids that don't reveal the policy number", async () => {
  const e = env({});
  const a = await policy(e), b = await policy(e);
  await call(e, "/api/account/cancel", { policy_number: b.policy_number, passcode: "larkfield-demo", reason: "cheaper", confirm: true });
  const out = await call(e, "/api/book/export");
  assert.equal(out.status, 200);
  assert.equal(out.body.count, 2);
  const text = JSON.stringify(out.body.policies);
  for (const secret of ["Sam", "Example", "1996-07-14", "LS1 4AP", "sam@example.com", "12345678", "00-00-00", a.policy_number, b.policy_number,
    "larkfield-demo", "cheaper", "T10:00"]) assert.ok(!text.includes(secret), `export leaks ${secret}`);
  // Both policies were issued in the same second, so find each by what happened to it rather than by position.
  const pa = out.body.policies.find((x) => !x.closure), pb = out.body.policies.find((x) => x.closure);
  assert.match(pa.id, /^V-[0-9a-f]{16}$/);
  assert.deepEqual(Object.keys(pa).sort(), ["age_next_birthday", "basis", "claim", "closure", "end_date", "id", "issued_at", "monthly_premium",
    "occupation_class", "rating_multiplier", "smoker", "start_date", "status", "sum_assured", "term_years", "underwriting_outcome"]);
  assert.equal(pa.age_next_birthday, 31);
  assert.equal(pa.occupation_class, 2);
  assert.equal(pa.issued_at, "2027-03-01");
  assert.equal(pa.closure, null);
  assert.equal(pb.closure.type, "cancelled_cooling_off");
  // The same policy keeps the same id night after night, so the back office can follow it.
  assert.ok((await call(e, "/api/book/export")).body.policies.some((x) => x.id === pa.id && !x.closure));
});

test("a policy row that onboarding didn't issue is never exported or claimed on (section 11 red-team)", async () => {
  const e = env({});
  const real = await policy(e);
  // A row written as the old quote-only route allowed: any cover, any premium, pointing at a real application.
  const number = policyNumber();
  const forged = { ...real, policy_number: number, sum_assured: 9e9, monthly_premium: 0.01 };
  e.DB.raw.prepare("INSERT INTO policies (policy_number, passcode_hash, salt, record, created, expires) VALUES (?, ?, ?, ?, ?, ?)")
    .run(number, "x", "y", JSON.stringify(forged), T0.toISOString(), "2099-01-01T00:00:00Z");
  const out = await call(e, "/api/book/export");
  assert.equal(out.body.count, 1);
  assert.ok(!JSON.stringify(out.body).includes("9000000000"));
  const claim = await call(e, "/api/claims", { policy_number: number,
    deceased: { first_name: "Sam", last_name: "Example", date_of_birth: HOLDER.date_of_birth },
    claimant: { name: "Alex Example", relationship: "executor", email: "alex@example.com" },
    date_of_death: "2027-09-10", death_certificate: true, passcode: "claim-demo" });
  assert.equal(claim.status, 409, JSON.stringify(claim.body));
});
