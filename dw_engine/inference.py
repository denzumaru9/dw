"""DW-owned inference boundary with a strictly local loopback adapter.

No hosted inference provider, cloud fallback, API-key lookup, or provider
rotation is available. If the local runtime is absent or fails, callers receive
an explicit ProviderError and must not silently substitute another backend.
"""
from __future__ import annotations

from typing import Any, Protocol


class DWInferenceEngine(Protocol):
    """Transport-independent interface consumed by DW conversation services."""

    def generate_text(self, prompt: str, **options: Any):
        ...

    def generate_text_stream(self, prompt: str, **options: Any):
        ...

    def generate_json(self, prompt: str, **options: Any):
        ...


class InferwayInferenceEngine:
    """DW adapter for the explicitly selected Inferway Chat Completions API."""

    engine_id = "dw.inferway"

    def generate_text(self, prompt: str, **options: Any):
        from llm_provider import generate_text
        return generate_text(prompt, **options)

    def generate_text_stream(self, prompt: str, **options: Any):
        from llm_provider import generate_text_stream
        return generate_text_stream(prompt, **options)

    def generate_json(self, prompt: str, **options: Any):
        from llm_provider import generate_json
        return generate_json(prompt, **options)

    def status(self, env=None) -> dict[str, Any]:
        from llm_provider import configured_providers
        configured = configured_providers(env) == ["inferway"]
        return {
            "engine": self.engine_id,
            "backend": "inferway",
            "configured": configured,
            "model_configured": configured,
            "external_fallback": False,
            "api_key_disclosed": False,
            "detail": "Inferway explicitly selected; automatic provider fallback is disabled."
            if configured else "Inferway is selected but its endpoint or API key is not configured.",
        }


class LocalLoopbackInferenceEngine:
    """Adapter for a model runtime explicitly hosted on the same machine as DW."""

    engine_id = "dw.local.loopback"

    def generate_text(self, prompt: str, **options: Any):
        from llm_provider import generate_text
        return generate_text(prompt, **options)

    def generate_text_stream(self, prompt: str, **options: Any):
        from llm_provider import generate_text_stream
        return generate_text_stream(prompt, **options)

    def generate_json(self, prompt: str, **options: Any):
        from llm_provider import generate_json
        return generate_json(prompt, **options)

    def status(self, env=None) -> dict[str, Any]:
        from llm_provider import local_runtime_status
        return {
            "engine": self.engine_id,
            **local_runtime_status(env),
            "external_fallback": False,
        }


# Preserve the old import name for downstream callers, but it is local-only.
# The historical "hybrid" implementation and its Workers AI fallback are gone.
HybridInferenceEngine = LocalLoopbackInferenceEngine


class ConfiguredInferenceEngine:
    """Select exactly one provider from DW_CODING_PROVIDER; never rotate or fallback."""

    def __new__(cls):
        import os
        if str(os.environ.get("DW_CODING_PROVIDER", "local")).strip().lower() == "inferway":
            return InferwayInferenceEngine()
        return LocalLoopbackInferenceEngine()
