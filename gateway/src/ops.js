// Section 8: each night, after the back office has run (.github/workflows/nightly.yml publishes the results to
// the ops-data branch), this checks the results. Fixed rules first, then the independent checker model (Qwen) reads
// the headline figures and says whether it agrees, within the same free daily allowance as everything else.
// Nothing about any visitor is sent to the model: only company-level figures.

import { LIMITS, MODELS } from "./config.js";
import { runModel } from "./ai.js";
import * as store from "./store.js";

export const OPS_URL = "https://raw.githubusercontent.com/DavidALADE/lifeinsurance/ops-data/latest.json";
export const MIN_SOLVENCY = 1.5; // risk appetite: the board's floor, above the regulator's 100%

export function ruleChecks(report, date) {
  const g = (report.summary && report.summary.gates) || {};
  const checks = [
    ["ran_tonight", report.date === date, `report is for ${report.date || "no date"}`],
    ["ledger_verified", !!(report.ledger && report.ledger.verified), `${report.ledger ? report.ledger.entries : 0} entries`],
    ["solvency_above_appetite", report.solvency_ratio >= MIN_SOLVENCY, `solvency ${report.solvency_ratio} against ${MIN_SOLVENCY}`],
    ["gate_a_passed", !!(g.A && g.A.passed), g.A ? `${g.A.failure_count} failure(s)` : "missing"],
    ["gate_b_not_failed", !!(g.B && g.B.status !== "failed"), g.B ? g.B.status : "missing"],
    ["audit_clean", !!(report.audit && report.audit.findings && report.audit.findings.length === 0),
      report.audit ? `${(report.audit.findings || []).length} finding(s) in ${report.audit.cases_replayed} cases` : "missing"],
    ["visitor_book_received", !!(report.intake && report.intake.export_ok), report.intake ? `${report.intake.kept} visitor policies kept` : "missing"],
  ];
  return checks.map(([check, passed, detail]) => ({ check, passed, detail }));
}

export function figures(report) {
  return { night: report.night, simulated_month: report.simulated_month, solvency_ratio: report.solvency_ratio,
    own_funds_gbp: report.own_funds_gbp, book: report.book, risk_alerts: (report.risk && report.risk.alerts || []).map((a) => ({
      severity: a.severity, area: a.area, finding: String(a.finding).slice(0, 200) })).slice(0, 8),
    audit: report.audit && { cases_replayed: report.audit.cases_replayed, findings: (report.audit.findings || []).length },
    gate_b: report.summary && report.summary.gates && report.summary.gates.B && report.summary.gates.B.status };
}

const SYSTEM = `You are the independent checker for a simulated UK life insurer's overnight back-office run. You see company-level
figures and the results of fixed rule checks. Say whether you agree the night is fit to publish, and list at most three concerns
a Chief Risk Officer should look at (Consumer Duty outcomes, solvency, risk alerts, audit). Answer only with JSON:
{"agrees": true|false, "concerns": ["..."], "summary": "one sentence"}`;

function validVerdict(j) {
  if (!j || typeof j.agrees !== "boolean" || typeof j.summary !== "string") return null;
  const concerns = Array.isArray(j.concerns) ? j.concerns.filter((c) => typeof c === "string").slice(0, 3).map((c) => c.slice(0, 300)) : [];
  return { agrees: j.agrees, concerns, summary: j.summary.slice(0, 300) };
}

async function checker(env, now, facts, rules) {
  const db = env.DB, day = store.today(now);
  if ((await store.setting(db, "live_ai")) !== "on") return { ran: false, reason: "live AI switched off" };
  if (!(await store.reserveNeurons(db, day, LIMITS.neuronsReservedPerCall))) return { ran: false, reason: "daily AI cap reached" };
  try {
    const r = await runModel(env.AI, MODELS.checker, SYSTEM, JSON.stringify({ figures: facts, rule_checks: rules }));
    await store.settleNeurons(db, day, LIMITS.neuronsReservedPerCall, r.neurons);
    const v = validVerdict(r.json);
    return v ? { ran: true, model: MODELS.checker, ...v } : { ran: false, reason: "checker answer did not match the required format" };
  } catch (e) {
    await store.settleNeurons(db, day, LIMITS.neuronsReservedPerCall, 0);
    return { ran: false, reason: `AI unavailable (${String(e && e.message || e).slice(0, 80)})` };
  }
}

export async function checkNight(env, now = new Date(), fetchFn = fetch) {
  const date = store.today(now);
  let report = null, problem = null;
  try {
    const r = await fetchFn(OPS_URL, { cf: { cacheTtl: 0 } });
    if (r.ok) report = await r.json(); else problem = `results not published (${r.status})`;
  } catch (e) {
    problem = "results could not be fetched";
  }
  const rules = report ? ruleChecks(report, date) : [{ check: "ran_tonight", passed: false, detail: problem }];
  const facts = report ? figures(report) : {};
  const ok = rules.every((c) => c.passed);
  const verdict = report ? await checker(env, now, facts, rules) : { ran: false, reason: problem };
  await env.DB.prepare(`INSERT OR REPLACE INTO ops_checks (date, at, night, ok, rules, checker, figures) VALUES (?, ?, ?, ?, ?, ?, ?)`)
    .bind(date, now.toISOString(), report ? report.night ?? null : null, ok ? 1 : 0, JSON.stringify(rules), JSON.stringify(verdict),
      JSON.stringify(facts)).run();
  return { date, ok, rules, checker: verdict };
}

// GET /api/ops/checks: the last 30 nights, newest first, and how many nights in a row have run cleanly.
export async function checks(db) {
  const { results } = await db.prepare("SELECT * FROM ops_checks ORDER BY date DESC LIMIT 30").all();
  const nights = (results || []).map((r) => ({ date: r.date, at: r.at, night: r.night, ok: !!r.ok, rules: JSON.parse(r.rules),
    checker: JSON.parse(r.checker), figures: JSON.parse(r.figures) }));
  let streak = 0;
  for (let i = 0; i < nights.length; i++) {
    const expected = new Date(Date.parse(nights[0].date) - i * 86400000).toISOString().slice(0, 10);
    if (nights[i].date !== expected || !nights[i].ok) break;
    streak++;
  }
  return [200, { unattended_nights_in_a_row: streak, target: 14, nights }];
}
