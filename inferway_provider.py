"""Secure OpenAI-compatible Inferway transport for DW.

Only api.inferway.ai over HTTPS is accepted. Redirects are rejected, credentials
are never logged, error response bodies are never exposed, and HTTP 402 is a
hard stop (no paid fallback or provider rotation).
"""
import json
import re
import time
from http.client import HTTPSConnection, HTTPException
from socket import timeout as SocketTimeout
from urllib.error import HTTPError, URLError
from urllib.parse import urlparse
from urllib.request import HTTPRedirectHandler, Request, build_opener

from llm_provider import InferenceCancelled, ProviderError, max_output_tokens, provider_timeout_seconds

BASE_URL = "https://api.inferway.ai/v1"


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _inferway_endpoint(env):
    base = str(env.get("DW_INFERWAY_BASE_URL", BASE_URL)).strip().rstrip("/")
    parsed = urlparse(base)
    try:
        port = parsed.port
    except ValueError:
        port = -1
    if (parsed.scheme != "https" or parsed.hostname != "api.inferway.ai"
            or port not in (None, 443) or parsed.username or parsed.password
            or parsed.path != "/v1" or parsed.query or parsed.fragment):
        raise ProviderError("inferway", "base URL must be https://api.inferway.ai/v1")
    return base + "/chat/completions"


def _auth_headers(env, streaming=False):
    raw_key = env.get("INFERWAY_API_KEY", "")
    if not isinstance(raw_key, str):
        raise ProviderError("inferway", "INFERWAY_API_KEY is missing or invalid")
    key = raw_key.strip()
    if not key or len(key) > 4096 or any(ch in key for ch in "\r\n"):
        raise ProviderError("inferway", "INFERWAY_API_KEY is missing or invalid")
    return {
        "Authorization": "Bearer " + key,
        "Content-Type": "application/json",
        "Accept": "text/event-stream" if streaming else "application/json",
        "User-Agent": "DW-Inference/1.0",
    }


def _body(prompt, model, env, json_mode=False, streaming=False):
    body = {
        "model": model,
        "messages": [{"role": "user", "content": str(prompt)}],
        "temperature": 0.1,
        "max_tokens": max_output_tokens(env),
        "stream": bool(streaming),
        # Qwen4 otherwise spends a tiny acceptance token budget on reasoning.
        # Keep this explicit so DW receives user-facing completion text.
        "chat_template_kwargs": {"enable_thinking": False},
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    return json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def _raise_http(status, headers=None):
    if status == 402:
        raise ProviderError("inferway", "HTTP 402: free quota unavailable; paid requests are refused", 402)

    # Surface only a small allowlist of rate-limit metadata. Never include
    # arbitrary response headers or provider error bodies in diagnostics.
    details = []
    if headers is not None:
        retry_after = str(headers.get("Retry-After", "")).strip()
        if re.fullmatch(r"\d{1,8}", retry_after):
            details.append("retry_after=" + retry_after)

        scope = str(headers.get("X-RateLimit-Scope", "")).strip()
        if re.fullmatch(r"[A-Za-z0-9_.:-]{1,40}", scope):
            details.append("rate_limit_scope=" + scope)

        remaining = str(headers.get("X-RateLimit-Remaining", "")).strip()
        if re.fullmatch(r"\d{1,12}", remaining):
            details.append("rate_limit_remaining=" + remaining)

        reset = str(headers.get("X-RateLimit-Reset", "")).strip()
        if re.fullmatch(r"\d{1,12}", reset):
            details.append("rate_limit_reset=" + reset)

    diagnostic = " (" + ", ".join(details) + ")" if details else ""
    retry_after_seconds = None
    if headers is not None:
        raw_retry_after = str(headers.get("Retry-After", "")).strip()
        if re.fullmatch(r"\d{1,8}", raw_retry_after):
            retry_after_seconds = min(int(raw_retry_after), 30)
    raise ProviderError(
        "inferway", f"HTTP {status}{diagnostic}", status,
        status in {408, 429, 500, 502, 503, 504},
        retry_after_seconds=retry_after_seconds,
    )


def _text_value(value):
    """Join OpenAI text parts without destroying meaningful token-boundary whitespace."""
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        parts = []
        for part in value:
            if isinstance(part, str):
                # Whitespace-only chunks are meaningful in streamed output.
                if part:
                    parts.append(part)
            elif isinstance(part, dict) and part.get("type") in {"text", "output_text"}:
                text = part.get("text")
                if isinstance(text, str) and text:
                    parts.append(text)
        return "".join(parts)
    return ""


def _normalize_completion_payload(payload):
    """Normalize provider content-part arrays into the string form DW consumes."""
    if not isinstance(payload, dict):
        return payload
    normalized = dict(payload)
    choices = payload.get("choices")
    if isinstance(choices, list):
        normalized_choices = []
        for choice in choices:
            if not isinstance(choice, dict):
                normalized_choices.append(choice)
                continue
            item = dict(choice)
            message = choice.get("message")
            if isinstance(message, dict):
                message_copy = dict(message)
                if "content" in message_copy:
                    message_copy["content"] = _text_value(message_copy["content"])
                item["message"] = message_copy
            normalized_choices.append(item)
        normalized["choices"] = normalized_choices
    return normalized


def _completion_shape(payload):
    """Return bounded structural metadata only; never include response text or secrets."""
    if not isinstance(payload, dict):
        return {"root_type": type(payload).__name__}
    shape = {"root_keys": sorted(str(k) for k in payload.keys())[:24]}
    for key in ("choices", "output", "response", "text", "result"):
        value = payload.get(key)
        if value is not None:
            shape[key + "_type"] = type(value).__name__
            if isinstance(value, str):
                shape[key + "_chars"] = len(value)
            elif isinstance(value, list):
                shape[key + "_count"] = len(value)
                if key == "choices" and value and isinstance(value[0], dict):
                    choice = value[0]
                    shape["choice_keys"] = sorted(str(k) for k in choice.keys())[:24]
                    shape["finish_reason"] = str(choice.get("finish_reason", ""))[:40]
                    message = choice.get("message")
                    if isinstance(message, dict):
                        shape["message_keys"] = sorted(str(k) for k in message.keys())[:24]
                        content = message.get("content")
                        shape["message_content_type"] = type(content).__name__
                        if isinstance(content, str):
                            shape["message_content_chars"] = len(content)
                        elif isinstance(content, list):
                            shape["message_content_parts"] = len(content)
    return shape


def generate(prompt, model, env, json_mode=False):
    request = Request(_inferway_endpoint(env),
                      data=_body(prompt, model, env, json_mode=json_mode),
                      headers=_auth_headers(env), method="POST")
    try:
        with build_opener(_RejectRedirects()).open(
            request, timeout=provider_timeout_seconds("inferway", env)
        ) as response:
            raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ProviderError("inferway", "response exceeded the 8 MB limit")
    except HTTPError as exc:
        status = exc.code
        headers = exc.headers
        try:
            exc.close()
        except OSError:
            pass
        _raise_http(status, headers)
    except (URLError, TimeoutError, OSError) as exc:
        raise ProviderError("inferway", f"HTTPS request failed: {type(exc).__name__}", retryable=True) from None
    try:
        payload = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProviderError("inferway", "response was not valid UTF-8 JSON") from None
    if isinstance(payload, dict) and payload.get("error"):
        error = payload["error"]
        code = error.get("code") if isinstance(error, dict) else None
        if code in {"payment_required", "quota_exhausted", "insufficient_quota"}:
            raise ProviderError("inferway", "free quota unavailable; paid requests are refused", 402)
        raise ProviderError("inferway", "API returned an inference error")
    from llm_provider import extract_text
    normalized = _normalize_completion_payload(payload)
    try:
        return extract_text("inferway", normalized)
    except ProviderError:
        # Diagnostic is limited to schema metadata. Never log model text, reasoning,
        # prompts, authorization headers, or response bodies.
        shape = json.dumps(_completion_shape(payload), sort_keys=True, separators=(",", ":"))
        raise ProviderError(
            "inferway", "completion contained no recognized text; response_shape=" + shape
        ) from None


def stream(prompt, model, env, json_mode=False, cancel_event=None, max_output_chars=100000):
    if cancel_event is not None and not callable(getattr(cancel_event, "is_set", None)):
        raise ProviderError("inferway", "cancel_event must expose an is_set() method")
    if cancel_event is not None and cancel_event.is_set():
        raise InferenceCancelled("Inferway request was cancelled before it started.")
    if (isinstance(max_output_chars, bool) or not isinstance(max_output_chars, int)
            or not 1 <= max_output_chars <= 1_000_000):
        raise ProviderError("inferway", "stream output limit must be between 1 and 1000000 characters")
    url = urlparse(_inferway_endpoint(env))
    timeout = provider_timeout_seconds("inferway", env)
    connection = HTTPSConnection(url.hostname, url.port or 443, timeout=timeout)
    response = None
    total_bytes = total_chars = 0
    try:
        connection.request("POST", url.path,
            body=_body(prompt, model, env, json_mode=json_mode, streaming=True),
            headers=_auth_headers(env, streaming=True))
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            _raise_http(response.status, response.headers)
        if connection.sock is not None:
            connection.sock.settimeout(1.0)
        deadline = time.monotonic() + timeout
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise InferenceCancelled("Inferway request was cancelled.")
            if time.monotonic() >= deadline:
                raise ProviderError("inferway", "stream timed out", retryable=True)
            try:
                line = response.readline(65537)
            except SocketTimeout:
                if cancel_event is not None and cancel_event.is_set():
                    raise InferenceCancelled("Inferway request was cancelled.")
                if time.monotonic() >= deadline:
                    raise ProviderError("inferway", "stream timed out", retryable=True)
                continue
            if not line:
                break
            total_bytes += len(line)
            if total_bytes > 8_000_000 or len(line) > 65536:
                raise ProviderError("inferway", "stream exceeded response size limit")
            try:
                event_line = line.decode("utf-8").strip()
            except UnicodeDecodeError:
                raise ProviderError("inferway", "stream event was not valid UTF-8") from None
            if not event_line or event_line.startswith(":") or not event_line.startswith("data:"):
                continue
            data = event_line[5:].strip()
            if data == "[DONE]":
                break
            try:
                payload = json.loads(data)
            except json.JSONDecodeError:
                raise ProviderError("inferway", "stream event was not valid JSON") from None
            if not isinstance(payload, dict):
                raise ProviderError("inferway", "stream event was not a JSON object")
            if payload.get("error"):
                raise ProviderError("inferway", "stream returned an inference error")
            choices = payload.get("choices")
            if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                continue
            delta = choices[0].get("delta")
            chunk = _text_value(delta.get("content")) if isinstance(delta, dict) else ""
            if not chunk:
                continue
            remaining = max_output_chars - total_chars
            if remaining <= 0:
                break
            chunk = chunk[:remaining]
            total_chars += len(chunk)
            yield chunk
            if total_chars >= max_output_chars:
                break
        if total_chars == 0:
            raise ProviderError("inferway", "stream completed without generated text")
    except InferenceCancelled:
        raise
    except ProviderError:
        raise
    except (OSError, HTTPException, TimeoutError) as exc:
        if cancel_event is not None and cancel_event.is_set():
            raise InferenceCancelled("Inferway request was cancelled.") from None
        raise ProviderError("inferway", f"stream transport failed: {type(exc).__name__}", retryable=True) from None
    finally:
        if response is not None:
            try:
                response.close()
            except OSError:
                pass
        connection.close()
