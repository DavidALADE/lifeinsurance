// Calling Workers AI and reading its answer. Nothing here holds a key: the Worker reaches Workers AI
// through its AI binding, so there is no secret to leak to the browser or the repository.

import { LIMITS, NEURONS_PER_M } from "./config.js";

export function estimateNeurons(model, usage) {
  const p = NEURONS_PER_M[model];
  // Workers AI now reports the neurons it charged; use that when present.
  if (usage && Number.isFinite(Number(usage.neurons))) return Number(usage.neurons);
  if (!p || !usage) return LIMITS.neuronsReservedPerCall;
  const input = Number(usage.prompt_tokens) || 0;
  const output = Number(usage.completion_tokens) || 0;
  return (input * p.input + output * p.output) / 1e6;
}

// Workers AI models answer either OpenAI-style ({choices:[{message:{content}}]}) or as {response}.
export function answerText(result) {
  if (!result) return "";
  if (typeof result.response === "string") return result.response;
  if (result.response && typeof result.response === "object") return JSON.stringify(result.response);
  const msg = result.choices && result.choices[0] && result.choices[0].message;
  return (msg && typeof msg.content === "string") ? msg.content : "";
}

// Take the first JSON object out of a model answer (models sometimes wrap it in prose or a code fence,
// and reasoning models may put a <think> block first).
export function parseJson(text) {
  const cleaned = text.replace(/<think>[\s\S]*?<\/think>/g, "");
  const start = cleaned.indexOf("{");
  if (start < 0) return null;
  let depth = 0, inString = false, escaped = false;
  for (let i = start; i < cleaned.length; i++) {
    const ch = cleaned[i];
    if (inString) {
      if (escaped) escaped = false;
      else if (ch === "\\") escaped = true;
      else if (ch === '"') inString = false;
    } else if (ch === '"') inString = true;
    else if (ch === "{") depth++;
    else if (ch === "}" && --depth === 0) {
      try { return JSON.parse(cleaned.slice(start, i + 1)); } catch { return null; }
    }
  }
  return null;
}

export function requestBody(model, system, user) {
  const body = { messages: [{ role: "system", content: system }, { role: "user", content: user }], temperature: 0 };
  // Gemma 4 and Qwen 3 both reason at length by default and can use the whole token limit before
  // answering; turning thinking off keeps a short JSON answer inside the limit (checked live 18 Dec 2026).
  body.chat_template_kwargs = { enable_thinking: false };
  if (model.includes("qwen3")) body.max_tokens = LIMITS.maxOutputTokens;
  else body.max_completion_tokens = LIMITS.maxOutputTokens;
  return body;
}

export async function runModel(ai, model, system, user) {
  const result = await ai.run(model, requestBody(model, system, user));
  return { json: parseJson(answerText(result)), neurons: estimateNeurons(model, result && result.usage) };
}
