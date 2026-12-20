// Larkfield Life: how a policy ends (build plan section 7), shared by the website and the gateway.
// Follows the engine: Finance collects each month and a policy lapses after two Direct Debits missed in a row
// (engine/insurer/agents/finance.py, LAPSE_AFTER_MISSED = 2), and the customer can cancel for a full refund within
// 30 days of the start (engine/insurer/agents/onboarding.py). After the first missed payment the customer gets a
// reminder and stays covered until the next collection: that month is the grace period. Cancelling later ends cover
// with no refund, because the policy has no cash value. At the end date cover ends and nothing is paid.
//
// Section 13: each collection is kept in the policy's payment history, and an unpaid one carries the reason the bank
// gave, using the Bacs codes the engine's simulated bank uses (engine/insurer/sim/bank.py). After "instruction
// cancelled" or "account closed", nothing more can be collected until there's a new Direct Debit, as in the engine.
//
// A demonstration control moves one policy forward in time, so visitors can see a lapse or the end of a term.
// It only ever moves that policy's own demonstration date; the real date is never changed.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./onboarding.js"));
  else root.LarkfieldClosure = factory(root.LarkfieldOnboarding);
})(typeof self !== "undefined" ? self : this, function (O) {
  "use strict";

  var VERSION = "1.1.0";
  var LAPSE_AFTER_MISSED = 2;
  var REASON_CODES = { "0": "Refer to payer", "1": "Instruction cancelled", "B": "Account closed" };
  var MANDATE_AFTER = { "1": "cancelled", "B": "closed" };
  var MANDATE_CODE = { cancelled: "1", closed: "B" };
  var REASONS = { not_needed: "I don't need the cover any more", cheaper: "I've found cheaper cover", afford: "I can't afford it",
    other: "Another reason", none: "I'd rather not say" };

  function round2(x) { return Math.round(x * 100) / 100; }
  function pad(n) { return String(n).padStart(2, "0"); }
  function nextMonth(date, day) {
    var p = date.split("-").map(Number), y = p[0], m = p[1] + 1;
    if (m > 12) { m = 1; y++; }
    return y + "-" + pad(m) + "-" + pad(day);
  }

  function payments(r) {
    var p = r.payments || { paid_count: 0, paid_gbp: 0, missed_in_row: 0, demo_date: null };
    return Object.assign({ history: [], mandate: "active" }, p);
  }
  function nextDue(r) { return r.direct_debit.next_collection || r.direct_debit.first_collection; }
  // The policy's date: the real date, or later if the visitor has moved this policy forward.
  function policyDate(r, today) { var d = payments(r).demo_date; return d && d > today ? d : today; }

  function notice(r, n) { r.notices = (r.notices || []).concat([n]); }
  function close(r, type, date, extra) {
    r.status = { cancelled_cooling_off: "cancelled", cancelled: "cancelled", lapsed: "lapsed", expired: "expired" }[type];
    r.closure = Object.assign({ type: type, date: date, version: VERSION }, extra || {});
  }

  // Collections from the next due date up to toDate. plan: { miss_next, stop_paying, fail_reason } where fail_reason
  // is the Bacs code the visitor picks for a missed payment ("0" by default). Returns the events, in order.
  function runTo(r, toDate, plan) {
    plan = plan || {};
    var reason = REASON_CODES[plan.fail_reason] ? plan.fail_reason : "0";
    var pay = payments(r), events = [], due = nextDue(r), first = true;
    pay = { paid_count: pay.paid_count, paid_gbp: pay.paid_gbp, missed_in_row: pay.missed_in_row, demo_date: pay.demo_date,
      history: pay.history.slice(), mandate: pay.mandate };
    while (r.status === "in_force" && due <= toDate && due < r.end_date) {
      var code = MANDATE_CODE[pay.mandate] || ((plan.stop_paying || (plan.miss_next && first)) ? reason : null);
      first = false;
      if (!code) {
        pay.paid_count++; pay.paid_gbp = round2(pay.paid_gbp + r.monthly_premium); pay.missed_in_row = 0;
        pay.history.push({ date: due, amount: r.monthly_premium, paid: true });
        events.push({ date: due, type: "collected", amount: r.monthly_premium });
      } else {
        pay.missed_in_row++;
        if (MANDATE_AFTER[code]) pay.mandate = MANDATE_AFTER[code];
        pay.history.push({ date: due, amount: r.monthly_premium, paid: false, code: code, reason: REASON_CODES[code] });
        if (pay.missed_in_row < LAPSE_AFTER_MISSED) events.push({ date: due, type: "missed", amount: r.monthly_premium, code: code });
        else {
          close(r, "lapsed", due, { premiums_paid_gbp: pay.paid_gbp, refund_gbp: 0 });
          notice(r, { type: "lapsed", date: due });
          events.push({ date: due, type: "lapsed" });
          break;
        }
        notice(r, { type: "missed_payment", date: due, amount: r.monthly_premium, grace_until: nextMonth(due, r.direct_debit.payment_day),
          code: code });
      }
      due = nextMonth(due, r.direct_debit.payment_day);
    }
    if (r.status === "in_force" && toDate >= r.end_date) {
      close(r, "expired", r.end_date, { premiums_paid_gbp: pay.paid_gbp, refund_gbp: 0 });
      notice(r, { type: "expired", date: r.end_date });
      events.push({ date: r.end_date, type: "expired" });
    }
    if (r.status === "in_force") r.direct_debit.next_collection = due;
    pay.demo_date = toDate;
    r.payments = pay;
    return events;
  }

  function cancelProblem(r, reason) {
    if (!r || r.status !== "in_force") return "This policy isn't in force, so there's nothing to cancel.";
    if (!REASONS[reason]) return "Tell us why you're cancelling, or choose \"I'd rather not say\".";
    return null;
  }

  // What cancelling on this date means: inside the 30 days, every premium paid comes back; later, none does.
  function cancelPreview(r, today) {
    var date = policyDate(r, today), within = date <= r.cancellation_window_ends;
    return { date: date, within_cancellation_window: within, refund_gbp: within ? payments(r).paid_gbp : 0 };
  }

  function cancel(r, today, reason) {
    var p = cancelPreview(r, today);
    close(r, p.within_cancellation_window ? "cancelled_cooling_off" : "cancelled", p.date,
      { refund_gbp: p.refund_gbp, premiums_paid_gbp: payments(r).paid_gbp, reason: reason });
    notice(r, { type: "cancelled", date: p.date, refund_gbp: p.refund_gbp, within_cancellation_window: p.within_cancellation_window });
    return p;
  }

  // Moves this policy's demonstration date forward. step: "month" | "year" | "end".
  function demoTarget(r, today, step) {
    var from = policyDate(r, today), p = from.split("-").map(Number);
    if (step === "end") return r.end_date;
    if (step === "year") return O.addDays(p[0] + 1 + "-" + pad(p[1]) + "-" + pad(Math.min(p[2], 28)), 0);
    return nextMonth(from, Math.min(p[2], 28));
  }

  var PLAIN = { cancelled_cooling_off: "Cancelled within 30 days, with a full refund", cancelled: "Cancelled: no refund",
    lapsed: "Ended after two missed payments", expired: "Ended at the end of the term" };

  return { VERSION: VERSION, LAPSE_AFTER_MISSED: LAPSE_AFTER_MISSED, REASONS: REASONS, REASON_CODES: REASON_CODES, PLAIN: PLAIN, payments: payments, nextDue: nextDue,
    policyDate: policyDate, runTo: runTo, cancelProblem: cancelProblem, cancelPreview: cancelPreview, cancel: cancel, demoTarget: demoTarget };
});
