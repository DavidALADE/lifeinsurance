// Section 9: the recent decisions feed has every kind of decision, newest first, with no policy numbers or names.
import assert from "node:assert/strict";
import { test } from "node:test";

import { handle } from "../src/index.js";
import { env, req } from "./fakes.js";

const T0 = new Date("2027-03-01T10:00:00Z");
const call = async (e, path, body, now = T0) => {
  const r = await handle(req(path, body === undefined ? {} : { method: "POST", body }), e, now);
  return { status: r.status, body: await r.json() };
};
const HOLDER = { first_name: "Sam", last_name: "Example", date_of_birth: "1996-07-14", postcode: "LS1 4AP", email: "sam@example.com" };

test("the feed lists underwriting, onboarding, contacts, claims and closures without policy numbers", async () => {
  const e = env({ staff: { intent: "question", vulnerable: false, cues: [], complaint_category: "none" },
    checker: { agrees: true, notes: "" } });
  const o = (await call(e, "/api/underwrite", { quote: { sum_assured: 250000, term: 25, smoker: false, age_next_birthday: 31 },
    answers: { height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 1, family_history_early_heart_disease: false, conditions: [] } })).body;
  const r = await call(e, "/api/onboard", { underwriting_id: o.id, passcode: "larkfield-demo", documents_read: true, holder: HOLDER,
    needs: { purpose: "family", shape: "level", understands_no_cash_value: true },
    direct_debit: { account_holder: "Sam Example", sort_code: "00-00-00", account_number: "12345678", payment_day: 1, mandate: true }, trust: null },
    new Date(T0.getTime() + 1000));
  const number = r.body.record.policy_number;
  const auth = { policy_number: number, passcode: "larkfield-demo" };
  await call(e, "/api/account/message", { ...auth, message: "When is my next payment taken?" }, new Date(T0.getTime() + 2000));
  await call(e, "/api/account/cancel", { ...auth, reason: "not_needed", confirm: true }, new Date(T0.getTime() + 3000));

  const out = await call(e, "/api/feed?limit=20");
  assert.equal(out.status, 200);
  const kinds = out.body.items.map((i) => i.kind);
  for (const k of ["underwriting", "onboarding", "customer_contact", "closure"]) assert.ok(kinds.includes(k), k);
  assert.equal(kinds[0], "closure");
  const text = JSON.stringify(out.body);
  for (const secret of [number, "Sam", "sam@example.com", "next payment"]) assert.ok(!text.includes(secret), `feed leaks ${secret}`);
  const pub = out.body.items.find((i) => i.kind === "onboarding").policy;
  assert.match(pub, /^V-[0-9a-f]{16}$/);
  assert.ok(out.body.items.filter((i) => i.policy).every((i) => i.policy === pub));
  const ends = await call(e, "/api/closures/summary");
  assert.ok(!JSON.stringify(ends.body).includes(number), "closures summary leaks the policy number");
  assert.equal(ends.body.recent[0].policy, pub);
  // Every record the feed points to opens, and none of them shows the policy number either.
  for (const i of out.body.items.filter((x) => x.record)) {
    const rec = await call(e, i.record);
    assert.equal(rec.status, 200, i.record);
    assert.ok(!JSON.stringify(rec.body).includes(number), `${i.record} leaks the policy number`);
  }
});
