// Section 9: the recent decisions feed for the How it's run site. One line per decision a visitor triggered, newest
// first, each pointing to its full record. No names, contact details, policy numbers or message text: policies appear
// only under their public id.

import { publicId } from "./book.js";

const j = (s) => (s ? JSON.parse(s) : null);

export async function feed(db, limit = 50) {
  const n = Math.min(Math.max(1, Number(limit) || 50), 100);
  const q = (sql) => db.prepare(sql).bind(n).all().then((r) => r.results || []);
  const [uw, ob, ct, cl, cz] = await Promise.all([
    q("SELECT id, at, quote, rating, final, gate, stage, signer_type, reading_decision_id FROM underwriting ORDER BY at DESC LIMIT ?"),
    q("SELECT id, at, issued, checks, policy_number FROM onboarding ORDER BY at DESC LIMIT ?"),
    q("SELECT id, at, policy_number, source, intent, vulnerable, gate, stage, signer_type, outcome FROM contacts ORDER BY at DESC LIMIT ?"),
    q("SELECT id, at, policy_number, proposal, final, gate, stage, signer_type FROM claims ORDER BY at DESC LIMIT ?"),
    q("SELECT at, policy_number, type, demonstration, refund_gbp FROM closures ORDER BY at DESC LIMIT ?"),
  ]);
  const items = [];
  for (const r of uw) {
    const quote = j(r.quote), rating = j(r.rating), final = j(r.final);
    items.push({ kind: "underwriting", id: r.id, at: r.at, record: `/api/underwriting/${r.id}/record`, replay: `/api/underwriting/${r.id}/replay`,
      summary: { cover: quote && quote.sum_assured, term: quote && quote.term, outcome: (final || rating || {}).outcome || null,
        stage: r.stage }, ai: r.reading_decision_id ? `/api/decisions/${r.reading_decision_id}` : null,
      sign_off: r.gate ? { gate: r.gate, by: r.signer_type || "waiting" } : null });
  }
  for (const r of ob) items.push({ kind: "onboarding", id: r.id, at: r.at, record: `/api/onboarding/${r.id}/record`,
    policy: await publicId(db, r.policy_number), summary: { issued: r.issued === 1, checks: j(r.checks) }, sign_off: null });
  for (const r of ct) items.push({ kind: "customer_contact", id: r.id, at: r.at, record: `/api/contacts/${r.id}/record`,
    policy: await publicId(db, r.policy_number), summary: { intent: r.intent, served_by: r.source, vulnerable: r.vulnerable === 1,
      outcome: r.outcome, stage: r.stage }, sign_off: r.gate ? { gate: r.gate, by: r.signer_type || "waiting" } : null });
  for (const r of cl) {
    const d = j(r.final) || j(r.proposal) || {};
    items.push({ kind: "claim", id: r.id, at: r.at, record: `/api/claims/${r.id}/record`, policy: await publicId(db, r.policy_number),
      summary: { decision: d.decision || null, amount_gbp: d.amount_gbp ?? null, stage: r.stage },
      sign_off: r.gate ? { gate: r.gate, by: r.signer_type || "waiting" } : null });
  }
  for (const r of cz) items.push({ kind: "closure", id: null, at: r.at, record: null, policy: await publicId(db, r.policy_number),
    summary: { type: r.type, refund_gbp: r.refund_gbp, demonstration: r.demonstration === 1 }, sign_off: null });
  items.sort((a, b) => (a.at < b.at ? 1 : a.at > b.at ? -1 : 0));
  return [200, { items: items.slice(0, n), note: "Visitors' fictional cases. No names, contact details, policy numbers or message text." }];
}
