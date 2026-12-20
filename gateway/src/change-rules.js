// Larkfield Life change reviewer, the rules (build plan section 12). Pure functions shared by the reviewer workflow
// (scripts/change_review.mjs) and the gateway (src/change-review.js), so both apply the same rules.
//
// A proposed change (pull request) merges without David only if every rule passes AND two AI models from different
// vendors agree it does only what was asked. These rules come first and no model can override them.

export const REVIEWER_VERSION = "1.0.0";

// Files whose change is always David's decision. Each entry: [pattern, what it is].
export const PROTECTED = [
  // Prices
  [/^site\/data\/rating-basis\.json$/, "prices"], [/^site\/js\/(rating|basis)\.js$/, "prices"],
  [/^engine\/insurer\/agents\/(pricing|standard_lives|actuarial)\.py$/, "prices"], [/^engine\/insurer\/data\//, "prices"],
  [/^scripts\/build_basis\.py$/, "prices"],
  // Who gets cover
  [/^site\/js\/(underwriting|health-reading)\.js$/, "underwriting rules"],
  [/^engine\/insurer\/agents\/(underwriting|medical_intake)\.py$/, "underwriting rules"],
  [/^engine\/insurer\/limits\.py$/, "underwriting and sign-off limits"],
  [/^tests\/fixtures\/scripted_applications\.json$/, "underwriting rules"],
  // Claims
  [/^site\/js\/claims\.js$/, "claims rules"], [/^engine\/insurer\/agents\/claims\.py$/, "claims rules"],
  [/^docs\/ombudsman-test-set\.md$/, "claims rules"],
  // Legal wording and what customers are promised
  [/^site\/privacy\.html$/, "legal wording"], [/^site\/js\/documents\.js$/, "legal wording (policy documents)"],
  [/^(LICENSE|SECURITY\.md)$/, "legal wording"],
  [/^site\/js\/(customer-service|servicing|closure|onboarding)\.js$/, "what customers are told or promised"],
  [/^engine\/insurer\/agents\/(customer_service|onboarding)\.py$/, "what customers are told or promised"],
  [/^gateway\/src\/tasks\.js$/, "AI instructions (what the AI decides and tells customers)"],
  // Money and limits
  [/^gateway\/src\/config\.js$/, "AI budget and limits"], [/^gateway\/wrangler\.toml$/, "AI budget and limits"],
  [/^gateway\/migrations\//, "database changes (need a manual step)"],
  // What published figures mean (section 16)
  [/^engine\/insurer\/analytics\.py$/, "published measures (what a figure means)"],
  [/^gateway\/src\/analytics\.js$/, "AI instructions (the published monthly commentary)"],
  // The reviewer itself
  [/^\.github\//, "workflows and the reviewer itself"],
  [/^gateway\/src\/(change-rules|change-review|oidc)\.js$/, "the reviewer itself"], [/^scripts\/change_review\.mjs$/, "the reviewer itself"],
];

export const LIMITS = { maxDiffChars: 12000, maxFiles: 30, reviewsPerDay: 10 };
export const HOLD_LABELS = ["hold", "needs-david"];
const TEST_FILE = /(^|\/)(tests?|test)\/|\.test\.js$|(^|\/)test_[^/]*\.py$/;

export function protectedReason(path) {
  const hit = PROTECTED.find(([re]) => re.test(path));
  return hit ? hit[1] : null;
}

// The two sections every change states (see .github/pull_request_template.md).
export function section(body, heading) {
  const lines = String(body || "").replace(/<!--[\s\S]*?-->/g, "").split(/\r?\n/);
  const start = lines.findIndex((l) => l.trim().toLowerCase() === `## ${heading}`.toLowerCase());
  if (start < 0) return null;
  const out = [];
  for (const l of lines.slice(start + 1)) { if (/^##\s/.test(l)) break; out.push(l); }
  return out.join("\n").trim();
}
export const ask = (body) => section(body, "Asked");
export const newDecisions = (body) => section(body, "New decisions");

// A banner removed from any page: the demo banner is a legal requirement (FSMA s.24), whatever file it's in.
function removesBanner(diff) {
  return String(diff || "").split("\n").some((l) => l.startsWith("-") && !l.startsWith("---") && /demo-banner/.test(l));
}

// pr: GitHub's pull request object. files: [{filename, status}]. checks: [{name, status, conclusion}] for the head
// commit, without the reviewer's own. Returns [{check, passed, detail}].
export function rules({ pr, files, checks, diff, replay = false }) {
  const out = [];
  const add = (check, passed, detail = "") => out.push({ check, passed: !!passed, detail });
  const sameRepo = pr.head && pr.base && pr.head.repo && pr.head.repo.full_name === pr.base.repo.full_name;
  add("From this repository, not an outside contributor", sameRepo, sameRepo ? "" : "changes from forks always go to David");
  add("Proposed to the main branch", pr.base && pr.base.ref === "main");
  if (!replay) {
    add("Still open and ready", pr.state === "open" && !pr.draft, pr.draft ? "draft" : pr.state);
    const labels = (pr.labels || []).map((l) => l.name);
    const held = labels.filter((l) => HOLD_LABELS.includes(l));
    add("Not held", held.length === 0, held.join(", "));
    const unfinished = checks.filter((c) => c.status !== "completed").map((c) => c.name);
    const red = checks.filter((c) => c.status === "completed" && !["success", "skipped", "neutral"].includes(c.conclusion))
      .map((c) => `${c.name}: ${c.conclusion}`);
    add("Every check passed", checks.some((c) => c.conclusion === "success") && !unfinished.length && !red.length,
      [...red, ...unfinished.map((n) => `${n}: still running`)].join("; "));
    add("Merges cleanly", pr.mergeable_state === "clean", pr.mergeable_state || "unknown");
  }
  const size = String(diff || "").length;
  add("Small enough to review", size <= LIMITS.maxDiffChars && files.length <= LIMITS.maxFiles,
    `${size} characters, ${files.length} files (limits ${LIMITS.maxDiffChars}, ${LIMITS.maxFiles})`);
  const prot = files.map((f) => [f.filename, protectedReason(f.filename)]).filter(([, r]) => r);
  add("Touches no protected file", prot.length === 0, prot.map(([f, r]) => `${f} (${r})`).join("; "));
  add("Keeps the demo banner", !removesBanner(diff));
  const removedTests = files.filter((f) => f.status === "removed" && TEST_FILE.test(f.filename)).map((f) => f.filename);
  add("Removes no tests", removedTests.length === 0, removedTests.join(", "));
  const a = ask(pr.body);
  add("States what was asked", !!a && a.length >= 10, a ? "" : "no \"## Asked\" section");
  const d = newDecisions(pr.body);
  add("Declares no new decision", d !== null && /^none\.?$/i.test(d), d === null ? "no \"## New decisions\" section" : d.slice(0, 200));
  return out;
}

export const allPass = (results) => results.every((r) => r.passed);

// The reviewer's verdict: rules first, then both models.
export function verdict(ruleResults, staff, checker) {
  if (!allPass(ruleResults)) return { verdict: "to_owner", reason: "rules: " + ruleResults.filter((r) => !r.passed).map((r) => r.check).join("; ") };
  if (!staff) return { verdict: "to_owner", reason: "AI review not available" };
  if (!staff.approve) return { verdict: "to_owner", reason: "reviewer model: " + (staff.concerns[0] || staff.summary) };
  if (!checker) return { verdict: "to_owner", reason: "checker model not available" };
  if (!checker.agrees) return { verdict: "to_owner", reason: "checker model: " + (checker.issues[0] || "disagreed") };
  return { verdict: "approve", reason: staff.summary };
}
