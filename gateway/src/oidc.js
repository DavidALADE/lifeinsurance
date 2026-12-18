// Checking that a request comes from this repository's own GitHub workflow, with no stored secret.
// GitHub signs a short-lived identity token (OIDC) for a workflow run; we check its signature against GitHub's
// published keys and that it names this repository, the change-review workflow and the main branch.
// docs.github.com/en/actions/security-for-github-actions/security-hardening-your-deployments/about-security-hardening-with-openid-connect

export const OIDC = {
  issuer: "https://token.actions.githubusercontent.com",
  jwks: "https://token.actions.githubusercontent.com/.well-known/jwks",
  audience: "larkfield-gateway",
  repository: "DavidALADE/lifeinsurance",
  // The reviewer workflow as it stands on main: a change can't run its own edited copy with these rights.
  workflowRef: "DavidALADE/lifeinsurance/.github/workflows/change-review.yml@refs/heads/main",
};

const b64url = (s) => Uint8Array.from(atob(s.replace(/-/g, "+").replace(/_/g, "/").padEnd(Math.ceil(s.length / 4) * 4, "=")),
  (c) => c.charCodeAt(0));
const text = (bytes) => new TextDecoder().decode(bytes);

let cache = null; // { until, keys }
async function keys(fetchJwks) {
  if (cache && cache.until > Date.now()) return cache.keys;
  const r = await fetchJwks(OIDC.jwks);
  const body = await r.json();
  cache = { until: Date.now() + 3600 * 1000, keys: body.keys || [] };
  return cache.keys;
}
export function clearKeyCache() { cache = null; }

// Returns { ok: true, claims } or { ok: false, reason }.
export async function verifyGithubToken(token, now, fetchJwks = fetch) {
  if (typeof token !== "string") return { ok: false, reason: "no token" };
  const parts = token.split(".");
  if (parts.length !== 3) return { ok: false, reason: "malformed token" };
  let header, claims;
  try {
    header = JSON.parse(text(b64url(parts[0])));
    claims = JSON.parse(text(b64url(parts[1])));
  } catch {
    return { ok: false, reason: "malformed token" };
  }
  if (header.alg !== "RS256") return { ok: false, reason: "unexpected algorithm" };
  const jwk = (await keys(fetchJwks)).find((k) => k.kid === header.kid);
  if (!jwk) return { ok: false, reason: "unknown signing key" };
  const key = await crypto.subtle.importKey("jwk", { kty: jwk.kty, n: jwk.n, e: jwk.e, alg: "RS256", ext: true },
    { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const signed = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
  if (!(await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64url(parts[2]), signed))) return { ok: false, reason: "bad signature" };
  const t = Math.floor(now.getTime() / 1000);
  if (claims.iss !== OIDC.issuer) return { ok: false, reason: "wrong issuer" };
  const aud = Array.isArray(claims.aud) ? claims.aud : [claims.aud];
  if (!aud.includes(OIDC.audience)) return { ok: false, reason: "wrong audience" };
  if (!(claims.exp > t) || (claims.nbf && claims.nbf > t + 60)) return { ok: false, reason: "token expired" };
  if (claims.repository !== OIDC.repository) return { ok: false, reason: "wrong repository" };
  if (claims.job_workflow_ref !== OIDC.workflowRef) return { ok: false, reason: "not the change-review workflow on main" };
  return { ok: true, claims };
}
