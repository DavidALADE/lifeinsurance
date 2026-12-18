// Section 6: claims.
//
// Someone acting for a policyholder who has died (an executor or a family member) makes a claim. The decision
// follows the engine's Claims agent through site/js/claims.js: never a model, so nothing anyone writes can talk the
// company into or out of paying. Every claim is recorded before anything else happens and checked against the
// policy: the deceased's name and date of birth must match it, and there can be only one claim on a policy.
//
// Evidence: a (simulated) death certificate always; the (simulated) GP record when the policy was under two years
// old at the date of death. In this demonstration the visitor chooses what the GP record shows, so every outcome can
// be tried. The rules never presume a deliberate misrepresentation: the insurer has to show it (CIDRA s.5(4)), so
// only the Claims manager can find it, on a claim the rules flagged, with a note giving the reasons.
// People are in the loop where we choose to keep them: a Claims manager signs every decline, every reduced
// payment and every claim above £250,000. A labelled simulated Claims manager signs after 45 seconds, or the visitor
// plays the Claims manager.

import { publicId } from "./book.js";
import C from "../../site/js/claims.js";
import D from "../../site/js/documents.js";
import O from "../../site/js/onboarding.js";
import RB from "../../site/data/rating-basis.json" with { type: "json" };
import { LIMITS } from "./config.js";
import { hashPasscode, luhn, randomHex, sameHash, validPolicyNumber } from "./crypto.js";
import { realDataReason } from "./guard.js";
import * as store from "./store.js";
import { recordClosure } from "./closure.js";

export const TIMING = { gpRecordSeconds: 20, simulatedSignOffSeconds: 45 };
const ROLE = "Claims manager";
const CODES = ["ASTHMA", "HYPERTENSION", "T2_DIABETES", "DEPRESSION", "CANCER_HISTORY", "HEART_ATTACK", "OTHER"];
const RELATIONSHIPS = ["executor", "spouse_partner", "child", "parent", "sibling", "other"];
const SCENARIOS = ["matches", "careless", "deliberate"];
const MAX_FAILURES = 10;

// Claim references look like policy numbers: CL- then 8 digits, the last a check digit.
function claimReference() {
  const digits = [...crypto.getRandomValues(new Uint8Array(7))].map((b) => b % 10);
  return `CL-${digits.join("")}${luhn(digits)}`;
}
export function validClaimReference(s) {
  const m = /^CL-(\d{8})$/.exec(s || "");
  if (!m) return false;
  const d = m[1].split("").map(Number);
  return luhn(d.slice(0, 7)) === d[7];
}

const isText = (v, min, max) => typeof v === "string" && v.trim().length >= min && v.trim().length <= max;
const same = (a, b) => String(a || "").trim().toLowerCase() === String(b || "").trim().toLowerCase();

function problemOf(body) {
  if (!body || typeof body !== "object") return "send JSON";
  if (!validPolicyNumber(body.policy_number)) return "Please check the policy number. It looks like LL-12345678.";
  const d = body.deceased || {};
  if (!isText(d.first_name, 1, 60) || !isText(d.last_name, 1, 60)) return "Please give the name of the person who has died, as it is on the policy.";
  if (!O.validDate(d.date_of_birth)) return "Please give their date of birth.";
  const c = body.claimant || {};
  if (!isText(c.name, 2, 80)) return "Please tell us your name.";
  if (!RELATIONSHIPS.includes(c.relationship)) return "Please tell us how you're connected to them.";
  if (!isText(c.email, 3, 120) || !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(c.email.trim())) return "Please give an email address (a made-up one is fine).";
  if (!O.validDate(body.date_of_death)) return "Please give the date of death.";
  if (body.death_certificate !== true) return "Please attach the (simulated) death certificate.";
  if (typeof body.passcode !== "string" || body.passcode.length < LIMITS.passcodeMinLength || body.passcode.length > 64) {
    return `Choose a passcode of at least ${LIMITS.passcodeMinLength} characters to follow your claim.`;
  }
  const gp = body.gp_record || { scenario: "matches" };
  if (!SCENARIOS.includes(gp.scenario)) return "Choose what the simulated GP record shows.";
  if (gp.scenario !== "matches") {
    const x = gp.condition || {};
    if (!CODES.includes(x.code)) return "Choose the condition the simulated GP record shows.";
    if (!Number.isInteger(x.years_since_diagnosis) || x.years_since_diagnosis < 0 || x.years_since_diagnosis > 80) return "Say how many years before the application it was diagnosed.";
    if (typeof x.controlled !== "boolean") return "Say whether it was under control.";
  }
  return null;
}

async function failed(db, key, day) {
  await db.prepare(`INSERT INTO claim_attempts (key, day, failures) VALUES (?, ?, 1)
    ON CONFLICT (key, day) DO UPDATE SET failures = failures + 1`).bind(key, day).run();
}
async function tooMany(db, key, day) {
  const r = await db.prepare("SELECT failures FROM claim_attempts WHERE key = ? AND day = ?").bind(key, day).first();
  return r && r.failures >= MAX_FAILURES;
}

const addDays = (date, n) => new Date(Date.parse(date) + n * 86400000).toISOString().slice(0, 10);

// ---- making a claim -------------------------------------------------------------------------------------------------

export async function submit(db, now, body) {
  const problem = problemOf(body);
  if (problem) return [400, { error: problem }];
  const realData = realDataReason({ deceased: body.deceased, claimant: body.claimant });
  if (realData) return [400, { error: `Please use made-up details only: this ${realData}.` }];
  const day = store.today(now), number = body.policy_number;
  if (await tooMany(db, number, day)) return [429, { error: "Too many attempts today. Please try again tomorrow." }];

  const row = await db.prepare("SELECT * FROM policies WHERE policy_number = ?").bind(number).first();
  const record = row && row.expires >= now.toISOString() ? JSON.parse(row.record) : null;
  const d = body.deceased;
  if (!record || !record.holder || !same(record.holder.first_name, d.first_name) || !same(record.holder.last_name, d.last_name)
      || record.holder.date_of_birth !== d.date_of_birth) {
    await failed(db, number, day);
    return [404, { error: "We couldn't find a policy with those details. Please check the policy number, and the name and date of birth as they are on the policy." }];
  }
  const existing = await db.prepare("SELECT id FROM claims WHERE policy_number = ?").bind(number).first();
  if (existing) return [409, { error: "A claim has already been made on this policy. Whoever made it can follow it with the claim reference and passcode." }];

  const dod = body.date_of_death;
  if (dod < record.holder.date_of_birth) return [400, { error: "The date of death is before the date of birth." }];
  // A date after today is a labelled demonstration control, so visitors can see what happens later in a policy's life.
  if (dod > addDays(record.end_date, 366)) return [400, { error: "In this demonstration the date of death can be up to a year after the policy ends." }];

  const uw = await db.prepare("SELECT quote, answers, final FROM underwriting WHERE id = ?").bind(record.underwriting_id).first();
  // Only a policy onboarding issued can be claimed on (a stored record alone proves nothing about its cover).
  const issued = await db.prepare("SELECT 1 AS ok FROM onboarding WHERE policy_number = ? AND issued = 1").bind(number).first();
  if (!uw || !issued) return [409, { error: "We can't find the application for this policy." }];
  const quote = JSON.parse(uw.quote), declared = JSON.parse(uw.answers), uwFinal = JSON.parse(uw.final || "{}");
  const dd = record.direct_debit;
  // The policy's status on the date of death: a policy that lapsed or was cancelled later (not within the 30 days,
  // which cancels it from the start) was still in force when the person died.
  const c0 = record.closure;
  const statusAtDeath = c0 && (c0.type === "lapsed" || c0.type === "cancelled") && body.date_of_death < c0.date ? "in_force" : record.status;
  const policy = { start_date: record.start_date, end_date: record.end_date, status: statusAtDeath, sum_assured: record.sum_assured,
    term_years: record.term_years, age_next_birthday: record.age_next_birthday_at_start ?? quote.age_next_birthday,
    rating_multiplier: record.rating_multiplier ?? uwFinal.rating_multiplier ?? 1, smoker: record.smoker,
    premiums_paid_gbp: dod < dd.first_collection ? 0 : C.premiumsPaid(dd.first_collection, dd.payment_day, record.monthly_premium, dod),
    monthly_premium: record.monthly_premium };

  const covered = record.start_date <= dod && dod <= record.end_date;
  const needsGp = covered && C.needsGpRecord(record.start_date, dod);
  const gp = body.gp_record || { scenario: "matches" };
  const id = claimReference(), salt = randomHex(16);
  const c = body.claimant;
  const claim = { id, at: now.toISOString(), policy_number: number, passcode_hash: await hashPasscode(body.passcode, salt), salt,
    claimant: JSON.stringify({ name: c.name.trim(), relationship: c.relationship, email: c.email.trim() }), relationship: c.relationship,
    date_of_death: dod, evidence_needed: JSON.stringify(needsGp ? ["death_certificate", "gp_record"] : ["death_certificate"]),
    gp_scenario: needsGp ? gp.scenario : null,
    evidence: needsGp ? JSON.stringify(C.simulatedGpRecord(declared, gp.scenario, gp.condition)) : null,
    declared: JSON.stringify(declared.conditions.map((x) => x.code)), policy: JSON.stringify(policy),
    stage: needsGp ? "gp_record" : "assessing", stage_at: now.toISOString(), claims_version: C.VERSION };
  try {
    await db.prepare(`INSERT INTO claims (id, at, policy_number, passcode_hash, salt, claimant, relationship, date_of_death, evidence_needed,
        gp_scenario, evidence, declared, policy, stage, stage_at, claims_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
      .bind(claim.id, claim.at, claim.policy_number, claim.passcode_hash, claim.salt, claim.claimant, claim.relationship, claim.date_of_death,
        claim.evidence_needed, claim.gp_scenario, claim.evidence, claim.declared, claim.policy, claim.stage, claim.stage_at, claim.claims_version).run();
  } catch (e) {
    return [409, { error: "A claim has already been made on this policy. Whoever made it can follow it with the claim reference and passcode." }];
  }
  record.claim = { id, opened: day, date_of_death: dod, stage: claim.stage };
  await saveRecord(db, number, record);
  if (!needsGp) await assess(db, now, claim, record, declared);
  return view(db, now, id);
}

const saveRecord = (db, number, record) =>
  db.prepare("UPDATE policies SET record = ? WHERE policy_number = ?").bind(JSON.stringify(record), number).run();

async function policyRecord(db, number) {
  const row = await db.prepare("SELECT record FROM policies WHERE policy_number = ?").bind(number).first();
  return row ? JSON.parse(row.record) : null;
}

async function moveStage(db, claim, patch) {
  const keys = Object.keys(patch);
  const r = await db.prepare(`UPDATE claims SET ${keys.map((k) => `${k} = ?`).join(", ")} WHERE id = ? AND stage = ?`)
    .bind(...keys.map((k) => patch[k]), claim.id, claim.stage).run();
  return r.meta.changes === 1;
}

// The Claims agent's decision on the evidence, then either a sign-off or the decision itself.
async function assess(db, now, claim, record, declared) {
  const policy = JSON.parse(claim.policy);
  const evidence = claim.evidence ? JSON.parse(claim.evidence) : { conditions_on_record: [] };
  const proposal = C.decide(RB, policy, claim.date_of_death, declared, evidence);
  if (!claim.evidence && proposal.decision === "pay_full") proposal.reasons.splice(1, 1, "GP_RECORD_NOT_NEEDED_AFTER_TWO_YEARS");
  const explanation = C.explain(RB, policy, declared, evidence);
  const base = { proposal: JSON.stringify(proposal), explanation: JSON.stringify(explanation), gate: proposal.gate, stage_at: now.toISOString() };
  if (proposal.gate) {
    if (await moveStage(db, claim, { ...base, stage: "awaiting_sign_off" })) {
      record.claim = { ...record.claim, stage: "awaiting_sign_off" };
      await saveRecord(db, claim.policy_number, record);
    }
    return;
  }
  const outcome = { decision: proposal.decision, amount_gbp: proposal.amount_gbp, premium_refund_gbp: proposal.premium_refund_gbp };
  if (await moveStage(db, claim, { ...base, stage: "decided", final: JSON.stringify({ ...outcome, decided_on: store.today(now) }) })) {
    await settle(db, now, claim, record, proposal, explanation, outcome, null, false);
  }
}

const STATUS = { pay_full: "claim_paid", pay_proportionate: "claim_paid", avoid_refund_premiums: "avoided", avoid_keep_premiums: "avoided",
  decline_not_covered: "claim_declined" };

// The decision reaches the policy: its status, and what the letters say.
async function settle(db, now, claim, record, proposal, explanation, outcome, signedBy, overruled) {
  const policy = JSON.parse(claim.policy);
  // A policy that had already ended keeps the reason it ended.
  if (record.status === "in_force" || !record.closure) record.status = STATUS[outcome.decision];
  record.claim = { ...record.claim, stage: "decided", decision: outcome.decision, amount_gbp: outcome.amount_gbp,
    premium_refund_gbp: outcome.premium_refund_gbp, decided_on: store.today(now), signed_by: signedBy, overruled,
    reason: proposal.reasons[0] === "DEATH_WITHIN_TERM" ? null : proposal.reasons[0],
    undeclared_names: (explanation.undeclared || []).map((u) => C.CONDITION_NAMES[u.code]),
    charged_monthly: explanation.charged_monthly ?? null, correct_monthly: explanation.correct_monthly ?? null,
    percent: Math.round((100 * outcome.amount_gbp) / policy.sum_assured) };
  await saveRecord(db, claim.policy_number, record);
  if (!record.closure) await recordClosure(db, now, record, record.status, claim.date_of_death, { refund: outcome.premium_refund_gbp });
}

// A sign-off by the simulated Claims manager or the visitor. agree = with the Claims agent's proposal.
async function signOff(db, now, claim, agree, signer, signerType, note, finding = "") {
  const record = await policyRecord(db, claim.policy_number);
  const proposal = JSON.parse(claim.proposal), explanation = JSON.parse(claim.explanation);
  const policy = JSON.parse(claim.policy);
  const outcome = C.reviewOutcome(proposal, policy.sum_assured, agree, finding);
  const ok = await moveStage(db, claim, { stage: "decided", stage_at: now.toISOString(),
    final: JSON.stringify({ ...outcome, decided_on: store.today(now) }), signed_by: signer, signer_type: signerType,
    signed_at: now.toISOString(), sign_off_note: note });
  if (!ok) return false;
  if (record) await settle(db, now, claim, record, proposal, explanation, outcome, signer, !finding && !agree && outcome.decision !== proposal.decision);
  return true;
}

// Moves a claim on: the GP record arrives after 20 seconds; the simulated Claims manager signs 45 seconds later.
async function advance(db, now, id) {
  for (let i = 0; i < 3; i++) {
    const claim = await db.prepare("SELECT * FROM claims WHERE id = ?").bind(id).first();
    const waited = (now.getTime() - Date.parse(claim.stage_at)) / 1000;
    if (claim.stage === "gp_record" && waited >= TIMING.gpRecordSeconds) {
      const record = await policyRecord(db, claim.policy_number);
      const uw = record && await db.prepare("SELECT answers FROM underwriting WHERE id = ?").bind(record.underwriting_id).first();
      if (!uw) return;
      // The next stage's clock starts when the GP record arrived, not when someone next looked.
      const arrived = new Date(Date.parse(claim.stage_at) + TIMING.gpRecordSeconds * 1000);
      await assess(db, arrived, claim, record, JSON.parse(uw.answers));
      continue;
    }
    if (claim.stage === "awaiting_sign_off" && waited >= TIMING.simulatedSignOffSeconds) {
      await signOff(db, now, claim, true, `${ROLE} (simulated)`, "simulated_human",
        "Simulated reviewer: agrees with the Claims agent, as in the engine's simulated_humans()");
      continue;
    }
    return;
  }
}

const STEPS = {
  gp_record: "We've asked for the GP record. This usually takes a few weeks; here it takes about 20 seconds.",
  awaiting_sign_off: "A member of our claims team is reviewing the claim. In this demonstration a simulated claims manager reviews it within a minute, or you can review it yourself.",
};

// The claimant's view. No address, contact or bank details of the person who died.
async function view(db, now, id) {
  await advance(db, now, id);
  const claim = await db.prepare("SELECT * FROM claims WHERE id = ?").bind(id).first();
  const record = await policyRecord(db, claim.policy_number);
  if (!record) return [404, { error: "This claim's policy record has been deleted (demonstration records are kept for 90 days)." }];
  const letterRecord = { policy_number: claim.policy_number, holder: { first_name: record.holder.first_name, last_name: record.holder.last_name },
    start_date: record.start_date, end_date: record.end_date, trust: record.trust ? true : null, onboarding_version: record.onboarding_version,
    claim: record.claim };
  const final = claim.final ? JSON.parse(claim.final) : null;
  return [200, { claim_id: claim.id, policy_number: claim.policy_number, stage: claim.stage, opened: claim.at.slice(0, 10),
    date_of_death: claim.date_of_death, evidence_needed: JSON.parse(claim.evidence_needed), next: STEPS[claim.stage] || null,
    review_role: claim.stage === "awaiting_sign_off" ? ROLE : null,
    decision: final ? { ...final, plain: C.PLAIN[final.decision], signed_by: claim.signed_by } : null,
    record: letterRecord, documents: D.claimLetters(letterRecord).map((d) => ({ key: d.key, title: d.title })) }];
}

async function authenticate(db, now, body) {
  const refuse = [401, { error: "That claim reference and passcode don't match." }];
  const { claim_id: id, passcode } = body || {};
  if (!validClaimReference(id) || typeof passcode !== "string") return refuse;
  const day = store.today(now);
  if (await tooMany(db, id, day)) return [429, { error: "Too many attempts today. Please try again tomorrow." }];
  const claim = await db.prepare("SELECT * FROM claims WHERE id = ?").bind(id).first();
  if (!claim || !sameHash(await hashPasscode(passcode, claim.salt), claim.passcode_hash)) {
    await failed(db, id, day);
    return refuse;
  }
  return claim;
}

export async function open(db, now, body) {
  const claim = await authenticate(db, now, body);
  if (Array.isArray(claim)) return claim;
  return view(db, now, claim.id);
}

// What the Claims manager sees before signing: the evidence, the difference, the proposal. No names.
export async function reviewCase(db, now, body) {
  const claim = await authenticate(db, now, body);
  if (Array.isArray(claim)) return claim;
  await advance(db, now, claim.id);
  const [, rec] = await record(db, claim.id);
  return [200, rec];
}

export async function review(db, now, body) {
  const claim = await authenticate(db, now, body);
  if (Array.isArray(claim)) return claim;
  if (typeof body.agree !== "boolean") return [400, { error: "choose agree or overrule" }];
  if (claim.stage !== "awaiting_sign_off") return [409, { error: "This claim isn't waiting for a claims manager." }];
  const note = typeof body.note === "string" ? body.note.trim().slice(0, 300) : "";
  const finding = body.finding === "deliberate_or_reckless" ? body.finding : "";
  if (finding && !C.canFindDeliberate(JSON.parse(claim.proposal))) {
    return [400, { error: "A deliberate or reckless finding is only possible where the GP had discussed the condition before the application." }];
  }
  if (finding && !note) return [400, { error: "The law puts it on us to show a deliberate or reckless mistake: write down your reasons in the note." }];
  const realData = realDataReason(note);
  if (realData) return [400, { error: `Please use made-up details only: this ${realData}.` }];
  const ok = await signOff(db, now, claim, body.agree, `Visitor acting as ${ROLE}`, "visitor",
    `${finding ? "Found the misrepresentation deliberate or reckless" : body.agree ? "Agreed with the Claims agent" : "Overruled the Claims agent"}${note ? `: ${note}` : ""}`, finding);
  if (!ok) return [409, { error: "Someone has already signed this." }];
  return view(db, now, claim.id);
}

// The professional record: evidence checked, differences from the declaration, how the rules treat them, the amount
// and who signed. No names, contact details or passcodes.
export async function record(db, id) {
  const c = await db.prepare("SELECT * FROM claims WHERE id = ?").bind(id).first();
  if (!c) return [404, { error: "not found" }];
  const parse = (k) => (c[k] ? JSON.parse(c[k]) : null);
  return [200, { id: c.id, at: c.at, public_policy_id: await publicId(db, c.policy_number), claimant_relationship: c.relationship, date_of_death: c.date_of_death,
    evidence_needed: parse("evidence_needed"), gp_scenario: c.gp_scenario, evidence: parse("evidence"), declared_conditions: parse("declared"),
    policy: parse("policy"), proposal: parse("proposal"), explanation: parse("explanation"), gate: c.gate,
    can_find_deliberate: c.proposal ? C.canFindDeliberate(parse("proposal")) : false,
    sign_off_role: c.gate ? ROLE : null, stage: c.stage, final: parse("final"), signed_by: c.signed_by, signer_type: c.signer_type,
    signed_at: c.signed_at, sign_off_note: c.sign_off_note, claims_version: c.claims_version }];
}
