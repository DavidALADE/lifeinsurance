// Section 8: the anonymised book. Each night the back office (the engine, run by .github/workflows/nightly.yml)
// adds visitors' policies to the simulated company's book. This is the only visitor data that leaves the gateway:
// policy facts (dates to the day, not the time) with no names, dates of birth, addresses, contact or bank details, under a pseudonymous id that can't
// be turned back into a policy number.

import { randomHex, sha256 } from "./crypto.js";
import * as store from "./store.js";

async function bookSalt(db) {
  await db.prepare("INSERT OR IGNORE INTO settings (key, value) VALUES ('book_salt', ?)").bind(randomHex(16)).run();
  return store.setting(db, "book_salt");
}

// The public id of a policy: the same on every public page and in the book, and can't be turned back into a policy number.
export async function publicId(db, policyNumber) {
  return policyNumber ? `V-${(await sha256(`${await bookSalt(db)}|${policyNumber}`)).slice(0, 16)}` : null;
}

export async function exportBook(db, now) {
  const salt = await bookSalt(db);
  const { results } = await db.prepare(`SELECT p.policy_number, p.record, p.created, u.answers, c.type AS closure_type,
      c.at AS closure_at, c.effective_date, c.refund_gbp, k.final AS claim_final, k.stage AS claim_stage
    FROM policies p
    JOIN onboarding o ON o.policy_number = p.policy_number AND o.issued = 1
    LEFT JOIN underwriting u ON u.id = json_extract(p.record, '$.underwriting_id')
    LEFT JOIN closures c ON c.policy_number = p.policy_number
    LEFT JOIN claims k ON k.policy_number = p.policy_number
    ORDER BY p.created, p.policy_number`).all();
  const policies = [];
  for (const row of results || []) {
    const r = JSON.parse(row.record);
    if (!r.start_date || !r.underwriting_id) continue; // records saved by the older quote-only flow
    const answers = row.answers ? JSON.parse(row.answers) : {};
    const claim = row.claim_stage === "decided" && row.claim_final ? JSON.parse(row.claim_final) : null;
    policies.push({
      id: `V-${(await sha256(`${salt}|${row.policy_number}`)).slice(0, 16)}`,
      issued_at: String(row.created).slice(0, 10), start_date: r.start_date, end_date: r.end_date,
      age_next_birthday: r.age_next_birthday_at_start ?? null, smoker: r.smoker, occupation_class: answers.occupation_class ?? 1,
      sum_assured: r.sum_assured, term_years: r.term_years, monthly_premium: r.monthly_premium,
      rating_multiplier: r.rating_multiplier ?? 1, underwriting_outcome: r.underwriting_outcome, basis: r.basis,
      status: r.status,
      closure: row.closure_type ? { type: row.closure_type, recorded_at: String(row.closure_at).slice(0, 10), effective_date: row.effective_date,
        refund_gbp: row.refund_gbp } : null,
      claim: claim ? { decision: claim.decision, amount_gbp: claim.amount_gbp, premium_refund_gbp: claim.premium_refund_gbp } : null,
    });
  }
  return [200, { exported_at: now.toISOString(), count: policies.length, policies,
    note: "Visitors' fictional policies, anonymised: no names, dates of birth, contact or bank details." }];
}
