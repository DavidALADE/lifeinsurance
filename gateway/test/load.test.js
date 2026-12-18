// Section 11 load check: a viral spike. Thousands of visitors at once, each from a different address, all asking for
// live AI. The daily cap must hold (reserved before every call, so parallel calls can't overshoot), every request must
// still get an answer, and once the cap is reached the published rules answer at no cost.
import assert from "node:assert/strict";
import { test } from "node:test";

import { LIMITS } from "../src/config.js";
import { handle } from "../src/index.js";
import { env, req } from "./fakes.js";

const NOW = new Date("2027-03-01T10:00:00Z");
const call = async (e, path, body, ip) => {
  const r = await handle(req(path, { method: "POST", body, ip }), e, NOW);
  return { status: r.status, body: await r.json() };
};

test("a viral spike: 1,500 visitors at once can't take live AI past the daily cap, and everyone still gets an answer", async (t) => {
  // Each AI answer arrives after a random delay, so hundreds of calls are in flight together.
  const answers = { staff: { conditions: [{ code: "ASTHMA", controlled: true, years_since_diagnosis: 2 }], unclear: false }, checker: { agrees: true, issues: [] } };
  const e = env(answers);
  const run = e.AI.run.bind(e.AI);
  e.AI.run = async (model, body) => { await new Promise((r) => setTimeout(r, Math.random() * 5)); return run(model, body); };

  const visitors = 1500, readsEach = 4;
  const results = await Promise.all(Array.from({ length: visitors }, async (_, v) => {
    const ip = `198.51.${(v >> 8) & 255}.${v & 255}`;
    const app = await call(e, "/api/applications", {}, ip);
    const out = [];
    for (let i = 0; i < readsEach; i++) {
      out.push(await call(e, "/api/tasks/read_health_answer",
        { application_id: app.body.application_id, input: { text: `Asthma since ${2000 + (v % 20)}, inhaler ${i + 1} times a week (visitor ${v})` } }, ip));
    }
    return out;
  }));
  const all = results.flat();
  assert.equal(all.length, visitors * readsEach);
  assert.ok(all.every((r) => r.status === 200), "every request answered");
  assert.ok(all.every((r) => r.body.result.conditions.some((c) => c.code === "ASTHMA")), "AI or rules, the answer is right");
  const usage = e.DB.raw.prepare("SELECT neurons, ai_calls FROM usage").get();
  assert.ok(usage.neurons <= LIMITS.dailyNeuronCap, `neurons ${usage.neurons} over the cap`);
  const bySource = all.reduce((m, r) => ({ ...m, [r.body.source]: (m[r.body.source] || 0) + 1 }), {});
  assert.ok(bySource.ai > 0 && bySource.rules > bySource.ai, JSON.stringify(bySource));
  t.diagnostic(`spike: ${all.length} readings, ${JSON.stringify(bySource)}, ${usage.ai_calls} AI calls, ${Math.round(usage.neurons)} of ${LIMITS.dailyNeuronCap} units`);
});

test("one visitor with one address gets 3 live applications a day; the rest are answered by the rules", async () => {
  const e = env({ staff: { conditions: [], unclear: false }, checker: { agrees: true, issues: [] } });
  const apps = [];
  for (let i = 0; i < 10; i++) apps.push((await call(e, "/api/applications", {}, "203.0.113.9")).body);
  assert.equal(apps.filter((a) => a.live).length, LIMITS.applicationsPerVisitorPerDay);
});

test("1,000 readers of How it's run cost the database one read of each summary, not 1,000", async () => {
  const e = env({});
  let queries = 0;
  const prepare = e.DB.prepare;
  e.DB.prepare = (sql) => { queries++; return prepare(sql); };
  const get = (path) => handle(req(path), e, NOW).then((r) => { assert.equal(r.status, 200); return r; });
  for (const path of ["/api/feed?limit=100", "/api/usage", "/api/ops/checks", "/api/closures/summary"]) await get(path);
  const first = queries;
  const replies = await Promise.all(Array.from({ length: 1000 }, (_, i) =>
    get(["/api/feed?limit=100", "/api/usage", "/api/ops/checks", "/api/closures/summary"][i % 4])));
  assert.equal(queries, first, "served from the 15-second cache");
  assert.equal(replies[0].headers.get("cache-control"), "public, max-age=15");
});
