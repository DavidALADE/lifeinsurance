// Section 16: company data and analytics.
//
// Each night, after the back office has published its monthly dataset (ops-data/analytics.json), Gemma writes a short
// management commentary on the latest month. Two checks stand between the draft and the page: a fixed rule that every
// number in it must be a figure in the dataset, and the independent checker (Qwen), which reads the draft beside the
// figures. If either fails, or live AI is off or over its allowance, the page shows the rules-written commentary that
// the engine published with the dataset. Only company-level figures go to the models.
//
// GET /api/analytics also gives the live website's activity as daily totals: no names, ids or message text.

import { LIMITS, MODELS } from "./config.js";
import { runModel } from "./ai.js";
import * as store from "./store.js";

export const ANALYTICS_URL = "https://raw.githubusercontent.com/DavidALADE/lifeinsurance/ops-data/analytics.json";
export const FIXED_POINTS = [1.5, 1000, 100]; // the board's solvency floor, "per 1,000 policies", "per 100 decisions"

// The same rule as engine/insurer/analytics.py check_commentary (tests/test_analytics_matches_engine.py compares them).
function variants(x, unit) {
  const out = new Set();
  for (const d of [0, 1, 2]) {
    const fixed = x.toFixed(d);
    out.add(fixed);
    out.add(d ? fixed.replace(/0+$/, "").replace(/\.$/, "") : fixed);
    if (unit === "share") out.add((x * 100).toFixed(d));
  }
  return out;
}

export function checkCommentary(text, rows, dictionary = []) {
  const unit = Object.fromEntries(dictionary.map((m) => [m.id, m.unit]));
  const allowed = new Set();
  for (const r of rows.slice(-2)) {
    for (const n of String(r.month).match(/\d+/g) || []) allowed.add(n);
    for (const [k, v] of Object.entries(r)) {
      if (k !== "month" && typeof v === "number") for (const s of variants(v, unit[k])) allowed.add(s);
    }
  }
  for (const x of FIXED_POINTS) for (const s of variants(x, "count")) allowed.add(s);
  const unknown = [];
  for (const raw of String(text).match(/£?\d[\d,]*(?:\.\d+)?%?/g) || []) {
    const n = raw.replace(/^£/, "").replace(/%$/, "").replace(/,/g, "");
    if (!allowed.has(n) && !allowed.has(n.replace(/0+$/, "").replace(/\.$/, ""))) unknown.push(raw);
  }
  return { passed: unknown.length === 0, unknown_numbers: unknown };
}

// What the models see: the last two months, the period totals and the measures' labels. Nothing about any visitor.
export function brief(data) {
  const rows = (data.rows || []).slice(-2);
  const labels = Object.fromEntries((data.dictionary || []).map((m) => [m.id, `${m.label} (${m.unit})`]));
  return { months: rows, totals: data.totals, labels, solvency_floor: 1.5 };
}

const WRITER = `You write the monthly management commentary for a simulated UK life insurer's board. You get the latest two months
of figures and the period totals. Write 60 to 120 words of plain English: what moved this month and the likely reason, anything
the board should watch (solvency against its floor of 1.5, collections and arrears, complaints, claims), and nothing else.
Quote numbers only exactly as they appear in the figures (you may round money to whole pounds and shares to one decimal place as a
percentage). Don't invent causes the figures don't support. Answer only with JSON: {"commentary": "..."}`;

const CHECKER = `You are the independent checker for a simulated insurer's monthly board commentary. You see the figures and a draft.
Say whether the draft is faithful to the figures: no wrong numbers, no claims the figures don't support, nothing misleading by
omission about solvency, collections or complaints. Answer only with JSON: {"agrees": true|false, "issues": ["..."]}`;

async function call(env, now, model, system, payload) {
  const db = env.DB, day = store.today(now);
  if (!(await store.reserveNeurons(db, day, LIMITS.neuronsReservedPerCall))) return { error: "daily AI cap reached" };
  try {
    const r = await runModel(env.AI, model, system, JSON.stringify(payload));
    await store.settleNeurons(db, day, LIMITS.neuronsReservedPerCall, r.neurons);
    return { json: r.json };
  } catch (e) {
    await store.settleNeurons(db, day, LIMITS.neuronsReservedPerCall, 0);
    return { error: `AI unavailable (${String(e && e.message || e).slice(0, 80)})` };
  }
}

export async function writeCommentary(env, now = new Date(), fetchFn = fetch) {
  const date = store.today(now);
  let data = null;
  try {
    const r = await fetchFn(ANALYTICS_URL, { cf: { cacheTtl: 0 } });
    if (r.ok) data = await r.json();
  } catch { /* recorded below */ }
  if (!data || !Array.isArray(data.rows) || !data.rows.length) return { date, written: false, reason: "dataset not published" };
  const month = data.rows[data.rows.length - 1].month;
  const fallback = String(data.commentary_rules || "");
  let source = "rules", text = fallback, rejected = null;
  let numberCheck = { passed: null, note: "no AI draft" }, checker = { ran: false, reason: "no AI draft" };

  if ((await store.setting(env.DB, "live_ai")) !== "on") {
    checker = { ran: false, reason: "live AI switched off" };
  } else {
    const b = brief(data);
    const draft = await call(env, now, MODELS.staff, WRITER, b);
    const words = draft.json && typeof draft.json.commentary === "string" ? draft.json.commentary.trim().slice(0, 1200) : null;
    if (!words) {
      checker = { ran: false, reason: draft.error || "writer's answer did not match the required format" };
    } else {
      numberCheck = checkCommentary(words, data.rows, data.dictionary);
      if (!numberCheck.passed) {
        rejected = words;
        checker = { ran: false, reason: "not sent to the checker: a number in the draft is not in the dataset" };
      } else {
        const v = await call(env, now, MODELS.checker, CHECKER, { figures: b, draft: words });
        const ok = v.json && typeof v.json.agrees === "boolean";
        checker = ok ? { ran: true, model: MODELS.checker, agrees: v.json.agrees,
          issues: (Array.isArray(v.json.issues) ? v.json.issues : []).filter((s) => typeof s === "string").slice(0, 3).map((s) => s.slice(0, 300)) }
          : { ran: false, reason: v.error || "checker's answer did not match the required format" };
        if (ok && v.json.agrees) { source = "ai"; text = words; } else rejected = words;
      }
    }
  }
  await env.DB.prepare(`INSERT OR REPLACE INTO analytics_commentary (date, at, month, source, text, number_check, checker, rejected)
    VALUES (?, ?, ?, ?, ?, ?, ?, ?)`).bind(date, now.toISOString(), month, source, text, JSON.stringify(numberCheck),
    JSON.stringify(checker), rejected).run();
  return { date, written: true, month, source, text, number_check: numberCheck, checker, rejected };
}

// Daily totals of what visitors did on the live website, for the last 90 days (records are deleted after 90 days).
export async function live(db) {
  const q = (sql) => db.prepare(sql).all().then((r) => r.results || []);
  const [apps, issued, contacts, claims, closures, usage, decisions] = await Promise.all([
    q(`SELECT substr(at, 1, 10) AS day, COUNT(*) AS n,
         SUM(CASE WHEN json_extract(COALESCE(final, rating), '$.outcome') IN ('accept', 'rate_up') THEN 1 ELSE 0 END) AS accepted,
         SUM(CASE WHEN json_extract(COALESCE(final, rating), '$.outcome') = 'decline' THEN 1 ELSE 0 END) AS declined,
         SUM(CASE WHEN json_extract(COALESCE(final, rating), '$.outcome') = 'postpone' THEN 1 ELSE 0 END) AS postponed
       FROM underwriting GROUP BY day`),
    q("SELECT substr(at, 1, 10) AS day, SUM(issued) AS n FROM onboarding GROUP BY day"),
    q(`SELECT substr(at, 1, 10) AS day, COUNT(*) AS n, SUM(CASE WHEN intent = 'complaint' THEN 1 ELSE 0 END) AS complaints
       FROM contacts GROUP BY day`),
    q("SELECT substr(at, 1, 10) AS day, COUNT(*) AS n FROM claims GROUP BY day"),
    q("SELECT substr(at, 1, 10) AS day, COUNT(*) AS n FROM closures GROUP BY day"),
    q("SELECT day, neurons, ai_calls FROM usage"),
    q(`SELECT substr(at, 1, 10) AS day, COUNT(*) AS n, SUM(CASE WHEN source = 'ai' THEN 1 ELSE 0 END) AS ai,
         SUM(CASE WHEN source = 'rules' THEN 1 ELSE 0 END) AS rules, SUM(CASE WHEN source = 'recording' THEN 1 ELSE 0 END) AS recording
       FROM decisions GROUP BY day`),
  ]);
  const days = {};
  const put = (rows, f) => { for (const r of rows) if (r.day) Object.assign(days[r.day] ||= { day: r.day }, f(r)); };
  put(apps, (r) => ({ applications: r.n, accepted: r.accepted || 0, declined: r.declined || 0, postponed: r.postponed || 0 }));
  put(issued, (r) => ({ policies_issued: r.n || 0 }));
  put(contacts, (r) => ({ messages: r.n, complaints: r.complaints || 0 }));
  put(claims, (r) => ({ claims: r.n }));
  put(closures, (r) => ({ endings: r.n }));
  put(usage, (r) => ({ ai_units: Math.round(r.neurons * 10) / 10, ai_calls: r.ai_calls }));
  put(decisions, (r) => ({ decisions: r.n, decisions_ai: r.ai || 0, decisions_rules: r.rules || 0, decisions_recording: r.recording || 0 }));
  const keys = ["applications", "accepted", "declined", "postponed", "policies_issued", "messages", "complaints", "claims", "endings",
    "decisions", "decisions_ai", "decisions_rules", "decisions_recording", "ai_calls", "ai_units"];
  const list = Object.values(days).sort((a, b) => (a.day < b.day ? -1 : 1)).slice(-90)
    .map((d) => Object.fromEntries([["day", d.day], ...keys.map((k) => [k, d[k] ?? 0])]));
  const total = Object.fromEntries(keys.map((k) => [k, Math.round(list.reduce((s, d) => s + d[k], 0) * 10) / 10]));
  return { days: list, totals: total, cost_gbp: 0, daily_ai_cap: LIMITS.dailyNeuronCap,
    note: "Visitors' fictional activity on the live website, as daily totals. No names, ids or message text." };
}

// GET /api/analytics: the latest commentary (and the last 30 nights of them) plus the live website's daily totals.
export async function summary(db) {
  const { results } = await db.prepare("SELECT * FROM analytics_commentary ORDER BY date DESC LIMIT 30").all();
  const nights = (results || []).map((r) => ({ date: r.date, at: r.at, month: r.month, source: r.source, text: r.text,
    number_check: JSON.parse(r.number_check), checker: JSON.parse(r.checker), rejected: r.rejected }));
  return [200, { commentary: nights[0] || null, history: nights, live: await live(db) }];
}
