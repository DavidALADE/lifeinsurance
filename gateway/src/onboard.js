// Section 4: onboarding. An applicant with an offer becomes a policyholder.
//
// The offer comes from the underwriting record held here, never from the browser, so nobody can set their own
// price. Checks follow the engine's Onboarding agent (site/js/onboarding.js): a simulated identity and sanctions
// check, a simulated Direct Debit that accepts only the demo bank details, then the policy and its documents.
// No person is in the loop: in a real firm a failed identity check goes to a person; here it is labelled simulated.

import { publicId } from "./book.js";
import O from "../../site/js/onboarding.js";
import D from "../../site/js/documents.js";
import { hashPasscode, policyNumber, randomHex, sha256 } from "./crypto.js";
import { realDataReason } from "./guard.js";
import { LIMITS } from "./config.js";

const PLAIN = {
  SANCTIONS_MATCH: "We need to check a few more details before we can set up your policy. In a real firm, someone from our team would contact you. In this demonstration, the name TEST SANCTIONED is on our simulated sanctions list.",
  DOB_DOES_NOT_MATCH_QUOTE: "The date of birth you gave doesn't match the age your price was worked out for. Please get a new quote with your correct age.",
};

const isText = (v, max) => v === undefined || v === null || (typeof v === "string" && v.length <= max);

function problemsOf(body) {
  if (!body || typeof body !== "object") return "send JSON";
  if (typeof body.underwriting_id !== "string" || !/^U-[0-9a-f]{16}$/.test(body.underwriting_id)) return "underwriting_id is required";
  const { passcode } = body;
  if (typeof passcode !== "string" || passcode.length < LIMITS.passcodeMinLength || passcode.length > 64) {
    return `Choose a passcode of at least ${LIMITS.passcodeMinLength} characters.`;
  }
  if (body.documents_read !== true) return "Confirm you have read the key facts.";
  return O.holderProblem(body.holder) || O.needsProblem(body.needs) || O.trustProblem(body.trust) || O.bankProblem(body.direct_debit);
}

// What a professional may see: no names, contact or bank details.
export function recordView(row) {
  const parse = (k) => (row[k] ? JSON.parse(row[k]) : null);
  return { id: row.id, at: row.at, underwriting_id: row.underwriting_id, issued: row.issued === 1, policy_number: row.policy_number,
    checks: parse("checks"), policy: parse("policy"), documents: parse("documents"), onboarding_version: row.onboarding_version };
}

export async function onboard(db, now, body) {
  const problem = problemsOf(body);
  if (problem) return [400, { error: problem }];
  // Bank details are checked above against the demo values and never stored, so they are left out of this check.
  const realData = realDataReason({ holder: body.holder, trust: body.trust, account_holder: body.direct_debit.account_holder });
  if (realData) return [400, { error: `Please use made-up details only: this ${realData}.` }];

  const uw = await db.prepare("SELECT * FROM underwriting WHERE id = ?").bind(body.underwriting_id).first();
  if (!uw) return [404, { error: "We can't find that offer." }];
  const final = uw.final ? JSON.parse(uw.final) : null;
  if (uw.stage !== "decided" || !final || !(final.outcome === "accept" || final.outcome === "rate_up")) {
    return [409, { error: "There is no offer of cover on this application." }];
  }
  const decidedAt = uw.signed_at || uw.at;
  if (now.getTime() - Date.parse(decidedAt) > O.OFFER_VALID_DAYS * 86400000) {
    return [409, { error: "This offer has expired. Offers are valid for 30 days; please apply again." }];
  }
  const issuedAlready = await db.prepare("SELECT policy_number FROM onboarding WHERE underwriting_id = ? AND issued = 1").bind(uw.id).first();
  if (issuedAlready) return [409, { error: "A policy has already been set up from this offer." }];

  const quote = JSON.parse(uw.quote);
  const today = now.toISOString().slice(0, 10);
  const id = `O-${randomHex(8)}`;
  const check = O.idCheck(body.holder, quote.age_next_birthday, today);
  const insert = (issued, number, policy, documents) => db.prepare(`INSERT INTO onboarding (id, at, underwriting_id, issued, policy_number,
      checks, policy, documents, onboarding_version) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)`)
    .bind(id, now.toISOString(), uw.id, issued, number, JSON.stringify(check.reasons), policy ? JSON.stringify(policy) : null,
      documents ? JSON.stringify(documents) : null, O.VERSION).run();
  if (!check.passed) {
    await insert(0, null, null, null);
    return [200, { issued: false, onboarding_id: id, message: PLAIN[check.reasons[0]] }];
  }

  const number = policyNumber();
  const record = O.buildPolicy({ policy_number: number, today, term: quote.term, sum_assured: quote.sum_assured, smoker: quote.smoker,
    monthly: final.monthly, standard_monthly: quote.standard_monthly, outcome: final.outcome, underwriting_id: uw.id, basis: quote.basis,
    age_next_birthday: quote.age_next_birthday, rating_multiplier: final.rating_multiplier,
    holder: body.holder, direct_debit: body.direct_debit, needs: body.needs, trust: body.trust || null, checks: check.reasons });
  const documents = [];
  for (const doc of D.all(record)) documents.push({ key: doc.key, title: doc.title, sha256: await sha256(D.toHtml(doc, record)) });
  const summary = { start_date: record.start_date, end_date: record.end_date, cancellation_window_ends: record.cancellation_window_ends,
    sum_assured: record.sum_assured, term_years: record.term_years, monthly_premium: record.monthly_premium,
    underwriting_outcome: record.underwriting_outcome, payment_day: record.direct_debit.payment_day,
    first_collection: record.direct_debit.first_collection, needs: record.needs, trust: record.trust !== null };

  // The policy number is the primary key of policies: a clash (1 in 10 million) fails the insert rather than overwriting.
  const salt = randomHex(16), expires = new Date(now.getTime() + LIMITS.policyDays * 86400000).toISOString();
  await db.prepare("INSERT INTO policies (policy_number, passcode_hash, salt, record, created, expires) VALUES (?, ?, ?, ?, ?, ?)")
    .bind(number, await hashPasscode(body.passcode, salt), salt, JSON.stringify(record), now.toISOString(), expires).run();
  try {
    await insert(1, number, summary, documents);
  } catch (e) {
    // Two tabs accepted the same offer at once: keep the first policy only.
    await db.prepare("DELETE FROM policies WHERE policy_number = ?").bind(number).run();
    return [409, { error: "A policy has already been set up from this offer." }];
  }
  return [200, { issued: true, onboarding_id: id, policy_number: number, record, documents, expires }];
}

export async function record(db, id) {
  const row = await db.prepare("SELECT * FROM onboarding WHERE id = ? OR policy_number = ?").bind(id, id).first();
  if (!row) return [404, { error: "not found" }];
  const { policy_number, ...view } = recordView(row);
  return [200, { ...view, policy: view.policy, public_policy_id: await publicId(db, policy_number) }];
}
