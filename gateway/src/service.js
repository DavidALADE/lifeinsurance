// Section 5: my account, servicing and complaints.
//
// Every account call carries the policy number and passcode. Changes go through site/js/servicing.js only, so
// nothing said in a chat can change a policy. Messages are triaged by AI (staff model, then an independent checker)
// with the engine's rules as the fallback and the floor (site/js/customer-service.js). People are in the loop where
// we choose to keep them: a possibly vulnerable customer goes to the Customer care lead the same day, and a final
// response that rejects a complaint is signed by a Complaints handler. In this demonstration a labelled simulated
// reviewer acts, or the visitor plays the reviewer.

import { publicId } from "./book.js";
import CS from "../../site/js/customer-service.js";
import CL from "../../site/js/closure.js";
import SV from "../../site/js/servicing.js";
import D from "../../site/js/documents.js";
import RB from "../../site/data/rating-basis.json" with { type: "json" };
import { LIMITS } from "./config.js";
import { hashPasscode, randomHex, sameHash, validPolicyNumber } from "./crypto.js";
import { realDataReason } from "./guard.js";
import * as store from "./store.js";
import { recordClosure, reinstated } from "./closure.js";

export const TIMING = { simulatedSignOffSeconds: 45 };

// Opens a policy with its number and passcode, counting failures. Returns { row, record } or [status, body].
export async function authenticate(db, now, body) {
  const { policy_number: number, passcode } = body || {};
  const refuse = [401, { error: "That policy number and passcode don't match." }];
  if (!validPolicyNumber(number) || typeof passcode !== "string") return refuse;
  const day = store.today(now);
  const attempts = await db.prepare("SELECT failures FROM sign_in_attempts WHERE policy_number = ? AND day = ?").bind(number, day).first();
  if (attempts && attempts.failures >= LIMITS.signInFailuresPerDay) return [429, { error: "Too many attempts today. Please try again tomorrow." }];
  const row = await db.prepare("SELECT * FROM policies WHERE policy_number = ?").bind(number).first();
  if (!row || row.expires < now.toISOString() || !sameHash(await hashPasscode(passcode, row.salt), row.passcode_hash)) {
    await db.prepare(`INSERT INTO sign_in_attempts (policy_number, day, failures) VALUES (?, ?, 1)
      ON CONFLICT (policy_number, day) DO UPDATE SET failures = failures + 1`).bind(number, day).run();
    return refuse;
  }
  return { row, record: JSON.parse(row.record) };
}

const saveRecord = (db, number, record) =>
  db.prepare("UPDATE policies SET record = ? WHERE policy_number = ?").bind(JSON.stringify(record), number).run();

// ---- changes ------------------------------------------------------------------------------------------------------

export async function change(db, now, body) {
  const auth = await authenticate(db, now, body);
  if (Array.isArray(auth)) return auth;
  const today = store.today(now), c = body.change;
  const problem = SV.changeProblem(auth.record, c, RB, today);
  if (problem) return [400, { error: problem }];
  const realData = realDataReason(c);
  if (realData) return [400, { error: `Please use made-up details only: this ${realData}.` }];
  // A cover change must be confirmed at the premium the customer was shown.
  const preview = SV.preview(auth.record, c, RB);
  if (preview.monthly_premium !== undefined && body.expected_monthly !== preview.monthly_premium) {
    return [409, { error: "Please confirm the new premium.", preview }];
  }
  const record = SV.applyChange(auth.record, c, RB, today);
  const h = record.history[record.history.length - 1];
  const figures = c.type === "reduce_cover" || c.type === "shorten_term" || c.type === "payment_day";
  await saveRecord(db, auth.row.policy_number, record);
  await db.prepare(`INSERT INTO policy_changes (id, at, policy_number, type, before, after, servicing_version) VALUES (?, ?, ?, ?, ?, ?, ?)`)
    .bind(`C-${randomHex(8)}`, now.toISOString(), auth.row.policy_number, c.type, figures ? JSON.stringify(h.before) : null,
      figures ? JSON.stringify(h.after) : null, SV.VERSION).run();
  return [200, { record }];
}

// ---- messages and complaints ----------------------------------------------------------------------------------------

// What the agent may know about the account: facts from the records, never the customer's own words.
function factsFor(record, today) {
  const days = (a, b) => Math.round((Date.parse(b) - Date.parse(a)) / 86400000);
  return { policy_status: record.status, monthly_premium: record.monthly_premium, sum_assured: record.sum_assured,
    start_date: record.start_date, cancellation_window_ends: record.cancellation_window_ends,
    within_cancellation_window: today <= record.cancellation_window_ends, days_since_start: days(record.start_date, today),
    duplicate_collection: false, days_to_first_response: 0, claim_days_open: 0 };
}

const KIND_OPENING = "Thank you for letting us know. We're here to help.";

const SAY = {
  vulnerable_customer: "I've also asked a member of our customer care team to look at your message today.",
  complaint_rejection: (by) => `We'll send you our final response in writing by ${D.longDate(by)}.`,
};

function say(record, from, text, now, extra = {}) {
  record.messages = (record.messages || []).concat([{ at: now.toISOString(), from, text, ...extra }]);
}

export async function message(env, now, body, decideTask) {
  const db = env.DB;
  const auth = await authenticate(db, now, body);
  if (Array.isArray(auth)) return auth;
  const text = typeof body.message === "string" ? body.message.trim() : "";
  if (!text) return [400, { error: "Write a message." }];
  if (text.length > 1000) return [400, { error: "Please keep your message under 1,000 characters." }];
  const realData = realDataReason(text);
  if (realData) return [400, { error: `Please use made-up details only: this ${realData}.` }];
  const number = auth.row.policy_number, day = store.today(now);
  const count = await db.prepare("SELECT COUNT(*) AS n, SUM(source = 'ai') AS ai FROM contacts WHERE policy_number = ? AND day = ?")
    .bind(number, day).first();
  if (count.n >= LIMITS.messagesPerPolicyPerDay) return [429, { error: "We've had a lot of messages from you today. Please try again tomorrow." }];

  const facts = factsFor(auth.record, day);
  let checked = false;
  const useCall = async () => {
    if (checked) return null;
    checked = true;
    return (count.ai || 0) >= LIMITS.aiMessagesPerPolicyPerDay ? "daily live AI messages for this policy used" : null;
  };
  const d = await decideTask(env, now, "triage_contact", { message: text, facts }, { useCall });
  if (d.error) return [d.status, { error: d.error }];
  const ruleOut = CS.rules(text, facts);
  const { out, reasons } = CS.combine(d.output, ruleOut);
  if (d.output.reply_replaced) reasons.push("AI_REPLY_REPLACED");
  // Asking for more cover: the published answer (a new application), never "Make a change", which can only reduce it.
  const moreCover = out.intent !== "complaint" && !out.vulnerable && CS.asksForMoreCover(text);
  if (moreCover) reasons.push("MORE_COVER_NEEDS_NEW_APPLICATION");
  // Section 14: a sign of difficulty from a customer who owes premiums reaches credit control (added, never removed).
  if (out.vulnerable && CL.addFlags(auth.record, out.vulnerability_cues)) reasons.push("ARREARS_CASE_FLAGGED");
  const gate = CS.gateFor(out);
  const id = `S-${randomHex(8)}`;
  const respondBy = out.intent === "complaint" ? CS.addDays(day, CS.COMPLAINT_DEADLINE_DAYS) : null;
  const record = auth.record;
  let complaintId = null;
  if (out.intent === "complaint") {
    complaintId = `CP-${randomHex(4)}`;
    record.complaints = (record.complaints || []).concat([{ id: complaintId, contact_id: id, opened: day, respond_by: respondBy,
      category: out.complaint_category, status: out.uphold && !out.vulnerable ? "closed" : "open",
      final_response: out.uphold && !out.vulnerable ? { date: day, upheld: true, signed_by: "Complaints team", note: "" } : null }]);
  }
  say(record, "customer", text, now, { contact_id: id });
  // A message showing signs of vulnerability opens kindly, whatever its intent.
  const lines = [out.vulnerable && out.intent === "question" ? KIND_OPENING : moreCover ? CS.MORE_COVER_REPLY : out.reply];
  if (CS.NEXT_STEP[out.intent] && !moreCover) lines.push(CS.NEXT_STEP[out.intent]);
  if (gate === "vulnerable_customer") lines.push(SAY.vulnerable_customer);
  if (out.intent === "complaint" && !out.uphold) lines.push(SAY.complaint_rejection(respondBy));
  say(record, "larkfield", lines.join(" "), now, { contact_id: id });
  await saveRecord(db, number, record);
  await db.prepare(`INSERT INTO contacts (id, at, day, policy_number, decision_id, source, intent, vulnerable, vulnerability_cues,
      complaint_category, uphold, reasons, gate, stage, complaint_id, respond_by, outcome) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(id, now.toISOString(), day, number, d.decision_id, d.source, out.intent, out.vulnerable ? 1 : 0, JSON.stringify(out.vulnerability_cues),
      out.complaint_category, out.uphold ? 1 : 0, JSON.stringify(reasons), gate, gate ? "awaiting_sign_off" : "done", complaintId, respondBy,
      out.intent === "complaint" && out.uphold && !gate ? "complaint_upheld" : null).run();
  return [200, conversation(record)];
}

// The customer's view: messages, complaints and documents' source record.
function conversation(record) {
  return { messages: record.messages || [], complaints: record.complaints || [], record };
}

// What the Customer care lead says. Practical help, never a decision about the policy.
function careMessage(cues, record) {
  if (record && record.status !== "in_force" && cues.includes("financial")) {
    return "Hello, I'm from Larkfield's customer care team. I saw you cancelled your policy because of the cost, and I'm sorry money is tight at the moment. " +
      "MoneyHelper (moneyhelper.org.uk) offers free, impartial help with money worries. If you'd like cover again later, a smaller amount or a shorter term costs less, and you're welcome to apply at any time. You can reply here whenever you like.";
  }
  const parts = ["Hello, I'm from Larkfield's customer care team. I've read your message and I'm sorry things are difficult at the moment."];
  if (cues.includes("financial")) parts.push("If paying your premium is hard, you can lower it by reducing your cover or shortening your term under \"Make a change\". MoneyHelper (moneyhelper.org.uk) offers free, impartial help with money worries.");
  if (cues.includes("bereavement")) parts.push("If you need to make a claim for someone who has died, we'll take you through it one step at a time and won't ask for anything we don't need.");
  if (cues.includes("health")) parts.push("Your cover isn't affected by a new diagnosis, and you don't need to tell us about it.");
  if (cues.includes("capability")) parts.push("We can explain anything in your documents in plain words, and someone you trust can contact us with you.");
  parts.push("You can reply here at any time.");
  return parts.join(" ");
}

// Apply a sign-off (simulated or the visitor's) to a contact. agree = with the agent's proposal.
function signOff(record, contact, agree, signer, signerType, note, now) {
  const day = store.today(now);
  const patch = { stage: "done", signed_by: signer, signer_type: signerType, signed_at: now.toISOString(), sign_off_note: note };
  const complaint = (record.complaints || []).find((c) => c.contact_id === contact.id);
  if (contact.gate === "vulnerable_customer") {
    say(record, "care_lead", careMessage(JSON.parse(contact.vulnerability_cues), record), now, { contact_id: contact.id, signed_by: signer });
    patch.outcome = "support_offered";
    if (complaint && contact.uphold === 1) {
      Object.assign(complaint, { status: "closed", final_response: { date: day, upheld: true, signed_by: signer, note: "" } });
      patch.outcome = "complaint_upheld";
    } else if (complaint) {
      // Support agreed; the rejection itself still needs a Complaints handler (as in the engine).
      return { ...patch, gate: "complaint_rejection", stage: "awaiting_sign_off", signed_by: null, signer_type: null, signed_at: null };
    }
    return patch;
  }
  // Section 14: credit control's people in the loop.
  if (contact.gate === "lapse_flagged_customer") {
    CL.decideLapse(record, agree, signer, day);
    say(record, "care_lead", agree
      ? "Hello, I'm from Larkfield's customer care team. I've looked at your account and everything we tried. I'm sorry: your cover has now ended because premiums weren't paid. You can restart it within 6 months by paying what's owed. MoneyHelper (moneyhelper.org.uk) offers free, impartial help with money worries."
      : "Hello, I'm from Larkfield's customer care team. I've kept your cover going for another 30 days while we work out what would help. Please reply here, or choose an option under \"Your policy\".", now, { contact_id: contact.id, signed_by: signer });
    return { ...patch, outcome: agree ? "lapsed" : "kept_open" };
  }
  if (contact.gate === "credit_control_exception") {
    CL.decideException(record, agree, day);
    say(record, "larkfield", agree ? "Our credit control team has agreed the support you asked for. Your letters are under \"Your policy\"."
      : "Our credit control team couldn't agree that, so we've given you the longest payment holiday our rules allow (3 months). Your letters are under \"Your policy\".", now, { contact_id: contact.id, signed_by: signer });
    return { ...patch, outcome: agree ? "support_agreed" : "published_support_instead" };
  }
  if (contact.gate === "health_based_adverse_decision") {
    if (agree) {
      record.lapse.status = "refused";
      say(record, "larkfield", "Our underwriter has looked at your answer. Because your health has changed, we can't restart this policy as it was. You're welcome to apply again from Get a quote, and we'll look at your application in full.", now, { contact_id: contact.id, signed_by: signer });
    } else {
      record.lapse.status = "lapsed";
      CL.reinstate(record, day, true);
      say(record, "larkfield", "Our underwriter has agreed to restart your cover. Your letters are under \"Your policy\".", now, { contact_id: contact.id, signed_by: signer });
    }
    return { ...patch, outcome: agree ? "restart_refused" : "reinstated" };
  }
  // complaint_rejection: agreeing confirms the rejection; overruling upholds the complaint.
  const upheld = !agree;
  Object.assign(complaint, { status: "closed", final_response: { date: day, upheld, signed_by: signer, note: note || "" } });
  say(record, "complaints_handler", `Our final response to your complaint ${complaint.id} is ready in your documents. We have ${upheld ? "upheld" : "not upheld"} your complaint.`, now,
    { contact_id: contact.id, signed_by: signer });
  return { ...patch, outcome: upheld ? "complaint_upheld" : "complaint_rejected" };
}

async function saveContact(db, id, fromStage, patch) {
  const keys = Object.keys(patch);
  const r = await db.prepare(`UPDATE contacts SET ${keys.map((k) => `${k} = ?`).join(", ")} WHERE id = ? AND stage = ? AND gate IS ?`)
    .bind(...keys.map((k) => patch[k]), id, fromStage.stage, fromStage.gate).run();
  return r.meta.changes === 1;
}

// Move waiting contacts on: the labelled simulated reviewer acts 45 seconds after the contact (or after the last step).
async function advance(db, now, number, record) {
  const { results } = await db.prepare("SELECT * FROM contacts WHERE policy_number = ? AND stage = 'awaiting_sign_off' ORDER BY at")
    .bind(number).all();
  let changed = false;
  for (const c of results || []) {
    const since = c.signed_at || c.at;
    if ((now.getTime() - Date.parse(since)) / 1000 < TIMING.simulatedSignOffSeconds) continue;
    const role = CS.SIGNERS[c.gate];
    const patch = signOff(record, c, true, `${role} (simulated)`, "simulated_human",
      "Simulated reviewer: agrees with the agent, as in the engine's simulated_humans()", now);
    // A support step that opens the complaint rejection restarts its clock from now.
    if (patch.stage === "awaiting_sign_off") patch.signed_at = now.toISOString();
    if (await saveContact(db, c.id, c, patch)) {
      changed = true;
      if (patch.outcome === "lapsed") await recordClosure(db, now, record, "lapsed", record.closure.date, { reason: "credit_control" });
      if (patch.outcome === "reinstated") await reinstated(db, number);
    }
  }
  if (changed) await saveRecord(db, number, record);
  return changed;
}

export async function open(db, now, body) {
  const auth = await authenticate(db, now, body);
  if (Array.isArray(auth)) return auth;
  await advance(db, now, auth.row.policy_number, auth.record);
  const waiting = await db.prepare("SELECT id, gate FROM contacts WHERE policy_number = ? AND stage = 'awaiting_sign_off'")
    .bind(auth.row.policy_number).all();
  return [200, { policy_number: auth.row.policy_number, record: auth.record, expires: auth.row.expires,
    ...conversation(auth.record), waiting: (waiting.results || []).map((w) => ({ id: w.id, gate: w.gate, role: CS.SIGNERS[w.gate] })) }];
}

// The visitor plays the reviewer for one of their own contacts.
export async function review(db, now, body) {
  const auth = await authenticate(db, now, body);
  if (Array.isArray(auth)) return auth;
  if (typeof body.agree !== "boolean") return [400, { error: "choose agree or overrule" }];
  const c = await db.prepare("SELECT * FROM contacts WHERE id = ? AND policy_number = ?").bind(body.contact_id, auth.row.policy_number).first();
  if (!c) return [404, { error: "not found" }];
  if (c.stage !== "awaiting_sign_off") return [409, { error: "This isn't waiting for a reviewer." }];
  const note = typeof body.note === "string" ? body.note.slice(0, 300) : "";
  const realData = realDataReason(note);
  if (realData) return [400, { error: `Please use made-up details only: this ${realData}.` }];
  const patch = signOff(auth.record, c, body.agree, `Visitor acting as ${CS.SIGNERS[c.gate]}`, "visitor",
    `${body.agree ? "Agreed with the agent" : "Overruled the agent"}${note ? `: ${note}` : ""}`, now);
  if (patch.stage === "awaiting_sign_off") patch.signed_at = now.toISOString();
  if (!(await saveContact(db, c.id, c, patch))) return [409, { error: "Someone has already signed this." }];
  await saveRecord(db, auth.row.policy_number, auth.record);
  if (patch.outcome === "lapsed") await recordClosure(db, now, auth.record, "lapsed", auth.record.closure.date, { reason: "credit_control" });
  if (patch.outcome === "reinstated") await reinstated(db, auth.row.policy_number);
  return open(db, now, body);
}

// The professional's view of one contact: classification, flags, deadlines and sign-off. No message text.
export async function record(db, id) {
  const c = await db.prepare("SELECT * FROM contacts WHERE id = ?").bind(id).first();
  if (!c) return [404, { error: "not found" }];
  const { policy_number, ...rest } = c;
  return [200, { ...rest, public_policy_id: await publicId(db, policy_number), vulnerable: c.vulnerable === 1, uphold: c.uphold === 1, vulnerability_cues: JSON.parse(c.vulnerability_cues),
    reasons: JSON.parse(c.reasons), sign_off_role: c.gate ? CS.SIGNERS[c.gate] : null }];
}
