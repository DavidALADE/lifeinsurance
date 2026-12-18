// Limits and models for the Larkfield Life live AI gateway (build plan section 2).
// Changing any value here is a reviewed code change, recorded in git.

export const MODELS = {
  // Working agents: Google Gemma 4. Checkers: Alibaba Qwen 3, a different model family,
  // so a checker does not share the blind spots of the agent it checks.
  staff: "@cf/google/gemma-4-26b-a4b-it",
  checker: "@cf/qwen/qwen3-30b-a3b-fp8",
};

// Cloudflare Workers AI price in neurons per million tokens (developers.cloudflare.com/workers-ai/platform/pricing,
// read 18 Dec 2026). Used to estimate usage before Cloudflare's own meter refuses a call.
export const NEURONS_PER_M = {
  "@cf/google/gemma-4-26b-a4b-it": { input: 9091, output: 27273 },
  "@cf/qwen/qwen3-30b-a3b-fp8": { input: 4625, output: 30475 },
};

export const LIMITS = {
  applicationsPerVisitorPerDay: 3,
  aiCallsPerApplication: 12,
  // The free allowance is 10,000 neurons a day; stop at 9,000 to leave headroom for estimation error.
  dailyNeuronCap: 9000,
  // Reserve this much before each call, so a burst of parallel calls cannot overshoot the cap.
  neuronsReservedPerCall: 120,
  maxInputChars: 2000,
  maxOutputTokens: 400,
  signInFailuresPerDay: 10,
  passcodeMinLength: 6,
  policyDays: 90, // visitor records are deleted after 90 days (build plan section 11)
};

export const ALLOWED_ORIGINS = [
  "https://lifeinsurance.davidalade.com",
  "http://localhost:8000",
  "http://127.0.0.1:8000",
];
