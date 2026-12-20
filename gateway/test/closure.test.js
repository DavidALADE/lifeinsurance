// Section 7 "done when": each ending can be triggered and produces the right letter and record; a visitor can move a
// policy forward in time to reach lapse or expiry, with a labelled demonstration control.
import assert from "node:assert/strict";
import { test } from "node:test";

import CL from "../../site/js/closure.js";
import D from "../../site/js/documents.js";
import { handle } from "../src/index.js";
import { env, req } from "./fakes.js";

const T0 = new Date("2027-03-01T10:00:00Z");
const at = (s) => new Date(T0.getTime() + s * 1000);
const call = async (e, path, body, now = T0) => {
  const r = await handle(req(path, body === undefined ? {} : { method: "POST", body }), e, now);
  return { status: r.status, body: await r.json() };
};
const HOLDER = { first_name: "Sam", last_name: "Example", date_of_birth: "1996-07-14", postcode: "LS1 4AP", email: "sam@example.com" };

async function policy(e, payment_day = 1) {
  const o = (await call(e, "/api/underwrite", { quote: { sum_assured: 250000, term: 25, smoker: false, age_next_birthday: 31 },
    answers: { height_cm: 178, weight_kg: 75, units_alcohol_per_week: 6, occupation_class: 1, family_history_early_heart_disease: false, conditions: [] } })).body;
  const r = await call(e, "/api/onboard", { underwriting_id: o.id, passcode: "larkfield-demo", documents_read: true, holder: HOLDER,
    needs: { purpose: "family", shape: "level", understands_no_cash_value: true },
    direct_debit: { account_holder: "Sam Example", sort_code: "00-00-00", account_number: "12345678", payment_day, mandate: true }, trust: null });
  return { policy_number: r.body.record.policy_number, passcode: "larkfield-demo", record: r.body.record };
}
const keys = (record) => D.all(record).map((d) => d.key.replace(/_\d{4}-\d{2}-\d{2}.*$/, ""));

test("cancelling within 30 days: confirm first, cancelled from the start, letter; no more changes", async () => {
  const e = env({});
  const p = await policy(e);
  const auth = { policy_number: p.policy_number, passcode: p.passcode };
  assert.equal((await call(e, "/api/account/cancel", { ...auth, reason: "nope" })).status, 400);
  const ask = await call(e, "/api/account/cancel", { ...auth, reason: "not_needed" });
  assert.equal(ask.status, 409);
  assert.equal(ask.body.preview.within_cancellation_window, true);
  const done = await call(e, "/api/account/cancel", { ...auth, reason: "not_needed", confirm: true });
  assert.equal(done.body.record.status, "cancelled");
  assert.equal(done.body.record.closure.type, "cancelled_cooling_off");
  assert.ok(keys(done.body.record).includes("notice_cancelled"));
  const letter = D.toHtml(D.all(done.body.record).find((d) => d.key.startsWith("notice_cancelled")), done.body.record);
  assert.ok(letter.includes("nothing to refund"));
  assert.match((await call(e, "/api/account/change", { ...auth, change: { type: "payment_day", payment_day: 9 } })).body.error, /isn't in force/);
  assert.equal((await call(e, "/api/account/cancel", { ...auth, reason: "not_needed", confirm: true })).status, 400);
});

test("the refund rule: every premium back within 30 days, none after", () => {
  const r = { status: "in_force", start_date: "2027-03-01", end_date: "2052-03-01", cancellation_window_ends: "2027-03-31", monthly_premium: 30.77,
    term_years: 25, direct_debit: { payment_day: 20, first_collection: "2027-03-20" } };
  CL.runTo(r, "2027-03-25", {});
  assert.equal(CL.cancelPreview(r, "2027-03-25").refund_gbp, 30.77);
  assert.equal(CL.cancelPreview(r, "2027-04-01").refund_gbp, 0);
});

test("missed payments: a reminder and a month's grace; two in a row and the cover lapses", async () => {
  const e = env({});
  const p = await policy(e);
  const auth = { policy_number: p.policy_number, passcode: p.passcode };
  const m1 = await call(e, "/api/account/demo-time", { ...auth, step: "month", miss_next: true });
  assert.deepEqual(m1.body.events.map((x) => x.type), ["missed"]);
  assert.equal(m1.body.record.status, "in_force");
  assert.ok(keys(m1.body.record).includes("notice_missed_payment"));
  const m2 = await call(e, "/api/account/demo-time", { ...auth, step: "month" });
  assert.deepEqual(m2.body.events.map((x) => x.type), ["collected"], "paying again clears the missed payment");
  const m3 = await call(e, "/api/account/demo-time", { ...auth, step: "year", stop_paying: true });
  assert.deepEqual(m3.body.events.map((x) => x.type), ["missed", "lapsed"]);
  assert.equal(m3.body.record.status, "lapsed");
  assert.ok(keys(m3.body.record).includes("notice_lapsed"));
  assert.equal((await call(e, "/api/account/demo-time", { ...auth, step: "month" })).status, 400);

  // A death before the lapse is still covered; the policy keeps its lapsed status.
  const claim = await call(e, "/api/claims", { policy_number: p.policy_number, deceased: { first_name: "Sam", last_name: "Example", date_of_birth: HOLDER.date_of_birth },
    claimant: { name: "Alex Example", relationship: "executor", email: "alex@example.com" }, date_of_death: "2027-05-10",
    death_certificate: true, passcode: "claim-demo" }, at(10));
  const paid = await call(e, "/api/claims/open", { claim_id: claim.body.claim_id, passcode: "claim-demo" }, at(40));
  assert.equal(paid.body.decision.decision, "pay_full");

  const s = await call(e, "/api/closures/summary");
  assert.equal(s.body.endings.lapsed.count, 1);
  assert.equal(s.body.endings.lapsed.reached_by_demonstration_control, 1);
  assert.equal(s.body.lapse_rate, 1);
  assert.equal(JSON.stringify(s.body).match(/Sam|Example|LS1/), null);
});

test("a death after the lapse isn't covered", async () => {
  const e = env({});
  const p = await policy(e);
  const auth = { policy_number: p.policy_number, passcode: p.passcode };
  await call(e, "/api/account/demo-time", { ...auth, step: "year", stop_paying: true });
  const claim = await call(e, "/api/claims", { policy_number: p.policy_number, deceased: { first_name: "Sam", last_name: "Example", date_of_birth: HOLDER.date_of_birth },
    claimant: { name: "Alex Example", relationship: "executor", email: "alex@example.com" }, date_of_death: "2027-09-10",
    death_certificate: true, passcode: "claim-demo" });
  const kase = await call(e, "/api/claims/review-case", { claim_id: claim.body.claim_id, passcode: "claim-demo" }, at(25));
  assert.deepEqual(kase.body.proposal.reasons, ["POLICY_NOT_IN_FORCE"]);
});

test("the end of the term: the policy expires with a letter", async () => {
  const e = env({});
  const p = await policy(e);
  const r = await call(e, "/api/account/demo-time", { policy_number: p.policy_number, passcode: p.passcode, step: "end" });
  assert.equal(r.body.record.status, "expired");
  assert.equal(r.body.record.payments.paid_count, 25 * 12 - 1, "monthly from 1 April 2027 to 1 February 2052");
  assert.ok(keys(r.body.record).includes("notice_expired"));
  assert.equal((await call(e, "/api/closures/summary")).body.endings.expired.count, 1);
});

test("cancelling because it's unaffordable goes to the Customer care lead the same day", async () => {
  const e = env({});
  const p = await policy(e);
  const auth = { policy_number: p.policy_number, passcode: p.passcode };
  await call(e, "/api/account/cancel", { ...auth, reason: "afford", confirm: true });
  const open1 = await call(e, "/api/policies/open", auth, at(5));
  assert.equal(open1.body.waiting[0].role, "Customer care lead");
  const open2 = await call(e, "/api/policies/open", auth, at(50));
  const last = open2.body.messages[open2.body.messages.length - 1];
  assert.equal(last.from, "care_lead");
  assert.match(last.text, /cancelled your policy because of the cost.*MoneyHelper/);
});

test("section 13: a failed payment carries the bank's reason; a cancelled instruction stops later collections", async () => {
  const e = env({});
  const p = await policy(e);
  const auth = { policy_number: p.policy_number, passcode: p.passcode };
  assert.equal((await call(e, "/api/account/demo-time", { ...auth, step: "month", miss_next: true, fail_reason: "Z" })).status, 400);
  const m1 = await call(e, "/api/account/demo-time", { ...auth, step: "month", miss_next: true, fail_reason: "1" });
  assert.deepEqual(m1.body.events.map((x) => [x.type, x.code]), [["missed", "1"]]);
  assert.deepEqual(m1.body.record.payments.history.map((h) => [h.paid, h.reason || null]), [[false, "Instruction cancelled"]]);
  const letter = m1.body.record.notices.find((n) => n.type === "missed_payment");
  assert.equal(letter.code, "1");
  // Nothing more can be collected on a cancelled instruction, so the next month is missed too and the cover lapses.
  const m2 = await call(e, "/api/account/demo-time", { ...auth, step: "month" });
  assert.deepEqual(m2.body.events.map((x) => x.type), ["lapsed"]);
});
