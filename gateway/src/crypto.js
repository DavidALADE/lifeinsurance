// Hashing and passcodes with the Web Crypto API (built into Workers and Node).

const enc = new TextEncoder();
const hex = (buf) => [...new Uint8Array(buf)].map((b) => b.toString(16).padStart(2, "0")).join("");

export async function sha256(text) {
  return hex(await crypto.subtle.digest("SHA-256", enc.encode(text)));
}

export function randomHex(bytes) {
  return hex(crypto.getRandomValues(new Uint8Array(bytes)));
}

// Stable JSON (sorted keys), so the same case always gets the same recording key.
export function canonical(value) {
  if (Array.isArray(value)) return `[${value.map(canonical).join(",")}]`;
  if (value && typeof value === "object") {
    return `{${Object.keys(value).sort().map((k) => `${JSON.stringify(k)}:${canonical(value[k])}`).join(",")}}`;
  }
  return JSON.stringify(value);
}

// PBKDF2-SHA256, 100,000 iterations (the most Cloudflare Workers allows).
export async function hashPasscode(passcode, saltHex) {
  const key = await crypto.subtle.importKey("raw", enc.encode(passcode), "PBKDF2", false, ["deriveBits"]);
  const salt = new Uint8Array(saltHex.match(/../g).map((h) => parseInt(h, 16)));
  return hex(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: 100_000 }, key, 256));
}

export function sameHash(a, b) {
  if (a.length !== b.length) return false;
  let diff = 0;
  for (let i = 0; i < a.length; i++) diff |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return diff === 0;
}

// Larkfield policy numbers: LL- then 8 digits, the last a check digit (Luhn), so typos are caught.
export function policyNumber() {
  const digits = [...crypto.getRandomValues(new Uint8Array(7))].map((b) => b % 10);
  return `LL-${digits.join("")}${luhn(digits)}`;
}

export function luhn(digits) {
  let sum = 0;
  [...digits].reverse().forEach((d, i) => {
    let v = i % 2 === 0 ? d * 2 : d;
    if (v > 9) v -= 9;
    sum += v;
  });
  return (10 - (sum % 10)) % 10;
}

export function validPolicyNumber(s) {
  const m = /^LL-(\d{8})$/.exec(s || "");
  if (!m) return false;
  const d = m[1].split("").map(Number);
  return luhn(d.slice(0, 7)) === d[7];
}
