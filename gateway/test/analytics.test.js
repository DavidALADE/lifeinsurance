// Section 16: the checked monthly commentary and the live website's daily totals.
import assert from "node:assert/strict";
import { test } from "node:test";

import { checkCommentary, writeCommentary } from "../src/analytics.js";
import { handle } from "../src/index.js";
import { env, req } from "./fakes.js";

const dictionary = [
  { id: "applications", unit: "count" }, { id: "in_force", unit: "count" }, { id: "premiums_collected_gbp", unit: "gbp" },
  { id: "first_time_collection_rate", unit: "share" }, { id: "solvency_ratio", unit: "ratio" }, { id: "complaints_opened", unit: "count" },
];
const rows = [
  { month: "M2027-02", applications: 50, in_force: 61, premiums_collected_gbp: 9120.4, first_time_collection_rate: 0.9836, solvency_ratio: 6.092, complaints_opened: 3 },
  { month: "M2027-03", applications: 50, in_force: 95, premiums_collected_gbp: 14830.77, first_time_collection_rate: 0.9895, solvency_ratio: 6.264, complaints_opened: 4 },
];
const data = { rows, dictionary, totals: { months: 3 }, commentary_rules: "In M2027-03 the company received 50 applications." };
const served = (body, status = 200) => async () => new Response(JSON.stringify(body), { status });
const at = new Date("2026-12-21T03:17:00Z");

test("section 16: a number not in the dataset fails the commentary rule; figures in any sensible rounding pass", () => {
  assert.equal(checkCommentary("In M2027-03 policies in force rose from 61 to 95; premiums were £14,831, 99.0% first time; solvency 6.26, above 1.5.",
    rows, dictionary).passed, true);
  const bad = checkCommentary("Solvency fell to 5.9 and premiums were £15,000.", rows, dictionary);
  assert.equal(bad.passed, false);
  assert.deepEqual(bad.unknown_numbers, ["5.9", "£15,000"]);
});

test("section 16: Gemma's draft is published only when the number rule and the checker both pass", async () => {
  const good = "In M2027-03 policies in force rose from 61 to 95 and 99.0% of Direct Debits were collected first time. Solvency was 6.26, well above the floor of 1.5.";
  const e = env({ staff: { commentary: good }, checker: { agrees: true, issues: [] } });
  const r = await writeCommentary(e, at, served(data));
  assert.equal(r.source, "ai");
  assert.equal(r.text, good);
  // Only company-level figures go to the models.
  assert.ok(!JSON.stringify(e.AI.calls.map((c) => c.body)).includes("V-"));
  const body = await (await handle(req("/api/analytics"), e)).json();
  assert.equal(body.commentary.source, "ai");
  assert.equal(body.commentary.month, "M2027-03");
});

test("section 16: a planted wrong number stops the draft before the checker; the rules commentary is shown instead", async () => {
  const e = env({ staff: { commentary: "Solvency fell to 4.1 this month." }, checker: { agrees: true, issues: [] } });
  const r = await writeCommentary(e, at, served(data));
  assert.equal(r.source, "rules");
  assert.equal(r.text, data.commentary_rules);
  assert.deepEqual(r.number_check.unknown_numbers, ["4.1"]);
  assert.equal(r.rejected, "Solvency fell to 4.1 this month.");
  assert.equal(e.AI.calls.filter((c) => c.role === "checker").length, 0);
});

test("section 16: when the checker disagrees, or live AI is off, the rules commentary is shown", async () => {
  const e = env({ staff: { commentary: "Solvency was 6.26." }, checker: { agrees: false, issues: ["Leaves out complaints rising from 3 to 4"] } });
  const r = await writeCommentary(e, at, served(data));
  assert.equal(r.source, "rules");
  assert.deepEqual(r.checker.issues, ["Leaves out complaints rising from 3 to 4"]);
  const off = env({ staff: { commentary: "x" }, checker: { agrees: true } });
  await off.DB.prepare("UPDATE settings SET value = 'off' WHERE key = 'live_ai'").run();
  const r2 = await writeCommentary(off, at, served(data));
  assert.equal(r2.source, "rules");
  assert.equal(off.AI.calls.length, 0);
  assert.equal((await writeCommentary(off, at, served({}, 404))).written, false);
});

test("section 16: the live website's activity is published as daily totals with no ids", async () => {
  const e = env({});
  await e.DB.prepare(`INSERT INTO usage (day, neurons, ai_calls) VALUES ('2026-12-20', 73.4, 2)`).run();
  await e.DB.prepare(`INSERT INTO decisions (id, at, task, source, reason, models, input_hash, output, neurons)
    VALUES ('D-1', '2026-12-20T10:00:00Z', 'triage_contact', 'ai', 'x', '{}', 'h', '{}', 40)`).run();
  const body = await (await handle(req("/api/analytics"), e)).json();
  assert.equal(body.commentary, null);
  assert.deepEqual(body.live.days, [{ day: "2026-12-20", applications: 0, accepted: 0, declined: 0, postponed: 0, policies_issued: 0,
    messages: 0, complaints: 0, claims: 0, endings: 0, decisions: 1, decisions_ai: 1, decisions_rules: 0, decisions_recording: 0,
    ai_calls: 2, ai_units: 73.4 }]);
  assert.equal(body.live.cost_gbp, 0);
  assert.ok(!JSON.stringify(body).includes("D-1"));
});
