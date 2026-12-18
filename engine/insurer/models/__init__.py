"""Pluggable model providers.

Agents never call an AI vendor directly. They send a ModelRequest to a
Provider and get a ModelResponse back. Which provider (and so which vendor)
serves which agent is set in one config file, so swapping vendors is a config
change, not a code change.

Providers shipped:

    rules       no model at all; agents use their published rule-based logic (default)
    replay      answers from a recorded cassette file, so anyone can re-run a
                model-backed simulation exactly, without an API key
    anthropic   Claude, through the official `anthropic` SDK (optional extra)
    openai_compatible
                any vendor exposing an OpenAI-style /chat/completions endpoint
                (hosted APIs, or open-weights models served by vLLM, Ollama, etc.)

Every call is identified by a request hash, recorded in the ledger with the
provider, vendor and pinned model id. `RecordingProvider` writes each call to a
cassette that `replay` can serve later.
"""

from .base import (
    ModelRequest,
    ModelResponse,
    ModelUnavailable,
    Provider,
    RecordingProvider,
    ReplayProvider,
    RulesProvider,
    request_hash,
)
from .config import IndependenceError, ModelConfig, line_of_defence

__all__ = [
    "ModelRequest", "ModelResponse", "ModelUnavailable", "Provider", "RecordingProvider",
    "ReplayProvider", "RulesProvider", "request_hash", "IndependenceError", "ModelConfig",
    "line_of_defence",
]
