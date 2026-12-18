// Limits and models for the Larkfield Life live AI gateway (build plan section 2).
// Changing any value here is a reviewed code change, recorded in git.

export const MODELS = {
  // Working agents: Google Gemma 4. Checkers: Alibaba Qwen 3.8, a different model family,
  // so a checker does not share the blind spots of the agent it checks.
  staff: "@cf/google/gemma-4-26b-a4b-it",
  // Qwen 3 30B was retired from Workers AI by 18 Dec 2026; Qwen 3.8 27B is its current successor.
  checker: "@cf/qwen/qwen3.8-27b",
};

// Cloudflare Workers AI price in neurons per million tokens (developers.cloudflare.com/workers-ai/platform/pricing,
// read 18 Dec 2026). Used to estimate usage before Cloudflare's own meter refuses a call.
export const NEURONS_PER_M = {
  "@cf/google/gemma-4-26b-a4b-it": { input: 9091, output: 27273 },
  "@cf/qwen/qwen3.8-27b": { input: 40909, output: 290909 }, // $0.45 / $3.20 per M tokens at $0.011 per 1,000 neurons
};

export const LIMITS = {
  applicationsPerVisitorPerDay: 3,
  aiCallsPerApplication: 12,
  // The free allowance is 10,000 neurons a day; stop at 9,000 to leave headroom for estimation error.
  dailyNeuronCap: 9000,
  // Reserve this much before each call, so a burst of parallel calls cannot overshoot the cap.
  neuronsReservedPerCall: 150, // a full 400-token Qwen 3.8 answer is about 116 neurons plus input
  maxInputChars: 2000,
  maxOutputTokens: 400,
  signInFailuresPerDay: 10,
  passcodeMinLength: 6,
  messagesPerPolicyPerDay: 20, // customer service messages a policy can send a day
  aiMessagesPerPolicyPerDay: 6, // of which answered with live AI (the rest use the published rules)
  policyDays: 90, // visitor records are deleted after 90 days (build plan section 11)
};

export const ALLOWED_ORIGINS = [
  "https://lifeinsurance.davidalade.com",
  "http://localhost:8000",
  "http://127.0.0.1:8000",
];
