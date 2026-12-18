"""Any vendor with an OpenAI-style /chat/completions endpoint.

Covers most hosted APIs and open-weights models served locally (vLLM, Ollama,
llama.cpp server). Standard library only. The vendor name is free text used
for the independence check and the ledger, e.g. "open-weights", "google",
"mistral", "openai".
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

from .base import ModelRequest, ModelResponse, ModelUnavailable, Provider, request_hash


class OpenAICompatibleProvider(Provider):
    name = "openai_compatible"

    def __init__(self, base_url: str, model: str, vendor: str, api_key_env: str = "", timeout: float = 120):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.vendor = vendor
        self.api_key_env = api_key_env
        self.timeout = timeout

    def complete(self, req: ModelRequest) -> ModelResponse:
        body = {
            "model": self.model,
            "max_tokens": req.max_tokens,
            "messages": [{"role": "system", "content": req.system},
                         {"role": "user", "content": req.prompt}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": req.task, "schema": req.schema, "strict": True}},
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key_env:
            key = os.environ.get(self.api_key_env)
            if not key:
                raise ModelUnavailable(f"environment variable {self.api_key_env} is not set")
            headers["Authorization"] = f"Bearer {key}"
        http = urllib.request.Request(f"{self.base_url}/chat/completions", data=json.dumps(body).encode(),
                                      headers=headers, method="POST")
        try:
            with urllib.request.urlopen(http, timeout=self.timeout) as r:
                data = json.loads(r.read())
        except (urllib.error.URLError, TimeoutError) as e:
            raise ModelUnavailable(f"could not reach {self.base_url}: {e}") from e
        try:
            text = data["choices"][0]["message"]["content"]
            output = json.loads(text)
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as e:
            raise ModelUnavailable(f"unexpected response shape from {self.vendor}") from e
        u = data.get("usage") or {}
        usage = {"input_tokens": u.get("prompt_tokens", 0), "output_tokens": u.get("completion_tokens", 0)}
        return ModelResponse(output, self.name, self.vendor, self.model, request_hash(req), usage)
