// Larkfield Life live AI gateway: a Cloudflare Worker between the website and Workers AI.
// Build plan section 2. Routes:
//   GET  /api/health             is live AI on?
//   GET  /api/usage              today's estimated usage against the cap, and how decisions were served
//   POST /api/applications       start a live application (3 per visitor a day)
//   POST /api/tasks/:task        run one AI task for an application; falls back to the published rules
//   GET  /api/decisions/:id      the decision record (no visitor text), for replay and the How it's run site
//   POST /api/policies           store a visitor's fictional policy behind a passcode they choose
//   POST /api/policies/open      open it again with the policy number and passcode
//   POST /api/underwrite         section 3: the manual's decision on an application (held for sign-off if needed)
//   GET  /api/underwriting/:id   the customer's view; moves on the simulated GP report and simulated sign-off
//   GET  /api/underwriting/:id/review, POST .../review   the visitor plays the underwriter
//   GET  /api/underwriting/:id/record, .../replay        the full decision record, and a rerun of the manual
//   POST /api/onboard            section 4: accept an offer; identity check, Direct Debit, policy and documents
//   GET  /api/onboarding/:id/record   the onboarding record, by onboarding id or policy number (no personal details)
//   POST /api/policies/open      section 5: sign in; also moves on anything waiting for a (simulated) reviewer
//   POST /api/account/change     change contact details, payment day or trust; reduce cover or shorten the term
//   POST /api/account/message    message customer service (AI triage with rules as the floor); complaints
//   POST /api/account/review     the visitor plays the Customer care lead or Complaints handler
//   GET  /api/contacts/:id/record   one contact's classification, flags, deadline and sign-off (no message text)
//   POST /api/claims             section 6: make a claim for someone who has died (checked against the policy first)
//   POST /api/claims/open        follow a claim with its reference and passcode; moves it on (GP record, sign-off)
//   POST /api/claims/review-case, /api/claims/review   the visitor plays the Claims manager
//   GET  /api/claims/:id/record  the claim record: evidence, differences, decision and sign-off (no names)
//   POST /api/account/cancel     section 7: cancel (a full refund within 30 days); confirm after seeing the refund
//   POST /api/account/demo-time  demonstration control: move this policy forward a month, a year or to its end date
//   POST /api/account/arrears    section 14: support with missed premiums (payment holiday, new Direct Debit, spread), or restart
//   GET  /api/closures/summary   how policies have ended, refunds and the lapse rate (no names)
//   GET  /api/book/export        section 8: visitors' policies, anonymised, for the nightly back-office run
//   GET  /api/ops/checks         section 8: overnight checks of the back office's results, last 30 nights
//   GET  /api/analytics          section 16: the checked monthly commentary and the live website's daily totals
//   GET  /api/feed?limit=50      section 9: recent decisions across the company, each linking to its record (no names)

import { ALLOWED_ORIGINS, LIMITS, MODELS } from "./config.js";
import { runModel } from "./ai.js";
import { canonical, randomHex, sha256 } from "./crypto.js";
import { realDataReason } from "./guard.js";
import * as store from "./store.js";
import { TASKS } from "./tasks.js";
import * as uw from "./underwrite.js";
import * as ob from "./onboard.js";
import * as sv from "./service.js";
import * as cl from "./claims.js";
import * as cz from "./closure.js";
import { exportBook } from "./book.js";
import * as ops from "./ops.js";
import * as analytics from "./analytics.js";
import { feed } from "./feed.js";
import * as cr from "./change-review.js";

const json = (body, status = 200, headers = {}) =>
  new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json", ...headers } });

function cors(request) {
  const origin = request.headers.get("origin");
  if (!origin || !ALLOWED_ORIGINS.includes(origin)) return {};
  return { "access-control-allow-origin": origin, "access-control-allow-methods": "GET, POST, OPTIONS",
    "access-control-allow-headers": "content-type", "access-control-max-age": "86400", vary: "origin" };
}

async function visitorKey(db, day, request) {
  // A salt that changes every day and is never published, so the stored value cannot be turned back into an address.
  await db.prepare("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)").bind(`salt:${day}`, randomHex(16)).run();
  const salt = await store.setting(db, `salt:${day}`);
  return sha256(`${salt}|${request.headers.get("cf-connecting-ip") || "unknown"}`);
}

async function recordOf(db, id) {
  const row = await db.prepare("SELECT * FROM underwriting WHERE id = ?").bind(id).first();
  return row ? [200, uw.recordView(row)] : [404, { error: "not found" }];
}

async function readBody(request) {
  try { return await request.json(); } catch { return null; }
}

// Runs one AI task: a recording if this exact case was answered before, otherwise the staff model and then an
// independent checker; the published rules whenever AI is off, over a cap, malformed or not confirmed.
// useCall() is asked before every model call and returns null to go ahead, or a reason to stop.
// Returns { decision_id, source, reason, output } or { status, error } for bad input.
export async function decideTask(env, now, name, input, { applicationId = null, useCall } = {}) {
  const task = TASKS[name];
  if (!task) return { status: 404, error: "unknown task" };
  const problem = task.validateInput(input);
  if (problem) return { status: 400, error: problem };
  if (canonical(input).length > LIMITS.maxInputChars) return { status: 400, error: "answer too long" };
  const realData = realDataReason(input);
  if (realData) return { status: 400, error: `Please use made-up details only: this ${realData}.` };

  const db = env.DB, day = store.today(now);
  const models = { staff: MODELS.staff, checker: MODELS.checker };
  const inputHash = await sha256(canonical(input));
  const key = await sha256(canonical({ task: name, models, input }));
  const decision = { id: `D-${randomHex(8)}`, at: now.toISOString(), task: name, application_id: applicationId,
    models, input_hash: inputHash, neurons: 0 };

  const finish = async (source, reason, output, record = {}) => {
    await store.saveDecision(db, { ...decision, source, reason, output: { ...output, ...record } });
    return { decision_id: decision.id, source, reason, output };
  };
  const rules = (reason, record = {}) =>
    finish("rules", reason, task.fallback ? task.fallback(input, record.ai_reading) : task.rules(input), record);

  const recorded = await store.recording(db, key);
  if (recorded) return finish("recording", "identical case answered before", JSON.parse(recorded.output));
  if ((await store.setting(db, "live_ai")) !== "on") return rules("live AI switched off");
  const allowed = useCall || (applicationId
    ? async () => ((await store.useApplicationCall(db, applicationId, day)) ? null : "application call limit reached")
    : async () => "no live application");
  const first = await allowed();
  if (first) return rules(first);

  // One model call: reserves neurons against the daily cap first.
  let firstCall = true;
  const call = async (role, system, user) => {
    if (!firstCall) { const stop = await allowed(); if (stop) return { stop }; }
    firstCall = false;
    if (!(await store.reserveNeurons(db, day, LIMITS.neuronsReservedPerCall))) return { stop: "daily AI cap reached" };
    try {
      const r = await runModel(env.AI, MODELS[role], system, user);
      await store.settleNeurons(db, day, LIMITS.neuronsReservedPerCall, r.neurons);
      decision.neurons += r.neurons;
      return r;
    } catch (e) {
      // Cloudflare refuses calls beyond the free allowance; treat any failure as "use the rules".
      // A refused call used nothing, so the reservation is released.
      await store.settleNeurons(db, day, LIMITS.neuronsReservedPerCall, 0);
      return { stop: `AI unavailable (${String(e && e.message || e).slice(0, 80)})` };
    }
  };

  const staff = await call("staff", task.staff.system, task.staff.user(input));
  if (staff.stop) return rules(staff.stop);
  const reading = task.staff.validate(staff.json, input);
  if (!reading) return rules("AI answer did not match the required format", { ai_answer: staff.json ?? null });

  const check = await call("checker", task.checker.system, task.checker.user(input, reading));
  if (check.stop) return rules(`checker not run: ${check.stop}`, { ai_reading: reading });
  const verdict = task.checker.validate(check.json);
  if (!verdict) return rules("checker answer did not match the required format", { ai_reading: reading });
  if (!verdict.agrees) return rules("checker disagreed", { ai_reading: reading, checker: verdict });

  await store.saveRecording(db, key, name, reading, models, now);
  return finish("ai", "AI reading confirmed by the independent checker", reading, { checker: verdict });
}

export async function runTask(env, now, name, body) {
  const d = await decideTask(env, now, name, body && body.input, { applicationId: (body && body.application_id) || null });
  if (d.error) return json({ error: d.error }, d.status);
  return json({ decision_id: d.decision_id, source: d.source, result: TASKS[name].customer(d.output) });
}

// Public summaries (the decision feed, usage, overnight checks, how policies ended) are the same for everyone, and a
// popular post could send thousands of readers to How it's run. Each is kept for 15 seconds per Worker instance, so a
// spike of readers doesn't spend the free database allowance (5 million rows read a day). Section 11 load check.
const SHARED_TTL_MS = 15000;
const shared = new WeakMap(); // database -> Map(path -> { until, status, body })
async function cachedJson(db, key, make) {
  let m = shared.get(db);
  if (!m) shared.set(db, (m = new Map()));
  const hit = m.get(key), t = Date.now();
  if (hit && hit.until > t) return json(hit.body, hit.status, { "cache-control": "public, max-age=15" });
  const [status, body] = await make();
  if (status === 200) m.set(key, { until: t + SHARED_TTL_MS, status, body });
  return json(body, status, { "cache-control": "public, max-age=15" });
}

async function route(request, env, now) {
  const url = new URL(request.url);
  const db = env.DB, day = store.today(now);
  const path = url.pathname.replace(/\/+$/, "");

  if (request.method === "GET" && path === "/api/health") {
    return json({ ok: true, live_ai: (await store.setting(db, "live_ai")) === "on" });
  }
  if (request.method === "GET" && path === "/api/usage") {
    return cachedJson(db, `usage|${day}`, async () => {
      const u = await store.usage(db, day);
      return [200, { day, neurons_estimated: Math.round(u.neurons * 10) / 10, neuron_cap: LIMITS.dailyNeuronCap,
        free_allowance: 10000, ai_calls: u.ai_calls, decisions: await store.decisionCounts(db, day),
        live_ai: (await store.setting(db, "live_ai")) === "on", models: MODELS, cost_gbp: 0 }];
    });
  }
  let m;
  if (request.method === "GET" && (m = /^\/api\/underwriting\/(U-[0-9a-f]{16})(\/record|\/replay|\/review)?$/.exec(path))) {
    const [id, view] = [m[1], m[2]];
    const [status, body] = view === "/record" ? await recordOf(db, id) : view === "/replay" ? await uw.replay(db, id)
      : view === "/review" ? await uw.reviewCase(db, id) : await uw.status(db, now, id);
    return json(body, status);
  }
  if (request.method === "GET" && (m = /^\/api\/onboarding\/(O-[0-9a-f]{16}|LL-\d{8})\/record$/.exec(path))) {
    const [status, out] = await ob.record(db, m[1]);
    return json(out, status);
  }
  if (request.method === "GET" && (m = /^\/api\/contacts\/(S-[0-9a-f]{16})\/record$/.exec(path))) {
    const [status, out] = await sv.record(db, m[1]);
    return json(out, status);
  }
  if (request.method === "GET" && (m = /^\/api\/claims\/(CL-\d{8})\/record$/.exec(path))) {
    const [status, out] = await cl.record(db, m[1]);
    return json(out, status);
  }
  if (request.method === "GET" && path === "/api/feed") {
    const limit = url.searchParams.get("limit");
    return cachedJson(db, `feed|${limit}`, () => feed(db, limit));
  }
  if (request.method === "GET" && path === "/api/changes") {
    const limit = url.searchParams.get("limit");
    return cachedJson(db, `changes|${limit}`, () => cr.list(db, limit));
  }
  if (request.method === "GET" && path === "/api/ops/checks") return cachedJson(db, "checks", () => ops.checks(db));
  if (request.method === "GET" && path === "/api/analytics") return cachedJson(db, "analytics", () => analytics.summary(db));
  if (request.method === "GET" && path === "/api/book/export") {
    const [status, out] = await exportBook(db, now);
    return json(out, status);
  }
  if (request.method === "GET" && path === "/api/closures/summary") return cachedJson(db, "closures", () => cz.summary(db));
  if (request.method === "GET" && path.startsWith("/api/decisions/")) {
    const row = await db.prepare("SELECT id, at, task, source, reason, models, input_hash, output, neurons FROM decisions WHERE id = ?")
      .bind(path.split("/").pop()).first();
    if (!row) return json({ error: "not found" }, 404);
    return json({ ...row, models: JSON.parse(row.models), output: JSON.parse(row.output) });
  }
  if (request.method !== "POST") return json({ error: "not found" }, 404);
  const body = await readBody(request);
  if (body === null) return json({ error: "send JSON" }, 400);

  if (path === "/api/applications") {
    if ((await store.setting(db, "live_ai")) !== "on") return json({ application_id: null, live: false, reason: "live AI switched off" });
    const id = `A-${randomHex(8)}`;
    const ok = await store.startApplication(db, day, await visitorKey(db, day, request), id, now);
    return ok ? json({ application_id: id, live: true })
      : json({ application_id: null, live: false, reason: "daily limit of live applications reached; using the published rules" });
  }
  if (path.startsWith("/api/tasks/")) return runTask(env, now, path.split("/").pop(), body);
  if (path === "/api/change-review") {
    const [status, out] = await cr.review(env, now, request, body, env.JWKS_FETCH || fetch);
    return json(out, status);
  }
  if (path === "/api/underwrite") {
    const [status, out] = await uw.underwrite(db, now, body);
    return json(out, status);
  }
  if (path === "/api/onboard") {
    const [status, out] = await ob.onboard(db, now, body);
    return json(out, status);
  }
  if ((m = /^\/api\/underwriting\/(U-[0-9a-f]{16})\/review$/.exec(path))) {
    const [status, out] = await uw.review(db, now, m[1], body);
    return json(out, status);
  }

  if (path === "/api/policies/open") {
    const [status, out] = await sv.open(db, now, body);
    return json(out, status);
  }
  if (path === "/api/account/change") {
    const [status, out] = await sv.change(db, now, body);
    return json(out, status);
  }
  if (path === "/api/account/message") {
    const [status, out] = await sv.message(env, now, body, decideTask);
    return json(out, status);
  }
  if (path === "/api/account/review") {
    const [status, out] = await sv.review(db, now, body);
    return json(out, status);
  }
  const claimRoutes = { "/api/claims": cl.submit, "/api/claims/open": cl.open, "/api/claims/review-case": cl.reviewCase,
    "/api/claims/review": cl.review, "/api/account/cancel": cz.cancel, "/api/account/demo-time": cz.demoTime,
    "/api/account/arrears": cz.arrears };
  if (claimRoutes[path]) {
    const [status, out] = await claimRoutes[path](db, now, body);
    return json(out, status);
  }
  return json({ error: "not found" }, 404);
}

export async function handle(request, env, now = new Date()) {
  const headers = cors(request);
  if (request.method === "OPTIONS") return new Response(null, { status: 204, headers });
  let response;
  try {
    response = await route(request, env, now);
  } catch (e) {
    response = json({ error: "Something went wrong. Please try again." }, 500);
  }
  for (const [k, v] of Object.entries(headers)) response.headers.set(k, v);
  return response;
}

// Nightly clean-up: visitor records are deleted after 90 days; old salts and counters go too.
export async function cleanUp(env, now = new Date()) {
  const db = env.DB, cutoff = new Date(now.getTime() - LIMITS.policyDays * 86400000).toISOString();
  await db.prepare("DELETE FROM policies WHERE expires < ?").bind(now.toISOString()).run();
  // Every record of a visitor's case goes after 90 days (section 11 privacy check). The nightly back office keeps only
  // the anonymised book; AI recordings hold condition codes and message labels keyed by a hash, never the words typed.
  for (const table of ["claims", "underwriting", "onboarding", "contacts", "policy_changes", "closures", "decisions"]) {
    await db.prepare(`DELETE FROM ${table} WHERE at < ?`).bind(cutoff).run();
  }
  await db.prepare("DELETE FROM claim_attempts WHERE day < ?").bind(store.today(now)).run();
  await db.prepare("DELETE FROM visitor_days WHERE day < ?").bind(store.today(new Date(now.getTime() - 2 * 86400000))).run();
  await db.prepare("DELETE FROM applications WHERE created < ?").bind(cutoff).run();
  await db.prepare("DELETE FROM sign_in_attempts WHERE day < ?").bind(store.today(now)).run();
  await db.prepare("DELETE FROM settings WHERE key LIKE 'salt:%' AND key < ?").bind(`salt:${store.today(now)}`).run();
}

export default {
  fetch: (request, env) => handle(request, env),
  // 03:17 UTC: clear old visitor records, then check the back office's night (it publishes by about 02:30).
  scheduled: (event, env, ctx) => ctx.waitUntil(cleanUp(env).finally(() => ops.checkNight(env)).finally(() => analytics.writeCommentary(env))),
};
