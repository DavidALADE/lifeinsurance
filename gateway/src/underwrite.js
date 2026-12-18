// Section 3: the underwriting decision, its sign-off and its record.
//
// The decision comes from the published manual (site/js/underwriting.js, the same file the website runs and
// a line-for-line port of the engine's manual). AI's part is reading free-text answers (task read_health_answer),
// which the applicant confirms before anything is decided. People are in the loop where we choose to keep them:
// declines, postponements and referrals are signed by an underwriter, and cover over £500,000 by the Chief
// Underwriting Officer, before the customer is told. In this demonstration a labelled simulated reviewer signs,
// or the visitor plays the reviewer.

import U from "../../site/js/underwriting.js";
import R from "../../site/js/rating.js";
import RB from "../../site/data/rating-basis.json" with { type: "json" };
import { randomHex } from "./crypto.js";
import { realDataReason } from "./guard.js";

export const TIMING = { gpReportSeconds: 20, simulatedSignOffSeconds: 45 };
const CODES = ["ASTHMA", "HYPERTENSION", "T2_DIABETES", "DEPRESSION", "CANCER_HISTORY", "HEART_ATTACK", "OTHER"];
const SIGNERS = { health_based_adverse_decision: "Underwriter", underwriting_referral: "Underwriter",
  large_sum_assured: "Chief Underwriting Officer" };

const isInt = (v, lo, hi) => Number.isInteger(v) && v >= lo && v <= hi;
const isNum = (v, lo, hi) => typeof v === "number" && Number.isFinite(v) && v >= lo && v <= hi;

// Returns [quote, answers] cleaned to exactly the fields the manual uses, or a problem string.
export function validate(body) {
  const q = body && body.quote, a = body && body.answers;
  if (!q || !a) return "quote and answers are required";
  if (!isInt(q.age_next_birthday, 19, 66)) return "age is outside what we cover";
  if (typeof q.smoker !== "boolean") return "smoker must be yes or no";
  const problems = R.eligibility(RB, q.age_next_birthday - 1, q.term, q.sum_assured);
  if (problems.length) return problems[0];
  if (!isNum(a.height_cm, 120, 230)) return "height should be between 120cm and 230cm";
  if (!isNum(a.weight_kg, 30, 300)) return "weight should be between 30kg and 300kg";
  if (!isInt(a.units_alcohol_per_week, 0, 200)) return "alcohol should be a whole number of units a week";
  if (!isInt(a.occupation_class, 1, 4)) return "choose your occupation";
  if (typeof a.family_history_early_heart_disease !== "boolean") return "answer the family history question";
  if (!Array.isArray(a.conditions) || a.conditions.length > CODES.length) return "conditions must be a list";
  const seen = new Set();
  for (const c of a.conditions) {
    if (!c || !CODES.includes(c.code) || seen.has(c.code)) return "unknown or repeated condition";
    if (!isInt(c.years_since_diagnosis, 0, 80)) return "tell us how many years ago each condition was diagnosed";
    if (typeof c.controlled !== "boolean") return "tell us whether each condition is under control";
    seen.add(c.code);
  }
  const quote = { sum_assured: q.sum_assured, term: q.term, smoker: q.smoker, age_next_birthday: q.age_next_birthday };
  const answers = {
    height_cm: a.height_cm, weight_kg: a.weight_kg, units_alcohol_per_week: a.units_alcohol_per_week,
    occupation_class: a.occupation_class, family_history_early_heart_disease: a.family_history_early_heart_disease,
    conditions: a.conditions.map((c) => ({ code: c.code, years_since_diagnosis: c.years_since_diagnosis, controlled: c.controlled })),
  };
  return [quote, answers];
}

export function rate(quote, answers) {
  const h = { bmi: U.bmi(answers.height_cm, answers.weight_kg), units_alcohol_per_week: answers.units_alcohol_per_week,
    conditions: answers.conditions, family_history_early_heart_disease: answers.family_history_early_heart_disease };
  return U.manualRating(h, answers.occupation_class);
}

const price = (quote, multiplier) =>
  R.ratedMonthlyPremium(RB, quote.age_next_birthday, quote.term, quote.sum_assured, quote.smoker, multiplier);

function finalFor(quote, outcome, multiplier) {
  const offered = outcome === "accept" || outcome === "rate_up";
  return { outcome, rating_multiplier: multiplier, monthly: offered ? price(quote, multiplier) : null };
}

export const reviewOutcome = U.reviewOutcome; // shared with the website: site/js/underwriting.js

// Move a record on: the simulated GP report arrives, then the labelled simulated reviewer signs. Pure function.
export function advance(row, now) {
  if (row.stage === "decided") return null;
  const age = (now.getTime() - Date.parse(row.at)) / 1000;
  if (row.stage === "gp_report" && age >= TIMING.gpReportSeconds) return { stage: "awaiting_sign_off" };
  if (row.stage === "awaiting_sign_off" && age >= TIMING.simulatedSignOffSeconds) {
    const rating = JSON.parse(row.rating), quote = JSON.parse(row.quote);
    const o = reviewOutcome(row.gate, rating, true);
    return { stage: "decided", final: finalFor(quote, o.outcome, o.rating_multiplier),
      signed_by: `${SIGNERS[row.gate]} (simulated)`, signer_type: "simulated_human", signed_at: now.toISOString(),
      sign_off_note: U.needsMedicalEvidence(rating) && row.gate === "underwriting_referral"
        ? "Simulated reviewer: condition outside the manual, postponed until there is medical evidence (engine simulated_referral())"
        : "Simulated reviewer: follows the published manual, as in the engine's simulated_humans()" };
  }
  return null;
}

const MESSAGES = {
  gp_report: "We've asked your GP for a short report (in this demonstration, a simulated one). We'll update this page shortly.",
  awaiting_sign_off: "One of our underwriters is reviewing your application. This usually takes about a minute.",
};

// The customer's view: never reason codes, model names or reviewer notes; only plain-English reasons.
export function customerView(row) {
  const out = { id: row.id, stage: row.stage };
  if (row.stage !== "decided") return { ...out, message: MESSAGES[row.stage] };
  const f = JSON.parse(row.final), rating = JSON.parse(row.rating);
  const quote = JSON.parse(row.quote);
  return { ...out, outcome: f.outcome, monthly: f.monthly, standard_monthly: quote.standard_monthly,
    reasons: f.outcome === "accept" ? [] : U.plainReasons(rating.reasons),
    ...(f.outcome === "postpone" && U.needsMedicalEvidence(rating) ? { evidence_needed: true } : {}) };
}

// The professional's view: the whole record, for the How it's run site and for replay.
export function recordView(row) {
  const parse = (k) => (row[k] ? JSON.parse(row[k]) : null);
  return { id: row.id, at: row.at, quote: parse("quote"), answers: parse("answers"), reading_decision_id: row.reading_decision_id,
    manual_version: row.manual_version, rating: parse("rating"), gate: row.gate,
    sign_off_role: row.gate ? SIGNERS[row.gate] : null, stage: row.stage, final: parse("final"),
    signed_by: row.signed_by, signer_type: row.signer_type, signed_at: row.signed_at, sign_off_note: row.sign_off_note };
}

async function load(db, id) {
  return db.prepare("SELECT * FROM underwriting WHERE id = ?").bind(id).first();
}

async function save(db, id, fromStage, patch) {
  const keys = Object.keys(patch);
  const values = keys.map((k) => (patch[k] !== null && typeof patch[k] === "object" ? JSON.stringify(patch[k]) : patch[k]));
  await db.prepare(`UPDATE underwriting SET ${keys.map((k) => `${k} = ?`).join(", ")} WHERE id = ? AND stage = ?`)
    .bind(...values, id, fromStage).run();
}

export async function underwrite(db, now, body) {
  const v = validate(body);
  if (typeof v === "string") return [400, { error: v }];
  const realData = realDataReason(body);
  if (realData) return [400, { error: `Please use made-up details only: this ${realData}.` }];
  const [quote, answers] = v;
  quote.standard_monthly = price(quote, 1.0);
  quote.basis = RB.basis.id;
  const rating = rate(quote, answers);
  const gate = U.gateFor(rating.outcome, quote.sum_assured);
  const id = `U-${randomHex(8)}`;
  const stage = gate === "underwriting_referral" ? "gp_report" : gate ? "awaiting_sign_off" : "decided";
  const final = gate ? null : finalFor(quote, rating.outcome, rating.rating_multiplier);
  const reading = typeof body.reading_decision_id === "string" && /^D-[0-9a-f]{16}$/.test(body.reading_decision_id)
    ? body.reading_decision_id : null;
  await db.prepare(`INSERT INTO underwriting (id, at, application_id, quote, answers, reading_decision_id, rating, manual_version,
      gate, stage, final) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(id, now.toISOString(), typeof body.application_id === "string" ? body.application_id : null, JSON.stringify(quote),
      JSON.stringify(answers), reading, JSON.stringify(rating), U.MANUAL_VERSION, gate, stage, final ? JSON.stringify(final) : null)
    .run();
  return [200, customerView(await load(db, id))];
}

export async function status(db, now, id) {
  let row = await load(db, id);
  if (!row) return [404, { error: "not found" }];
  const patch = advance(row, now);
  if (patch) {
    // Only one caller wins the move to "decided"; the condition stops a double sign-off.
    await save(db, id, row.stage, patch);
    row = await load(db, id);
  }
  return [200, customerView(row)];
}

export async function review(db, now, id, body) {
  const row = await load(db, id);
  if (!row) return [404, { error: "not found" }];
  if (row.stage !== "awaiting_sign_off") return [409, { error: "This application is not waiting for a reviewer." }];
  if (!body || typeof body.agree !== "boolean") return [400, { error: "choose agree or overrule" }];
  const rating = JSON.parse(row.rating), quote = JSON.parse(row.quote);
  const o = reviewOutcome(row.gate, rating, body.agree);
  const note = typeof body.note === "string" ? body.note.slice(0, 500) : "";
  const r = await db.prepare(`UPDATE underwriting SET stage = 'decided', final = ?, signed_by = ?, signer_type = 'visitor',
      signed_at = ?, sign_off_note = ? WHERE id = ? AND stage = 'awaiting_sign_off'`)
    .bind(JSON.stringify(finalFor(quote, o.outcome, o.rating_multiplier)), `Visitor acting as ${SIGNERS[row.gate]}`,
      now.toISOString(), `${body.agree ? "Agreed with the manual" : "Overruled the manual"}${note ? `: ${note}` : ""}`, id)
    .run();
  if (r.meta.changes !== 1) return [409, { error: "Someone has already signed this." }];
  return [200, customerView(await load(db, id))];
}

// What a reviewer needs to see: the manual's proposal and reasons, without the applicant's identity.
export async function reviewCase(db, id) {
  const row = await load(db, id);
  if (!row) return [404, { error: "not found" }];
  const rec = recordView(row);
  return [200, { id, stage: rec.stage, gate: rec.gate, role: rec.sign_off_role, answers: rec.answers, quote: rec.quote,
    proposal: rec.rating, if_agree: reviewOutcome(rec.gate, rec.rating, true), if_overrule: reviewOutcome(rec.gate, rec.rating, false) }];
}

// Replay: rerun the published manual on the recorded answers and confirm it gives the recorded rating.
export async function replay(db, id) {
  const row = await load(db, id);
  if (!row) return [404, { error: "not found" }];
  const rec = recordView(row);
  const again = rate(rec.quote, rec.answers);
  return [200, { id, manual_version: U.MANUAL_VERSION, recorded: rec.rating, replayed: again,
    matches: JSON.stringify(again) === JSON.stringify(rec.rating) }];
}
