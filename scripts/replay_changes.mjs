// Replays the change reviewer's rules on past changes (build plan section 12). Read-only: no model runs, nothing is
// merged or posted. Usage: node scripts/replay_changes.mjs [first] [last]   (GITHUB_TOKEN optional, for rate limits)
import * as CR from "../gateway/src/change-rules.js";

const repo = "DavidALADE/lifeinsurance";
const [first, last] = [parseInt(process.argv[2] || "1", 10), parseInt(process.argv[3] || "15", 10)];
const headers = { "user-agent": "larkfield-change-replay", ...(process.env.GITHUB_TOKEN ? { authorization: `Bearer ${process.env.GITHUB_TOKEN}` } : {}) };
const get = async (p, accept = "application/vnd.github+json") => {
  const r = await fetch(`https://api.github.com/repos/${repo}${p}`, { headers: { ...headers, accept } });
  if (!r.ok) throw new Error(`${p}: ${r.status}`);
  return accept.endsWith("diff") ? r.text() : r.json();
};
const ASK = "## Asked\n\n(replay: assume the change was asked for)\n\n## New decisions\n\nNone";

for (let n = first; n <= last; n++) {
  const pr = await get(`/pulls/${n}`);
  const files = await get(`/pulls/${n}/files?per_page=100`);
  const diff = await get(`/pulls/${n}`, "application/vnd.github.diff");
  // Past changes predate the template, so the stated-ask rules are assumed to pass; every other rule is applied.
  const fails = CR.rules({ pr: { ...pr, body: ASK }, files, checks: [], diff, replay: true }).filter((r) => !r.passed);
  console.log(`#${n} ${fails.length ? "owner" : "models"}: ${pr.title}`);
  for (const f of fails) console.log(`    ${f.check}: ${f.detail}`);
}
