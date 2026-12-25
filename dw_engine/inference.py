"""DW-owned inference boundary and explicitly local runtime adapter.

Conversation, Brain, memory, and orchestration depend on this interface rather
than a named model or hosted AI provider. The current Python adapter talks only
to a loopback model server on the same host.
"""
from __future__ import annotations

import json
import os
from typing import Any, Protocol


class DWInferenceEngine(Protocol):
    """Transport-independent interface consumed by DW conversation services."""

    def generate_text(self, prompt: str, **options: Any):
        ...

    def generate_text_stream(self, prompt: str, **options: Any):
        ...

    def generate_json(self, prompt: str, **options: Any):
        ...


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
        }

class CloudflareWorkersAIEngine:
    """Authenticated Cloudflare Workers AI adapter; never uses a public AI endpoint."""

    engine_id = "dw.cloudflare.workers_ai"

    def __init__(self, env=None):
        self.env = os.environ if env is None else env

    def _client(self):
        from .memory_sync_client import MemorySyncClient
        endpoint = str(self.env.get("DW_TERMINAL_GATEWAY_URL", "")).strip()
        installation_id = str(self.env.get("DW_TERMINAL_INSTALLATION_ID", "")).strip()
        token = str(self.env.get("DW_TERMINAL_INSTALLATION_TOKEN", "")).strip()
        if not endpoint or not installation_id or not token:
            raise RuntimeError("Authenticated Cloudflare Workers AI fallback is not configured.")
        return MemorySyncClient(endpoint, token, timeout=60, max_attempts=1, installation_id=installation_id)

    def generate_text(self, prompt: str, **options: Any):
        from llm_provider import ProviderError
        try:
            result = self._client().terminal_inference(
                prompt,
                max_tokens=min(int(options.get("max_tokens", 700)), 2048),
                temperature=float(options.get("temperature", 0.1)),
            )
        except Exception as exc:
            status = getattr(exc, "status_code", None)
            retryable = status in {408, 425, 429, 500, 502, 503, 504}
            raise ProviderError("cloudflare_workers_ai", "authenticated fallback request failed", status, retryable) from None
        return result["text"], "cloudflare_workers_ai", result["model"]

    def generate_text_stream(self, prompt: str, **options: Any):
        text, _provider, _model = self.generate_text(prompt, **options)
        yield text

    def generate_json(self, prompt: str, **options: Any):
        text, provider, model = self.generate_text(prompt, **options)
        try:
            payload = json.loads(text)
        except (TypeError, json.JSONDecodeError):
            from llm_provider import ProviderError
            raise ProviderError(provider, "fallback returned invalid JSON") from None
        if not isinstance(payload, dict):
            from llm_provider import ProviderError
            raise ProviderError(provider, "fallback structured output must be a JSON object")
        return payload, provider, model


class HybridInferenceEngine:
    """Local-first inference with explicit, authenticated Workers AI fallback."""

    engine_id = "dw.hybrid.local_first"

    def __init__(self, local=None, fallback=None, env=None):
        self.env = os.environ if env is None else env
        self.local = local or LocalLoopbackInferenceEngine()
        self.fallback = fallback or CloudflareWorkersAIEngine(self.env)

    def _fallback_enabled(self) -> bool:
        return str(self.env.get("DW_WORKERS_AI_FALLBACK_ENABLED", "")).strip().lower() == "true"

    @staticmethod
    def _can_fallback(error) -> bool:
        return bool(getattr(error, "retryable", False)) or (getattr(error, "provider", None) == "local" and "not configured" in str(error).lower())

    def generate_text(self, prompt: str, **options: Any):
        from llm_provider import ProviderError
        try:
            return self.local.generate_text(prompt, **options)
        except ProviderError as exc:
            if not self._fallback_enabled() or not self._can_fallback(exc):
                raise
            return self.fallback.generate_text(prompt, **options)

    def generate_json(self, prompt: str, **options: Any):
        from llm_provider import ProviderError
        try:
            return self.local.generate_json(prompt, **options)
        except ProviderError as exc:
            if not self._fallback_enabled() or not self._can_fallback(exc):
                raise
            return self.fallback.generate_json(prompt, **options)

    def generate_text_stream(self, prompt: str, **options: Any):
        from llm_provider import ProviderError
        try:
            yield from self.local.generate_text_stream(prompt, **options)
            return
        except ProviderError as exc:
            if not self._fallback_enabled() or not self._can_fallback(exc):
                raise
        yield from self.fallback.generate_text_stream(prompt, **options)

    def status(self, env=None) -> dict[str, Any]:
        return {
            "engine": self.engine_id,
            "primary": self.local.status(env),
            "workers_ai_fallback_enabled": self._fallback_enabled(),
            "fallback_configured": all(str(self.env.get(key, "")).strip() for key in (
                "DW_TERMINAL_GATEWAY_URL", "DW_TERMINAL_INSTALLATION_ID",
                "DW_TERMINAL_INSTALLATION_TOKEN",
            )),
        }

