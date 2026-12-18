"""Claude, through the official Anthropic Python SDK.

Install with `pip install ".[anthropic]"` and sign in with `ant auth login`
(or set ANTHROPIC_API_KEY). Answers are constrained to the request's JSON
schema with structured outputs.
"""

from __future__ import annotations

import json

from .base import ModelRequest, ModelResponse, ModelUnavailable, Provider, request_hash


class AnthropicProvider(Provider):
    name = "anthropic"
    vendor = "anthropic"

    def __init__(self, model: str = "claude-opus-5-5", effort: str = "medium"):
        try:
            import anthropic
        except ImportError as e:  # pragma: no cover - optional dependency
            raise ModelUnavailable('install the extra: pip install ".[anthropic]"') from e
        self._anthropic = anthropic
        self._client = anthropic.Anthropic()
        self.model = model
        self.effort = effort

    def complete(self, req: ModelRequest) -> ModelResponse:
        a = self._anthropic
        try:
            resp = self._client.messages.create(
                model=self.model,
                max_tokens=max(req.max_tokens, 2000),
                system=req.system,
                messages=[{"role": "user", "content": req.prompt}],
                output_config={"effort": self.effort,
                               "format": {"type": "json_schema", "schema": req.schema}},
            )
        except a.APIConnectionError as e:
            raise ModelUnavailable(f"could not reach the Anthropic API: {e}") from e
        except a.APIStatusError as e:
            raise ModelUnavailable(f"Anthropic API error {e.status_code}: {e.message}") from e
        if resp.stop_reason == "refusal":
            raise ModelUnavailable("the model declined this request")
        text = next((b.text for b in resp.content if b.type == "text"), None)
        if text is None:
            raise ModelUnavailable(f"no text in response (stop_reason={resp.stop_reason})")
        usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
        return ModelResponse(json.loads(text), self.name, self.vendor, self.model, request_hash(req), usage)
