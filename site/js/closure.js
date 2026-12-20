// Larkfield Life: how a policy ends (build plan section 7), shared by the website and the gateway.
// The customer can cancel for a full refund within 30 days of the start (engine/insurer/agents/onboarding.py).
// Cancelling later ends cover with no refund, because the policy has no cash value. At the end date cover ends and
// nothing is paid.
//
// Section 13: each collection is kept in the policy's payment history, and an unpaid one carries the reason the bank
// gave, using the Bacs codes the engine's simulated bank uses (engine/insurer/sim/bank.py). After "instruction
// cancelled" or "account closed", nothing more can be collected until there's a new Direct Debit, as in the engine.
//
// Section 14 (credit control, engine/insurer/agents/credit_control.py): a missed premium never ends a policy on its
// own (FCA ICOBS 2.7). It opens an arrears case with a 30-day grace period in which cover carries on, letters on day
// 1, 7 and 21 in fixed wording, and one more collection for "refer to payer". The customer can take a payment holiday
// of up to 3 months (longer, or a second within 12 months, goes to a Credit control manager), set up a new Direct
// Debit, or have what's owed collected with the next premiums; no fees. At the end of the grace period the policy
// lapses only if every letter was sent, support was offered, nothing was agreed and no sign of difficulty is open;
// with a sign open, the Customer care lead decides. A lapsed policy can be restarted within 6 months by paying what's
// owed (from 3 months, with a short health declaration).
//
// A demonstration control moves one policy forward in time, so visitors can see a lapse or the end of a term.
// It only ever moves that policy's own demonstration date; the real date is never changed.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory(require("./onboarding.js"));
  else root.LarkfieldClosure = factory(root.LarkfieldOnboarding);
})(typeof self !== "undefined" ? self : this, function (O) {
  "use strict";

  var VERSION = "2.0.0";
  var REASON_CODES = { "0": "Refer to payer", "1": "Instruction cancelled", "2": "Payer deceased", "B": "Account closed" };
  var MANDATE_AFTER = { "1": "cancelled", "B": "closed" };
  var MANDATE_CODE = { cancelled: "1", closed: "B" };
  var REASONS = { not_needed: "I don't need the cover any more", cheaper: "I've found cheaper cover", afford: "I can't afford it",
    other: "Another reason", none: "I'd rather not say" };
  // Section 14: the engine's credit control rules (engine/insurer/agents/credit_control.py; a test checks they match).
  var GRACE_DAYS = 30, CONTACT_DAYS = [1, 7, 21], REPRESENT_AFTER_DAYS = 10, MAX_HOLIDAY_MONTHS = 3, HOLIDAY_REPAY_MONTHS = 12,
    HOLIDAY_GAP_MONTHS = 12, REINSTATE_MONTHS = 6, REINSTATE_NO_QUESTIONS_MONTHS = 3;
  var LETTERS = {
    CC_DAY1_REFER: "Your premium of £{amount} on {due} wasn't paid by your bank. Your cover carries on. We'll collect it once more on {represent_on}; you don't need to do anything if the money is there. If things are hard at the moment, reply and tell us: we can help, and there are no fees.",
    CC_DAY1_CANCELLED: "Your bank told us your Direct Debit to us was cancelled, so your premium of £{amount} on {due} wasn't paid. Your cover carries on for now. Did you mean to cancel your policy? If not, set up a new Direct Debit in My account. If you did, tell us and we'll end it properly and confirm it in writing.",
    CC_DAY1_ACCOUNT_CLOSED: "Your bank told us the account your premiums come from has closed, so £{amount} on {due} wasn't paid. Your cover carries on for now. Please give us new bank details in My account.",
    CC_DAY7_SUPPORT: "We still haven't received £{amount}. Your cover carries on until {grace_ends}. If money is tight, we can move your payment date, pause your payments for up to 3 months while your cover carries on (missed premiums are then spread over 12 months), or lower your cover or shorten your term to reduce the premium, with no health questions. None of these has a fee. Free, impartial help with money worries: moneyhelper.org.uk.",
    CC_DAY21_FINAL: "Your cover will end on {grace_ends} unless we receive £{amount} or hear from you. If you reply, we'll find a way that works for you. If your cover does end, you can restart it within 6 months by paying what's owed.",
    CC_BEREAVEMENT: "We're very sorry for your loss. We won't ask for any more premiums. Our claims team will write to you separately to explain, one step at a time, what happens next.",
    CC_NO_WRITE_OFF: "We can't cancel what's owed, but we can help you pay it in a way that works for you: we can move your payment date, pause your payments for up to 3 months while your cover carries on, or lower your cover to reduce the premium. None of these has a fee.",
    CC_SUPPORT_AGREED: "We've agreed: {terms}. Your cover carries on. There is no fee.",
    CC_SUPPORT_REFERRED: "Thank you. A member of our credit control team will confirm this within 2 working days. Your cover carries on while they do.",
    CC_CANCELLED: "As you asked, your policy has ended. Nothing more is owed and we won't collect any more premiums.",
    CC_LAPSED: "Your cover ended on {grace_ends} because premiums weren't paid. You can restart it until {reinstate_by} by paying £{amount}. If you do that by {no_questions_by}, there are no health questions.",
    CC_REINSTATED: "Your cover has restarted from today, on the same terms as before.",
  };
  var MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

  function round2(x) { return Math.round(x * 100) / 100; }
  function pad(n) { return String(n).padStart(2, "0"); }
  function nextMonth(date, day) {
    var p = date.split("-").map(Number), y = p[0], m = p[1] + 1;
    if (m > 12) { m = 1; y++; }
    return y + "-" + pad(m) + "-" + pad(day);
  }
  function addMonths(date, n) {
    var p = date.split("-").map(Number), t = p[0] * 12 + (p[1] - 1) + n;
    return Math.floor(t / 12) + "-" + pad(t % 12 + 1) + "-" + pad(Math.min(p[2], 28));
  }
  function monthsBetween(a, b) {
    var x = a.split("-").map(Number), y = b.split("-").map(Number);
    return (y[0] - x[0]) * 12 + y[1] - x[1];
  }
  function longDate(iso) { var p = iso.split("-").map(Number); return p[2] + " " + MONTHS[p[1] - 1] + " " + p[0]; }
  function money(x) { return x.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 }); }
  function letterText(code, vals) {
    return LETTERS[code].replace(/\{(\w+)\}/g, function (_, k) {
      var v = vals[k];
      return typeof v === "number" ? money(v) : /^\d{4}-\d{2}-\d{2}$/.test(String(v)) ? longDate(v) : String(v);
    });
  }

  function payments(r) {
    var p = r.payments || { paid_count: 0, paid_gbp: 0, missed_in_row: 0, demo_date: null };
    return Object.assign({ history: [], mandate: "active" }, p);
  }
  function nextDue(r) { return r.direct_debit.next_collection || r.direct_debit.first_collection; }
  // The policy's date: the real date, or later if the visitor has moved this policy forward.
  function policyDate(r, today) { var d = payments(r).demo_date; return d && d > today ? d : today; }
  function arrearsOpen(r) { return !!(r.arrears && r.arrears.status === "open"); }

  function notice(r, n) { r.notices = (r.notices || []).concat([n]); }
  function close(r, type, date, extra) {
    r.status = { cancelled_cooling_off: "cancelled", cancelled: "cancelled", lapsed: "lapsed", expired: "expired" }[type];
    r.closure = Object.assign({ type: type, date: date, version: VERSION }, extra || {});
  }

  // ---- section 14: arrears cases ------------------------------------------------------------------------------------
  function sendLetter(r, a, day, code, vals) {
    var date = day === null ? vals.today : O.addDays(a.due, day);
    var l = { day: day, date: date, letter: code, text: letterText(code, vals) };
    a.letters.push(l);
    notice(r, { type: "arrears_letter", date: date, letter: code, text: l.text });
  }

  // Opens a case for a missed premium and works it up to the end of the grace period. plan.stop_paying: the
  // re-presentation fails too.
  function openArrears(r, pay, due, code, amount, plan, events) {
    var a = { opened: due, due: due, code: code, owed: amount, grace_ends: O.addDays(due, GRACE_DAYS), letters: [], flags: [],
      represent_on: code === "0" ? O.addDays(due, REPRESENT_AFTER_DAYS) : null, status: "open", route: "chase",
      offers: ["move_date", "payment_holiday", "reduce_cover", "shorter_term"].concat(pay.mandate !== "active" ? ["new_mandate"] : []) };
    r.arrears = a;
    var vals = { amount: amount, due: due, grace_ends: a.grace_ends, represent_on: a.represent_on || due };
    if (code === "2") {  // payer deceased: never chased; claims takes over
      a.route = "claims"; a.status = "closed"; a.outcome = "claims"; a.offers = [];
      sendLetter(r, a, 1, "CC_BEREAVEMENT", vals);
      events.push({ date: due, type: "passed_to_claims", code: code });
      return;
    }
    var first = { "0": "CC_DAY1_REFER", "1": "CC_DAY1_CANCELLED", B: "CC_DAY1_ACCOUNT_CLOSED" }[code];
    sendLetter(r, a, 1, first, vals);
    sendLetter(r, a, 7, "CC_DAY7_SUPPORT", vals);
    events.push({ date: due, type: "missed", amount: amount, code: code });
    if (a.represent_on) {
      var ok = !plan.stop_paying;  // a one-off miss is paid on the second try; "stop paying" fails again
      pay.history.push({ date: a.represent_on, amount: amount, paid: ok, represented: true, code: ok ? undefined : "0",
        reason: ok ? undefined : REASON_CODES["0"] });
      if (ok) {
        pay.paid_count++; pay.paid_gbp = round2(pay.paid_gbp + amount); pay.missed_in_row = 0;
        a.owed = 0; a.status = "closed"; a.outcome = "represented";
        events.push({ date: a.represent_on, type: "represented", amount: amount });
        return;
      }
    }
    sendLetter(r, a, 21, "CC_DAY21_FINAL", vals);
  }

  // What the record is missing before a lapse may happen (the engine's lapse_check).
  function lapseMissing(a, date) {
    var m = [], sent = a.letters.map(function (l) { return l.day; });
    CONTACT_DAYS.forEach(function (d) { if (sent.indexOf(d) < 0) m.push("letter_day_" + d); });
    if (!a.offers || !a.offers.length) m.push("support_offered");
    if (a.arrangement) m.push("arrangement_in_place");
    if (a.pending) m.push("support_request_pending");
    if (a.route === "claims") m.push("passed_to_claims");
    if (date < a.grace_ends) m.push("grace_not_ended");
    return m;
  }

  function lapseNow(r, pay, date, signedBy) {
    var a = r.arrears, owed = round2(a.owed + (r.instalments ? r.instalments.owed : 0));  // arrears and any plan not yet repaid
    close(r, "lapsed", date, { premiums_paid_gbp: pay.paid_gbp, refund_gbp: 0, owed_gbp: owed, signed_by: signedBy || null });
    a.status = "closed"; a.outcome = "lapsed";
    r.instalments = null; r.holiday = null;
    r.lapse = { on: date, owed_gbp: owed, premium: r.monthly_premium, status: "lapsed" };
    var by = addMonths(date, REINSTATE_MONTHS), nq = addMonths(date, REINSTATE_NO_QUESTIONS_MONTHS);
    notice(r, { type: "lapsed", date: date, text: letterText("CC_LAPSED", { grace_ends: date, reinstate_by: by, amount: owed, no_questions_by: nq }) });
  }

  // The end of the grace period: lapse, or hold for the Customer care lead if a sign of difficulty is open.
  function graceEnd(r, pay, events) {
    var a = r.arrears, missing = lapseMissing(a, a.grace_ends);
    if (missing.length) { a.grace_ends = O.addDays(a.grace_ends, GRACE_DAYS); a.held = missing; events.push({ date: a.grace_ends, type: "held", missing: missing }); return "held"; }
    if (a.flags.length) { a.awaiting = "lapse_flagged_customer"; events.push({ date: a.grace_ends, type: "held_for_care_lead" }); return "awaiting"; }
    lapseNow(r, pay, a.grace_ends);
    events.push({ date: a.grace_ends, type: "lapsed" });
    return "lapsed";
  }

  // Collections from the next due date up to toDate. plan: { miss_next, stop_paying, fail_reason } where fail_reason
  // is the Bacs code the visitor picks for a missed payment ("0" by default). Returns the events, in order.
  function runTo(r, toDate, plan) {
    plan = plan || {};
    var reason = REASON_CODES[plan.fail_reason] ? plan.fail_reason : "0";
    var pay = payments(r), events = [], due = nextDue(r), first = true;
    pay = { paid_count: pay.paid_count, paid_gbp: pay.paid_gbp, missed_in_row: pay.missed_in_row, demo_date: pay.demo_date,
      history: pay.history.slice(), mandate: pay.mandate };
    var plan14 = r.instalments || null;
    while (r.status === "in_force" && due <= toDate && due < r.end_date) {
      var a = r.arrears;
      if (arrearsOpen(r) && a.awaiting) break;  // nothing moves until a person decides
      if (arrearsOpen(r) && a.grace_ends <= due && a.owed > 0 && graceEnd(r, pay, events) !== "held") break;
      if (r.holiday && r.holiday.months_left > 0) {
        r.holiday.months_left--;
        pay.history.push({ date: due, amount: 0, paid: null, holiday: true });
        events.push({ date: due, type: "holiday" });
        due = nextMonth(due, r.direct_debit.payment_day);
        continue;
      }
      var amount = round2(r.monthly_premium + (plan14 && plan14.left > 0 ? (plan14.left === 1 ? plan14.owed : plan14.amount) : 0));
      if (plan14 && plan14.left > 0) {
        plan14.owed = round2(plan14.owed - (plan14.left === 1 ? plan14.owed : plan14.amount)); plan14.left--;
      }
      var code = MANDATE_CODE[pay.mandate] || ((plan.stop_paying || (plan.miss_next && first)) ? reason : null);
      first = false;
      if (!code) {
        pay.paid_count++; pay.paid_gbp = round2(pay.paid_gbp + amount); pay.missed_in_row = 0;
        pay.history.push({ date: due, amount: amount, paid: true });
        events.push({ date: due, type: "collected", amount: amount });
        if (arrearsOpen(r) && r.arrears.owed > 0) {  // paying again: what's still owed comes with the next premium
          applySupport(r, pay, { option: "spread_arrears", deferred_gbp: r.arrears.owed, repay_months: 1, instalment_gbp: r.arrears.owed,
            text: "your premiums carry on as now; the £" + money(r.arrears.owed) + " owed is collected with your next premium" }, due);
          plan14 = r.instalments;
        }
      } else {
        pay.missed_in_row++;
        if (MANDATE_AFTER[code]) pay.mandate = MANDATE_AFTER[code];
        pay.history.push({ date: due, amount: amount, paid: false, code: code, reason: REASON_CODES[code] });
        if (arrearsOpen(r)) { r.arrears.owed = round2(r.arrears.owed + amount); events.push({ date: due, type: "missed", amount: amount, code: code }); }
        else openArrears(r, pay, due, code, amount, plan, events);
        if (r.arrears && r.arrears.route === "claims") { due = nextMonth(due, r.direct_debit.payment_day); break; }
      }
      due = nextMonth(due, r.direct_debit.payment_day);
    }
    if (r.status === "in_force" && arrearsOpen(r) && !r.arrears.awaiting && r.arrears.owed > 0 && r.arrears.grace_ends <= toDate) {
      while (r.status === "in_force" && arrearsOpen(r) && !r.arrears.awaiting && r.arrears.grace_ends <= toDate) {
        if (graceEnd(r, pay, events) !== "held") break;
      }
    }
    if (r.status === "in_force" && toDate >= r.end_date) {
      close(r, "expired", r.end_date, { premiums_paid_gbp: pay.paid_gbp, refund_gbp: 0 });
      notice(r, { type: "expired", date: r.end_date });
      events.push({ date: r.end_date, type: "expired" });
    }
    if (r.status === "in_force") r.direct_debit.next_collection = due;
    if (plan14 && r.status === "in_force") r.instalments = plan14.left > 0 ? plan14 : null;
    pay.demo_date = toDate;
    r.payments = pay;
    return events;
  }

  // ---- section 14: support ---------------------------------------------------------------------------------------------
  var SUPPORT = { payment_holiday: "Pause my payments", new_mandate: "Set up a new Direct Debit",
    spread_arrears: "Collect what I owe with my next payments" };

  // What the rules agree. { granted: true | "pending", terms } or { error }.
  function supportTerms(r, option, months, today) {
    if (r.status !== "in_force" || !arrearsOpen(r)) return { error: "There's nothing owed on this policy." };
    var a = r.arrears, pay = payments(r), date = policyDate(r, today);
    if (a.awaiting || a.pending) return { error: "A member of our team is already looking at this." };
    var owed = round2(a.owed + (r.instalments ? r.instalments.owed : 0)), terms = { option: option };
    if (option === "payment_holiday") {
      months = Number(months);
      if (!(months >= 1 && months <= 6 && Math.round(months) === months)) return { error: "Choose a holiday of 1 to 6 months." };
      var deferred = round2(owed + r.monthly_premium * months);
      Object.assign(terms, { months: months, deferred_gbp: deferred, repay_months: HOLIDAY_REPAY_MONTHS,
        instalment_gbp: round2(deferred / HOLIDAY_REPAY_MONTHS),
        text: "a payment holiday of " + months + " month" + (months > 1 ? "s" : "") + "; the £" + money(deferred) + " missed is spread over the following " + HOLIDAY_REPAY_MONTHS + " months" });
      var second = r.last_holiday_start && monthsBetween(r.last_holiday_start, date) < HOLIDAY_GAP_MONTHS;
      if (months > MAX_HOLIDAY_MONTHS || second) {
        terms.exception = months > MAX_HOLIDAY_MONTHS ? "HOLIDAY_OVER_3_MONTHS" : "SECOND_HOLIDAY_WITHIN_12_MONTHS";
        return { granted: "pending", terms: terms };
      }
      return { granted: true, terms: terms };
    }
    if (option === "new_mandate" && pay.mandate === "active") return { error: "Your Direct Debit is already set up." };
    if (option !== "new_mandate" && option !== "spread_arrears") return { error: "Choose one of the options shown." };
    var spread = owed > 2 * r.monthly_premium ? 12 : 1;
    Object.assign(terms, { deferred_gbp: owed, repay_months: spread, instalment_gbp: round2(owed / spread),
      text: (option === "new_mandate" ? "a new Direct Debit" : "your premiums carry on as now") + "; the £" + money(owed) + " owed is collected over " + spread + " month" + (spread > 1 ? "s" : "") });
    return { granted: true, terms: terms };
  }

  function applySupport(r, pay, terms, date) {
    var a = r.arrears;
    a.owed = 0; a.status = "closed"; a.outcome = "arrangement"; a.arrangement = terms; a.pending = null;
    r.instalments = terms.deferred_gbp ? { left: terms.repay_months, amount: terms.instalment_gbp, owed: terms.deferred_gbp } : null;
    if (terms.option === "payment_holiday") { r.holiday = { months_left: terms.months }; r.last_holiday_start = date; }
    if (terms.option === "new_mandate") (pay || (r.payments = payments(r))).mandate = "active";
    notice(r, { type: "support_agreed", date: date, text: letterText("CC_SUPPORT_AGREED", { terms: terms.text }) });
  }

  // The customer asks for support. Returns the result; the record is changed when the rules agree.
  function askSupport(r, option, months, today) {
    var t = supportTerms(r, option, months, today);
    if (t.error) return t;
    var date = policyDate(r, today);
    if (t.granted === true) { r.payments = payments(r); applySupport(r, r.payments, t.terms, date); }
    else { r.arrears.pending = t.terms; notice(r, { type: "support_referred", date: date, text: LETTERS.CC_SUPPORT_REFERRED }); }
    return t;
  }

  // A person decides: the Credit control manager on support beyond the rules; the Customer care lead on a lapse.
  function decideException(r, approve, today) {
    var a = r.arrears, t = a && a.pending;
    if (!t) return;
    var date = policyDate(r, today);
    r.payments = payments(r);
    if (approve) { applySupport(r, r.payments, t, date); return; }
    // Not agreed: the published support instead (a holiday of up to 3 months). The agent never refuses.
    var months = Math.min(t.months || MAX_HOLIDAY_MONTHS, MAX_HOLIDAY_MONTHS);
    a.pending = null;
    var fallback = supportTerms(r, "payment_holiday", months, today).terms;
    if (fallback) applySupport(r, r.payments, fallback, date);
  }
  function decideLapse(r, approve, signedBy, today) {
    var a = r.arrears;
    if (!a || a.awaiting !== "lapse_flagged_customer") return;
    a.awaiting = null;
    r.payments = payments(r);
    if (approve) lapseNow(r, r.payments, a.grace_ends, signedBy);
    else { a.grace_ends = O.addDays(policyDate(r, today), GRACE_DAYS); a.kept_open_by = signedBy; }
  }

  // A sign of difficulty from any message the customer sends while they owe premiums (never removed by a model).
  function addFlags(r, cues) {
    if (!arrearsOpen(r) || !cues || !cues.length) return false;
    var before = r.arrears.flags.length;
    cues.forEach(function (c) { if (r.arrears.flags.indexOf(c) < 0) r.arrears.flags.push(c); });
    return r.arrears.flags.length > before;
  }

  // ---- section 14: restarting a lapsed policy --------------------------------------------------------------------------
  function reinstatePreview(r, today) {
    if (r.status !== "lapsed" || !r.lapse || r.lapse.status !== "lapsed") return { error: "Only a policy that ended because premiums weren't paid can be restarted." };
    var date = policyDate(r, today), months = Math.max(0, monthsBetween(r.lapse.on, date));
    if (months >= REINSTATE_MONTHS) return { decision: "too_late", months: months };
    var owed = round2(r.lapse.owed_gbp + r.lapse.premium * months);
    return { decision: months < REINSTATE_NO_QUESTIONS_MONTHS ? "reinstate" : "needs_declaration", months: months, owed_gbp: owed, date: date };
  }
  // healthUnchanged: the short declaration from 3 months (true / false). A change goes to an underwriter.
  function reinstate(r, today, healthUnchanged) {
    var p = reinstatePreview(r, today);
    if (p.error || p.decision === "too_late") return p;
    if (p.decision === "needs_declaration") {
      if (healthUnchanged !== true && healthUnchanged !== false) return Object.assign(p, { error: "Please answer the health question." });
      if (!healthUnchanged) { r.lapse.status = "referred"; return Object.assign(p, { decision: "refer_underwriter" }); }
    }
    var pay = payments(r);
    pay.paid_count++; pay.paid_gbp = round2(pay.paid_gbp + p.owed_gbp); pay.missed_in_row = 0; pay.mandate = "active";
    pay.history.push({ date: p.date, amount: p.owed_gbp, paid: true, reinstatement: true });
    r.payments = pay;
    r.status = "in_force";
    r.lapse.status = "reinstated"; r.lapse.reinstated_on = p.date;
    r.closure = null;
    r.direct_debit.next_collection = nextMonth(p.date, r.direct_debit.payment_day);
    notice(r, { type: "reinstated", date: p.date, text: LETTERS.CC_REINSTATED });
    return Object.assign(p, { decision: "reinstate" });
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
    lapsed: "Ended because premiums weren't paid, after reminders and an offer of help", expired: "Ended at the end of the term" };

  return { VERSION: VERSION, REASONS: REASONS, REASON_CODES: REASON_CODES, PLAIN: PLAIN, LETTERS: LETTERS, SUPPORT: SUPPORT,
    RULES: { GRACE_DAYS: GRACE_DAYS, CONTACT_DAYS: CONTACT_DAYS, REPRESENT_AFTER_DAYS: REPRESENT_AFTER_DAYS, MAX_HOLIDAY_MONTHS: MAX_HOLIDAY_MONTHS,
      HOLIDAY_REPAY_MONTHS: HOLIDAY_REPAY_MONTHS, HOLIDAY_GAP_MONTHS: HOLIDAY_GAP_MONTHS, REINSTATE_MONTHS: REINSTATE_MONTHS,
      REINSTATE_NO_QUESTIONS_MONTHS: REINSTATE_NO_QUESTIONS_MONTHS },
    payments: payments, nextDue: nextDue, policyDate: policyDate, arrearsOpen: arrearsOpen, lapseMissing: lapseMissing, runTo: runTo,
    supportTerms: supportTerms, askSupport: askSupport, decideException: decideException, decideLapse: decideLapse, addFlags: addFlags,
    reinstatePreview: reinstatePreview, reinstate: reinstate, letterText: letterText,
    cancelProblem: cancelProblem, cancelPreview: cancelPreview, cancel: cancel, demoTarget: demoTarget };
});
