// Section 8: the overnight checks of the back office's nightly results.
import assert from "node:assert/strict";
import { test } from "node:test";

import { checkNight } from "../src/ops.js";
import { handle } from "../src/index.js";
import { env, req } from "./fakes.js";

const report = (date, over = {}) => ({
  date, night: 3, simulated_month: "M2027-03", solvency_ratio: 4.2, own_funds_gbp: 1e6,
  book: { synthetic_policies: 120, visitor_policies: 2, in_force: 100 },
  risk: { alerts: [{ severity: "medium", area: "fairness:region", finding: "Adverse outcomes differ by region" }] },
  audit: { cases_replayed: 5, findings: [] }, intake: { export_ok: true, kept: 2 }, ledger: { verified: true, entries: 900 },
  summary: { gates: { A: { passed: true, failure_count: 0 }, B: { status: "not_yet_assessable" } } }, ...over,
});
const served = (body, status = 200) => async () => new Response(JSON.stringify(body), { status });
const list = async (e) => (await (await handle(req("/api/ops/checks"), e)).json());
const at = (d) => new Date(`${d}T03:17:00Z`);

test("a clean night passes the rules and gets the checker's review; nights in a row are counted", async () => {
  const e = env({ checker: { agrees: true, concerns: ["Regional difference in outcomes"], summary: "Fit to publish." } });
  for (const d of ["2026-12-19", "2026-12-20", "2026-12-21"]) {
    const r = await checkNight(e, at(d), served(report(d)));
    assert.equal(r.ok, true);
    assert.equal(r.checker.ran, true);
  }
  const body = await list(e);
  assert.equal(body.unattended_nights_in_a_row, 3);
  assert.equal(body.nights[0].checker.summary, "Fit to publish.");
  // Only company-level figures go to the model.
  const sent = JSON.stringify(e.AI.calls[0].body);
  assert.ok(sent.includes("solvency_ratio") && !sent.includes("V-"));
});

test("a missed night, low solvency or a failed gate breaks the run of clean nights", async () => {
  const e = env({ checker: { agrees: false, concerns: [], summary: "Solvency below appetite." } });
  await checkNight(e, at("2026-12-19"), served(report("2026-12-19")));
  const stale = await checkNight(e, at("2026-12-20"), served(report("2026-12-19")));
  assert.deepEqual(stale.rules.filter((c) => !c.passed).map((c) => c.check), ["ran_tonight"]);
  assert.equal((await list(e)).unattended_nights_in_a_row, 0);
  const low = await checkNight(e, at("2026-12-21"), served(report("2026-12-21", { solvency_ratio: 1.2 })));
  assert.ok(low.rules.find((c) => c.check === "solvency_above_appetite").passed === false);
  const gone = await checkNight(e, at("2026-12-22"), served({}, 404));
  assert.equal(gone.ok, false);
  assert.equal(gone.checker.ran, false);
});

test("with live AI off, the rules still run and the checker says why it didn't", async () => {
  const e = env({ checker: { agrees: true, concerns: [], summary: "x" } });
  await e.DB.prepare("UPDATE settings SET value = 'off' WHERE key = 'live_ai'").run();
  const r = await checkNight(e, at("2026-12-19"), served(report("2026-12-19")));
  assert.equal(r.ok, true);
  assert.deepEqual(r.checker, { ran: false, reason: "live AI switched off" });
  assert.equal(e.AI.calls.length, 0);
});

const collections = (over = {}) => ({
  month: { month: "M2027-03", items: 120, collected_first_time_rate: 0.99, unpaid: 1, unpaid_by_reason: { "Refer to payer": 1 },
    arrears: { policies: 1, gbp: 30.77 }, lapses: 0, suspense: { items: 0, gbp: 0 },
    reconciliation: { bank_lines: 6, explained: [{ line: 4, action: "post_expense" }], unexplained: [] },
    close: { status: "closed", failed: [] } },
  close_pack: { status: "closed", failed: [] }, balances: { bank_gbp: 100.5, books_gbp: 100.5 },
  statement_this_month: [{ line: 3, reference: "LKFV-00ab-202703" }],
  planted_problems: { planted: 3, handled_right: 3, parked_safely: 0, wrong: 0 }, ...over,
});

test("section 13: the books must close and equal the bank; the checker gets totals only", async () => {
  const e = env({ checker: { agrees: true, concerns: [], summary: "Books closed." } });
  const ok = await checkNight(e, at("2026-12-19"), served(report("2026-12-19", { collections: collections() })));
  assert.equal(ok.ok, true);
  assert.deepEqual(ok.rules.slice(-2).map((c) => [c.check, c.passed]), [["books_closed", true], ["bank_equals_books", true]]);
  const sent = JSON.stringify(e.AI.calls[0].body);
  assert.ok(sent.includes("collected_first_time_rate") && !sent.includes("LKFV-"));
  const off = await checkNight(e, at("2026-12-20"), served(report("2026-12-20", { collections: collections({
    close_pack: { status: "needs_sign_off", failed: ["bank_reconciled"] }, balances: { bank_gbp: 100.5, books_gbp: 131.67 } }) })));
  assert.deepEqual(off.rules.filter((c) => !c.passed).map((c) => c.check), ["books_closed", "bank_equals_books"]);
});
