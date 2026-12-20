// Section 7: how a policy ends. Cancelling (a full refund within 30 days, none after), missed payments (a reminder,
// a month's grace, then lapse after two in a row, as in the engine), the end of the term, and claims (section 6).
// Each ending writes a closing letter into the policy record and a row in the closures table for professionals.
//
// A labelled demonstration control moves one policy forward in time, so a visitor can see a lapse or the end of the
// term without waiting years. It changes that policy's own demonstration date only.
//
// People in the loop, by choice: a customer who cancels because they can't afford it is passed to the Customer care
// lead the same day (section 5's vulnerable-customer gate).
//
// Section 14 (credit control): a missed premium opens an arrears case with letters and a 30-day grace period, and the
// customer can ask for support in My account (POST /api/account/arrears). A lapse of a customer showing signs of
// difficulty waits for the Customer care lead; support beyond the published rules waits for a Credit control manager;
// a restart after 3 months where health has changed waits for an Underwriter. In this demonstration a labelled
// simulated reviewer acts after 45 seconds, or the visitor plays the reviewer (section 5's sign-off flow).

import { publicId } from "./book.js";
import CL from "../../site/js/closure.js";
import { randomHex } from "./crypto.js";
import { authenticate } from "./service.js";
import * as store from "./store.js";

const saveRecord = (db, number, record) =>
  db.prepare("UPDATE policies SET record = ? WHERE policy_number = ?").bind(JSON.stringify(record), number).run();

function monthsBetween(a, b) {
  const [y1, m1, d1] = a.split("-").map(Number), [y2, m2, d2] = b.split("-").map(Number);
  return Math.max(0, (y2 - y1) * 12 + (m2 - m1) - (d2 < d1 ? 1 : 0));
}

// Records one ending. Called for cancellations, lapses, expiries and settled claims.
export async function recordClosure(db, now, record, type, date, { refund = 0, reason = null, demonstration = false } = {}) {
  const pay = CL.payments(record);
  await db.prepare(`INSERT OR IGNORE INTO closures (id, at, policy_number, type, effective_date, demonstration, months_in_force,
      premiums_paid_gbp, refund_gbp, reason, closure_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(`X-${randomHex(8)}`, now.toISOString(), record.policy_number, type, date, demonstration ? 1 : 0,
      monthsBetween(record.start_date, date), pay.paid_gbp, refund, reason, CL.VERSION).run();
}

export async function cancel(db, now, body) {
  const auth = await authenticate(db, now, body);
  if (Array.isArray(auth)) return auth;
  const record = auth.record, today = store.today(now);
  const problem = CL.cancelProblem(record, body.reason);
  if (problem) return [400, { error: problem }];
  const preview = CL.cancelPreview(record, today);
  if (body.confirm !== true) return [409, { error: "Please confirm you want to cancel.", preview }];
  CL.cancel(record, today, body.reason);
  await saveRecord(db, auth.row.policy_number, record);
  await recordClosure(db, now, record, record.closure.type, record.closure.date,
    { refund: preview.refund_gbp, reason: body.reason, demonstration: preview.date > today });
  // Cancelling because money is tight is a sign of possible financial difficulty: the care lead looks the same day.
  if (body.reason === "afford") {
    await db.prepare(`INSERT INTO contacts (id, at, day, policy_number, decision_id, source, intent, vulnerable, vulnerability_cues,
        complaint_category, uphold, reasons, gate, stage) VALUES (?, ?, ?, ?, NULL, 'rules', 'cancellation', 1, ?, 'none', 0, ?, 'vulnerable_customer', 'awaiting_sign_off')`)
      .bind(`S-${randomHex(8)}`, now.toISOString(), today, auth.row.policy_number, JSON.stringify(["financial"]),
        JSON.stringify(["CANCELLED_CANNOT_AFFORD"])).run();
  }
  return [200, { record, preview }];
}

export async function demoTime(db, now, body) {
  const auth = await authenticate(db, now, body);
  if (Array.isArray(auth)) return auth;
  const record = auth.record, today = store.today(now);
  if (record.status !== "in_force") return [400, { error: "This policy has ended." }];
  if (!["month", "year", "end"].includes(body.step)) return [400, { error: "choose month, year or end" }];
  const to = CL.demoTarget(record, today, body.step);
  if (body.fail_reason !== undefined && !CL.REASON_CODES[body.fail_reason]) return [400, { error: "choose a reason the bank gives: 0, 1, 2 or B" }];
  const events = CL.runTo(record, to, { miss_next: body.miss_next === true, stop_paying: body.stop_paying === true,
    fail_reason: body.fail_reason });
  await saveRecord(db, auth.row.policy_number, record);
  if (events.some((e) => e.type === "held_for_care_lead")) {
    await waitFor(db, now, auth.row.policy_number, "lapse_flagged_customer", ["ARREARS_FLAG_OPEN", "LAPSE_NEEDS_CUSTOMER_CARE_LEAD"], record.arrears.flags);
  }
  if (record.status !== "in_force") {
    await recordClosure(db, now, record, record.closure.type, record.closure.date, { demonstration: true });
  }
  return [200, { record, events }];
}

// A restarted policy is in force again, so its lapse no longer counts as an ending (the nightly book follows).
export async function reinstated(db, number) {
  await db.prepare("DELETE FROM closures WHERE policy_number = ? AND type = 'lapsed'").bind(number).run();
}

// A step that waits for a person, in the contacts table (section 5's sign-off flow moves it on).
async function waitFor(db, now, number, gate, reasons, cues = []) {
  await db.prepare(`INSERT INTO contacts (id, at, day, policy_number, decision_id, source, intent, vulnerable, vulnerability_cues,
      complaint_category, uphold, reasons, gate, stage) VALUES (?, ?, ?, ?, NULL, 'rules', 'credit_control', ?, ?, 'none', 0, ?, ?, 'awaiting_sign_off')`)
    .bind(`S-${randomHex(8)}`, now.toISOString(), store.today(now), number, cues.length ? 1 : 0, JSON.stringify(cues),
      JSON.stringify(reasons), gate).run();
}

// Section 14: the customer asks for support with what they owe, or to restart a lapsed policy.
// body.action: "support" with option (payment_holiday | new_mandate | spread_arrears) and months; or "reinstate"
// with health_unchanged (needed from 3 months after the lapse).
export async function arrears(db, now, body) {
  const auth = await authenticate(db, now, body);
  if (Array.isArray(auth)) return auth;
  const record = auth.record, today = store.today(now), number = auth.row.policy_number;
  if (body.action === "support") {
    const t = CL.askSupport(record, body.option, body.months, today);
    if (t.error) return [400, { error: t.error }];
    await saveRecord(db, number, record);
    if (t.granted !== true) await waitFor(db, now, number, "credit_control_exception", [t.terms.exception, "CREDIT_CONTROL_MANAGER_DECIDES"]);
    return [200, { record, result: t }];
  }
  if (body.action === "reinstate") {
    const health = body.health_unchanged === true ? true : body.health_unchanged === false ? false : undefined;
    const p = CL.reinstate(record, today, health);
    if (p.error) return [400, { error: p.error, preview: p }];
    if (p.decision === "too_late") return [400, { error: "It's more than 6 months since your cover ended, so it can't be restarted. You're welcome to apply again.", preview: p }];
    await saveRecord(db, number, record);
    if (p.decision === "refer_underwriter") {
      await waitFor(db, now, number, "health_based_adverse_decision", ["RESTART_3_TO_6_MONTHS_HEALTH_CHANGED", "UNDERWRITER_DECIDES"]);
    } else {
      await reinstated(db, number);
    }
    return [200, { record, result: p }];
  }
  return [400, { error: "choose support or reinstate" }];
}

// For professionals: how policies have ended, and the lapse rate. No names; policies only under their public id.
export async function summary(db) {
  const { results } = await db.prepare(`SELECT type, COUNT(*) AS n, SUM(refund_gbp) AS refunds, SUM(demonstration) AS demonstration
    FROM closures GROUP BY type ORDER BY type`).all();
  const issued = (await db.prepare("SELECT COUNT(*) AS n FROM onboarding WHERE issued = 1").first()).n;
  const recent = await db.prepare(`SELECT policy_number, type, effective_date, demonstration, months_in_force, premiums_paid_gbp,
    refund_gbp, reason FROM closures ORDER BY at DESC LIMIT 50`).all();
  const by = Object.fromEntries((results || []).map((r) => [r.type, { count: r.n, refunds_gbp: Math.round((r.refunds || 0) * 100) / 100,
    reached_by_demonstration_control: r.demonstration || 0 }]));
  const lapsed = by.lapsed ? by.lapsed.count : 0;
  return [200, { policies_issued: issued, endings: by, lapse_rate: issued ? Math.round((lapsed / issued) * 10000) / 10000 : null,
    note: "Lapses and expiries reached with the demonstration control are counted separately in reached_by_demonstration_control.",
    recent: await Promise.all((recent.results || []).map(async ({ policy_number, ...r }) => ({ policy: await publicId(db, policy_number), ...r }))) }];
}
