// Section 12, end to end: the reviewer workflow's script (scripts/change_review.mjs) against a stand-in GitHub and the
// real gateway handler with fake models. A routine change is merged and the site republished; a protected change is
// labelled for David and never merged; a dry run never merges.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { createServer } from "node:http";
import { test } from "node:test";

import { handle } from "../src/index.js";
import { OIDC } from "../src/oidc.js";
import { env } from "./fakes.js";

const b64 = (x) => Buffer.from(typeof x === "string" ? x : JSON.stringify(x)).toString("base64url");
const pair = await crypto.subtle.generateKey({ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]),
  hash: "SHA-256" }, true, ["sign", "verify"]);
const jwk = { ...(await crypto.subtle.exportKey("jwk", pair.publicKey)), kid: "wf" };
async function token() {
  const t = Math.floor(Date.now() / 1000);
  const head = b64({ alg: "RS256", kid: "wf" });
  const body = b64({ iss: OIDC.issuer, aud: OIDC.audience, repository: OIDC.repository, job_workflow_ref: OIDC.workflowRef, nbf: t - 5, exp: t + 300 });
  const sig = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", pair.privateKey, new TextEncoder().encode(`${head}.${body}`));
  return `${head}.${body}.${Buffer.from(sig).toString("base64url")}`;
}

const R = "DavidALADE/lifeinsurance";
const BODY = "## Asked\n\n> David: please fix the typo \"recieve\" on the help page.\n\n## New decisions\n\nNone\n";
const APPROVE = { approve: true, does_only_what_was_asked: true, new_decision: false, customer_promise_changed: false,
  tests_weakened: false, summary: "Fixes a typo on the help page.", concerns: [] };

async function run({ files, mode = "review", ai = { staff: APPROVE, checker: { agrees: true, issues: [] } } }) {
  const e = env(ai);
  e.JWKS_FETCH = async () => new Response(JSON.stringify({ keys: [jwk] }));
  const sha = "b".repeat(40);
  const pr = { number: 30, title: "Fix a typo on the help page", body: BODY, state: "open", draft: false, labels: [], mergeable_state: "clean",
    user: { login: "DavidALADE" }, head: { sha, repo: { full_name: R } }, base: { ref: "main", repo: { full_name: R } } };
  const diff = files.map((f) => `diff --git a/${f.filename} b/${f.filename}\n-recieve\n+receive`).join("\n");
  const log = [];
  const server = createServer(async (req, res) => {
    const chunks = []; for await (const c of req) chunks.push(c);
    const text = Buffer.concat(chunks).toString();
    const url = new URL(req.url, "http://x"), p = url.pathname;
    const send = (status, body) => { res.writeHead(status, { "content-type": "application/json" }); res.end(body === undefined ? "" : JSON.stringify(body)); };
    log.push(`${req.method} ${p}`);
    if (p === "/oidc") return send(200, { value: await token() });
    if (p === "/api/change-review") {
      const r = await handle(new Request("https://gateway.test/api/change-review", { method: "POST", headers: req.headers, body: text }), e, new Date());
      res.writeHead(r.status, { "content-type": "application/json" }); return res.end(await r.text());
    }
    if (p === `/repos/${R}/pulls/30` && req.method === "GET") {
      if ((req.headers.accept || "").endsWith("diff")) { res.writeHead(200); return res.end(diff); }
      return send(200, pr);
    }
    if (p === `/repos/${R}/pulls/30/files`) return send(200, files);
    if (p === `/repos/${R}/commits/${sha}/check-runs`) return send(200, { check_runs: [{ name: "test", status: "completed", conclusion: "success" },
      { name: "review", status: "in_progress", conclusion: null }] });
    if (p === `/repos/${R}/issues/30/comments` && req.method === "GET") return send(200, []);
    if (req.method !== "GET") { log.push(text); return send(p.endsWith("dispatches") ? 204 : 200, p.endsWith("dispatches") ? undefined : {}); }
    send(404, { message: "not found" });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const child = spawn(process.execPath, [new URL("../../scripts/change_review.mjs", import.meta.url).pathname], { env: { ...process.env,
    GITHUB_TOKEN: "t", GITHUB_REPOSITORY: R, PR_NUMBER: "30", MODE: mode, GITHUB_API_URL: base, GATEWAY_URL: base,
    ACTIONS_ID_TOKEN_REQUEST_URL: `${base}/oidc?x=1`, ACTIONS_ID_TOKEN_REQUEST_TOKEN: "r" } });
  let out = ""; child.stdout.on("data", (d) => (out += d)); child.stderr.on("data", (d) => (out += d));
  const code = await new Promise((r) => child.on("close", r));
  server.close();
  return { code, out, log: log.join("\n"), e };
}

test("a routine change is merged by the reviewer and the website republished", async () => {
  const r = await run({ files: [{ filename: "site/help.html", status: "modified" }] });
  assert.equal(r.code, 0, r.out);
  assert.match(r.log, /PUT \/repos\/DavidALADE\/lifeinsurance\/pulls\/30\/merge/);
  assert.match(r.log, /"sha":"b{40}"/, "merges exactly the version reviewed");
  assert.match(r.log, /POST \/repos\/DavidALADE\/lifeinsurance\/actions\/workflows\/site\.yml\/dispatches/);
  assert.match(r.log, /Approved by the automated reviewer/);
  assert.doesNotMatch(r.log, /needs-david/);
});

test("a protected change is labelled for David and never merged, and no AI is spent on it", async () => {
  const r = await run({ files: [{ filename: "site/js/rating.js", status: "modified" }] });
  assert.equal(r.code, 0, r.out);
  assert.doesNotMatch(r.log, /\/merge/);
  assert.match(r.log, /needs-david/);
  assert.match(r.log, /Sent to David/);
  assert.equal(r.e.AI.calls.length, 0);
});

test("models that disagree send the change to David; a dry run never merges", async () => {
  const r = await run({ files: [{ filename: "site/help.html", status: "modified" }], ai: { staff: APPROVE, checker: { agrees: false, issues: ["unrelated change"] } } });
  assert.doesNotMatch(r.log, /\/merge/);
  assert.match(r.log, /needs-david/);
  const d = await run({ files: [{ filename: "site/help.html", status: "modified" }], mode: "dry_run" });
  assert.doesNotMatch(d.log, /\/merge/);
  assert.doesNotMatch(d.log, /labels/);
  assert.match(d.log, /dry run, nothing merged/);
});
