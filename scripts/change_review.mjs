// Larkfield Life change reviewer, the workflow side (build plan section 12). Run by .github/workflows/change-review.yml
// after the tests finish on a proposed change. It gathers the change from GitHub, applies the published rules
// (gateway/src/change-rules.js), asks the gateway's two models (proving who it is with GitHub's signed identity token,
// no stored secret), then merges the change and republishes the site, or labels it for David. Every review is
// published on the How it's run page.
//
// Environment: GITHUB_TOKEN, GITHUB_REPOSITORY, PR_NUMBER, MODE (review | dry_run | replay), and the
// ACTIONS_ID_TOKEN_REQUEST_URL / _TOKEN that GitHub provides when the job has id-token: write.
import { readFileSync } from "node:fs";

import * as CR from "../gateway/src/change-rules.js";

const repo = process.env.GITHUB_REPOSITORY || "DavidALADE/lifeinsurance";
const number = parseInt(process.env.PR_NUMBER || "", 10);
const mode = process.env.MODE || "review";
const GATEWAY = process.env.GATEWAY_URL || JSON.parse(readFileSync(new URL("../site/data/gateway.json", import.meta.url), "utf8")).url;
const API = process.env.GITHUB_API_URL || "https://api.github.com";
const PAGE = "https://lifeinsurance.davidalade.com/how-its-run.html#changes";
const OWN_JOB = "review";
const UA = "larkfield-change-reviewer";

async function gh(path, { method = "GET", body, accept = "application/vnd.github+json" } = {}) {
  const r = await fetch(`${API}${path}`, { method, headers: { authorization: `Bearer ${process.env.GITHUB_TOKEN}`,
    accept, "user-agent": UA, "x-github-api-version": "2022-11-28", ...(body ? { "content-type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined });
  if (!r.ok) throw new Error(`${method} ${path}: ${r.status} ${(await r.text()).slice(0, 300)}`);
  return accept.endsWith("diff") ? r.text() : r.status === 204 ? null : r.json();
}
async function pages(path) {
  const out = [];
  for (let page = 1; page <= 10; page++) {
    const batch = await gh(`${path}${path.includes("?") ? "&" : "?"}per_page=100&page=${page}`);
    const items = Array.isArray(batch) ? batch : batch.check_runs;
    out.push(...items);
    if (items.length < 100) break;
  }
  return out;
}
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

async function identityToken() {
  const url = process.env.ACTIONS_ID_TOKEN_REQUEST_URL, t = process.env.ACTIONS_ID_TOKEN_REQUEST_TOKEN;
  if (!url || !t) throw new Error("no GitHub identity token: the job needs permissions id-token: write");
  const r = await fetch(`${url}&audience=larkfield-gateway`, { headers: { authorization: `Bearer ${t}`, "user-agent": UA } });
  return (await r.json()).value;
}

function comment(sha, res, extra = []) {
  const v = res.verdict === "approve" ? "Approved by the automated reviewer" : "Sent to David";
  const rows = res.rules.map((r) => `| ${r.passed ? "Pass" : "Fail"} | ${r.check} | ${String(r.detail || "").replace(/\|/g, "/").slice(0, 160)} |`);
  const models = [];
  if (res.staff) models.push(`- **Reviewer (${res.models.staff}):** ${res.staff.approve ? "approve" : "not approved"}. ${res.staff.summary}${res.staff.concerns.length ? ` Concerns: ${res.staff.concerns.join("; ")}` : ""}`);
  if (res.checker) models.push(`- **Checker (${res.models.checker}):** ${res.checker.agrees ? "agrees" : "disagrees"}.${res.checker.issues.length ? ` ${res.checker.issues.join("; ")}` : ""}`);
  if (!models.length) models.push(`- Models: ${res.ai}`);
  return [`<!-- change-review:${sha} -->`, `**${v}${mode === "review" ? "" : " (dry run, nothing merged)"}.** ${res.reason}`, "",
    "| | Rule | Detail |", "| --- | --- | --- |", ...rows, "", ...models, ...extra, "",
    `Review ${res.id}, reviewer ${res.version}. All reviews: ${PAGE}`].join("\n");
}

async function main() {
  if (!Number.isInteger(number)) { console.log("No pull request (a change from a fork, or a run on main): nothing to review."); return; }
  let pr = await gh(`/repos/${repo}/pulls/${number}`);
  for (let i = 0; i < 5 && pr.mergeable_state === "unknown"; i++) { await sleep(3000); pr = await gh(`/repos/${repo}/pulls/${number}`); }
  const sha = pr.head.sha;
  const replay = mode === "replay";
  const files = await pages(`/repos/${repo}/pulls/${number}/files`);
  const diff = await gh(`/repos/${repo}/pulls/${number}`, { accept: "application/vnd.github.diff" });
  const checks = (await pages(`/repos/${repo}/commits/${sha}/check-runs`)).filter((c) => c.name !== OWN_JOB)
    .map((c) => ({ name: c.name, status: c.status, conclusion: c.conclusion }));
  if (!replay && checks.some((c) => c.status !== "completed")) { console.log("Other checks still running; the last to finish starts the review."); return; }
  if (mode === "review") {
    const done = (await pages(`/repos/${repo}/issues/${number}/comments`)).some((c) => (c.body || "").includes(`<!-- change-review:${sha} -->`));
    if (done) { console.log(`Already reviewed at ${sha}.`); return; }
  }
  const rules = CR.rules({ pr, files, checks, diff, replay });
  const r = await fetch(`${GATEWAY}/api/change-review`, { method: "POST", headers: { "content-type": "application/json",
    authorization: `Bearer ${await identityToken()}`, "user-agent": UA },
  body: JSON.stringify({ pr: { number, title: pr.title, body: pr.body || "", head_sha: sha, author: pr.user && pr.user.login,
    head_repo: pr.head.repo && pr.head.repo.full_name, base_repo: pr.base.repo.full_name, base_ref: pr.base.ref },
  files: files.map((f) => ({ filename: f.filename, status: f.status })), diff: diff.slice(0, CR.LIMITS.maxDiffChars + 1),
  rules, dry_run: mode === "dry_run", replay }) });
  const res = await r.json();
  if (!r.ok) throw new Error(`gateway: ${r.status} ${JSON.stringify(res)}`);
  console.log(JSON.stringify({ pr: number, verdict: res.verdict, reason: res.reason }, null, 1));
  if (replay) return;

  const extra = [];
  if (mode === "review" && res.verdict === "approve") {
    const now = await gh(`/repos/${repo}/pulls/${number}`);
    if (now.head.sha !== sha) { console.log("The change was updated during the review; the new version is reviewed separately."); return; }
    await gh(`/repos/${repo}/pulls/${number}/merge`, { method: "PUT",
      body: { merge_method: "squash", sha, commit_title: `${pr.title} (#${number})`, commit_message: `Approved by the automated change reviewer (${res.id}).` } });
    // A merge made by a workflow doesn't start other workflows, so publish the site explicitly.
    await gh(`/repos/${repo}/actions/workflows/site.yml/dispatches`, { method: "POST", body: { ref: "main" } });
    extra.push("", "Merged and the website republished.");
    if (files.some((f) => f.filename.startsWith("gateway/src/"))) {
      extra.push("The AI gateway changed: its Worker needs redeploying, which is still a separate step.");
      await gh(`/repos/${repo}/issues/${number}/labels`, { method: "POST", body: { labels: ["needs-worker-deploy"] } });
    }
  } else if (mode === "review") {
    await gh(`/repos/${repo}/issues/${number}/labels`, { method: "POST", body: { labels: ["needs-david"] } });
  }
  await gh(`/repos/${repo}/issues/${number}/comments`, { method: "POST", body: { body: comment(sha, res, extra) } });
}

main().catch((e) => { console.error(e.message || e); process.exit(1); });
