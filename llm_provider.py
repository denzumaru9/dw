"""Explicit single-provider inference client for DW (local or Inferway only).

Provider selection is deterministic. No rotation, automatic fallback, or paid
provider substitution is permitted.
"""
import ipaddress
import json
import os
import re
import time
from http.client import HTTPConnection, HTTPException
from socket import timeout as SocketTimeout
from urllib.parse import urlparse
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener


class ProviderError(RuntimeError):
    def __init__(self, provider, message, status=None, retryable=False, retry_after_seconds=None):
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.status = status
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds


def _retry_after_seconds(headers) -> int | None:
    """Accept only numeric Retry-After values and cap the wait at 30 seconds."""
    if headers is None:
        return None
    value = str(headers.get("Retry-After", "")).strip()
    if not re.fullmatch(r"\d{1,8}", value):
        return None
    return min(int(value), 30)


class InferenceCancelled(RuntimeError):
    """Raised when an explicit owner cancellation interrupts local inference."""


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def configured_providers(env=None, review=False, exclude_provider=None):
    """Return only the explicitly selected and fully configured backend."""
    env = os.environ if env is None else env
    selected = str(env.get("DW_CODING_PROVIDER", "local")).strip().lower()
    if selected == str(exclude_provider or "").strip().lower():
        return []
    if selected == "inferway":
        if review or not str(env.get("INFERWAY_API_KEY", "")).strip():
            return []
        try:
            from inferway_provider import _inferway_endpoint
            _inferway_endpoint(env)
        except ProviderError:
            return []
        return ["inferway"]
    if selected != "local":
        return []
    endpoint = str(env.get("DW_LOCAL_MODEL_URL", "")).strip()
    coder = str(env.get("DW_LOCAL_MODEL", "")).strip()
    if not endpoint or not coder:
        return []
    if review:
        reviewer = str(env.get("DW_REVIEW_LOCAL_MODEL", "")).strip()
        if not reviewer or reviewer.casefold() == coder.casefold():
            return []
    return ["local"]


def model_for(provider="local", env=None, review=False):
    env = os.environ if env is None else env
    if provider == "inferway":
        if review:
            raise ProviderError(provider, "separate Inferway reviewer configuration is not enabled")
        model = str(env.get("DW_INFERWAY_MODEL", "qwen/qwen4-35b-a3b-uncensored")).strip()
        if not model or len(model) > 160:
            raise ProviderError(provider, "DW_INFERWAY_MODEL is invalid")
        return model
    if provider != "local":
        raise ProviderError(provider, "unsupported inference backend")
    if review:
        model=str(env.get("DW_REVIEW_LOCAL_MODEL", "")).strip()
        coder=str(env.get("DW_LOCAL_MODEL", "")).strip()
        if not model:
            raise ProviderError("local", "a separately configured reviewer model is required; coder fallback is forbidden")
        if not coder or model.casefold()==coder.casefold():
            raise ProviderError("local", "reviewer model must be explicitly configured and distinct from the coder model")
        return model
    model=str(env.get("DW_LOCAL_MODEL", "")).strip()
    if not model:
        raise ProviderError("local", "an explicit local coder model is required; no model-name fallback is configured")
    return model


def provider_timeout_seconds(provider="local", env=None):
    env = os.environ if env is None else env
    if provider == "inferway":
        variable, default = "DW_INFERWAY_TIMEOUT_SECONDS", "90"
    elif provider == "local":
        variable, default = "DW_LOCAL_TIMEOUT_SECONDS", "90"
    else:
        raise ProviderError(provider, "unsupported inference backend")
    try:
        configured = int(env.get(variable, default))
    except (TypeError, ValueError) as exc:
        raise ProviderError(provider, variable + " must be an integer") from exc
    return max(1, min(configured, 300))


def max_output_tokens(env=None):
    """Return a validated output-token limit bounded to the supported range."""
    env = os.environ if env is None else env
    raw = env.get("DW_MAX_OUTPUT_TOKENS", "12000")
    if isinstance(raw, bool) or not isinstance(raw, (str, int)):
        raise ProviderError("local", "DW_MAX_OUTPUT_TOKENS must be an integer")
    try:
        configured = int(raw)
    except (TypeError, ValueError) as exc:
        raise ProviderError("local", "DW_MAX_OUTPUT_TOKENS must be an integer") from exc
    return max(1, min(configured, 32000))


def local_chat_messages(prompt):
    """Separate DW policy from untrusted conversation data for chat-template runtimes."""
    if not isinstance(prompt, str):
        raise ProviderError("local", "prompt must be text")
    marker = "\n\nSTATUS RUNTIME AKTUAL:\n"
    if marker not in prompt:
        return [{"role": "user", "content": prompt}]
    system, context = prompt.split(marker, 1)
    if not system.strip() or not context.strip():
        raise ProviderError("local", "conversation prompt is missing its system or context section")
    return [
        {"role": "system", "content": system.strip()},
        {"role": "user", "content": "STATUS RUNTIME AKTUAL:\n" + context.strip()},
    ]


def local_generation_options(env=None):
    """Return bounded llama.cpp/OpenAI-compatible sampling controls for local Qwen."""
    import math

    env = os.environ if env is None else env

    def number(name, default, minimum, maximum):
        raw = env.get(name, str(default))
        if isinstance(raw, bool):
            raise ProviderError("local", name + " must be numeric")
        try:
            value = float(raw)
        except (TypeError, ValueError):
            raise ProviderError("local", name + " must be numeric") from None
        if not math.isfinite(value) or not minimum <= value <= maximum:
            raise ProviderError("local", f"{name} must be between {minimum} and {maximum}")
        return value

    def integer(name, default, minimum, maximum):
        raw = env.get(name, str(default))
        if isinstance(raw, bool):
            raise ProviderError("local", name + " must be an integer")
        try:
            value = int(raw)
        except (TypeError, ValueError):
            raise ProviderError("local", name + " must be an integer") from None
        if not minimum <= value <= maximum:
            raise ProviderError("local", f"{name} must be between {minimum} and {maximum}")
        return value

    options = {
        "temperature": number("DW_LOCAL_TEMPERATURE", 0.35, 0.0, 2.0),
        "top_p": number("DW_LOCAL_TOP_P", 0.85, 0.05, 1.0),
        "frequency_penalty": number("DW_LOCAL_FREQUENCY_PENALTY", 0.15, -2.0, 2.0),
        "presence_penalty": number("DW_LOCAL_PRESENCE_PENALTY", 0.0, -2.0, 2.0),
    }
    # Ollama's OpenAI-compatible endpoint supports standard OpenAI sampling
    # fields only; llama.cpp additionally accepts these repetition controls.
    endpoint = urlparse(str(env.get("DW_LOCAL_MODEL_URL", "")))
    if endpoint.port != 11434:
        options.update({
            "repeat_penalty": number("DW_LOCAL_REPEAT_PENALTY", 1.12, 1.0, 2.0),
            "repeat_last_n": integer("DW_LOCAL_REPEAT_LAST_N", 128, 0, 2048),
            "top_k": integer("DW_LOCAL_TOP_K", 40, 0, 200),
        })
    return options


def extract_text(provider, payload):
    if not isinstance(payload, dict):
        raise ProviderError(provider, "response was not a JSON object")
    choices = payload.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        message = choices[0].get("message")
        if isinstance(message, dict):
            value = message.get("content")
            if isinstance(value, str) and value.strip():
                return value.strip()
    for key in ("response", "text", "output"):
        value = payload.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    result = payload.get("result")
    if isinstance(result, dict):
        for key in ("response", "text", "output"):
            value = result.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    raise ProviderError(provider, "local model returned empty or missing generated text")


def _local_endpoint(env):
    endpoint = str(env.get("DW_LOCAL_MODEL_URL", "")).strip()
    parsed = urlparse(endpoint)
    try:
        host = parsed.hostname or ""
        loopback = ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = host.lower() == "localhost"
    try:
        port = parsed.port
    except ValueError:
        port = None
    if (parsed.scheme != "http" or not loopback or not port or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise ProviderError("local", "endpoint must be an explicit HTTP loopback URL with a port")
    return endpoint


def _openai_request(provider, prompt, model, env, json_mode):
    if provider == "inferway":
        from inferway_provider import generate
        return generate(prompt, model, env, json_mode=json_mode)
    if provider != "local":
        raise ProviderError(provider, "unsupported inference backend")
    url = _local_endpoint(env)
    headers = {"Content-Type": "application/json"}
    body = {
        "model": model,
        "messages": local_chat_messages(prompt),
        "max_tokens": max_output_tokens(env),
        **local_generation_options(env),
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    request = Request(url, data=json.dumps(body).encode("utf-8"),
                      headers=headers, method="POST")
    try:
        with build_opener(_RejectRedirects()).open(
            request, timeout=provider_timeout_seconds(provider, env)
        ) as response:
            raw = response.read(8_000_001)
        if len(raw) > 8_000_000:
            raise ProviderError(provider, "response exceeded the 8 MB limit")
    except HTTPError as exc:
        # Never surface model-server response bodies: a local backend could echo
        # prompt text or private conversation context in an error payload.
        try:
            exc.close()
        except OSError:
            pass
        raise ProviderError(
            provider, f"HTTP {exc.code}", exc.code,
            exc.code in {408, 429, 500, 502, 503, 504},
            retry_after_seconds=_retry_after_seconds(exc.headers),
        ) from None
    except (URLError, TimeoutError, OSError) as exc:
        detail = f"loopback request failed: {type(exc).__name__}"
        raise ProviderError(provider, detail, retryable=True) from None
    try:
        return extract_text(provider, json.loads(raw.decode("utf-8")))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise ProviderError(provider, "response was not valid UTF-8 JSON") from None


def local_runtime_status(env=None):
    """Return safe configuration metadata without probing or exposing the local endpoint."""
    env = os.environ if env is None else env
    if configured_providers(env) != ["local"]:
        return {
            "backend": "loopback_only",
            "configured": False,
            "model_configured": bool(str(env.get("DW_LOCAL_MODEL", "")).strip()),
            "endpoint_disclosed": False,
            "external_fallback": False,
            "detail": (
                "Local inference endpoint is not configured."
                if not str(env.get("DW_LOCAL_MODEL_URL", "")).strip()
                else "An explicit local coder model is not configured."
            ),
        }
    try:
        _local_endpoint(env)
        model = model_for("local", env)
    except ProviderError as exc:
        return {
            "backend": "loopback_only",
            "configured": False,
            "model_configured": False,
            "endpoint_disclosed": False,
            "external_fallback": False,
            "detail": str(exc)[:180],
        }
    return {
        "backend": "loopback_only",
        "configured": True,
        "model_configured": bool(model),
        "endpoint_disclosed": False,
        "external_fallback": False,
        "detail": "Local endpoint configuration is valid; process health has not been probed.",
    }



def inference_runtime_status(env=None):
    """Report the actually selected backend without disclosing endpoints or credentials."""
    env = os.environ if env is None else env
    selected = str(env.get("DW_CODING_PROVIDER", "local")).strip().lower() or "local"
    if selected == "local":
        return local_runtime_status(env)
    if selected == "inferway":
        model_configured = bool(str(env.get("DW_INFERWAY_MODEL", "qwen/qwen4-35b-a3b-uncensored")).strip())
        configured = configured_providers(env) == ["inferway"]
        try:
            model = model_for("inferway", env) if configured else ""
        except ProviderError:
            configured, model = False, ""
        return {
            "backend": "inferway",
            "configured": configured,
            "model_configured": bool(model) or model_configured,
            "endpoint_disclosed": False,
            "external_fallback": False,
            "detail": (
                "Inferway configuration is valid; process health has not been probed."
                if configured else
                "Inferway credentials or endpoint are not configured."
            ),
        }
    return {
        "backend": "unsupported",
        "configured": False,
        "model_configured": False,
        "endpoint_disclosed": False,
        "external_fallback": False,
        "detail": "The selected inference backend is unsupported; no provider fallback is enabled.",
    }


def generate_text(prompt, *, json_mode=False, review=False, env=None, sleep=time.sleep,
                  exclude_provider=None):
    """Generate from the single selected provider with bounded transient retries.

    Retry never changes provider, model, endpoint, or billing tier. HTTP 402 is
    always terminal; retry waits honor only bounded numeric Retry-After values.
    """
    env = os.environ if env is None else env
    providers = configured_providers(env, review=review, exclude_provider=exclude_provider)
    if len(providers) != 1:
        selected = str(env.get("DW_CODING_PROVIDER", "local")).strip().lower()
        role = "reviewer" if review else "coder"
        raise ProviderError(selected, f"explicitly selected backend is not configured for {role}")
    raw_retries = env.get("DW_INFERENCE_MAX_RETRIES", "2")
    if isinstance(raw_retries, bool):
        raise ProviderError(providers[0], "DW_INFERENCE_MAX_RETRIES must be an integer")
    try:
        retries = int(raw_retries)
    except (TypeError, ValueError):
        raise ProviderError(providers[0], "DW_INFERENCE_MAX_RETRIES must be an integer") from None
    retries = max(0, min(retries, 2))
    backend = providers[0]
    model = model_for(backend, env, review=review)
    started = time.monotonic()
    for attempt in range(retries + 1):
        try:
            result = _openai_request(backend, prompt, model, env, json_mode)
            break
        except ProviderError as exc:
            if not exc.retryable or attempt >= retries or exc.status == 402:
                raise
            if exc.retry_after_seconds is not None:
                delay = max(float(exc.retry_after_seconds), 1.0 + attempt)
            elif exc.status == 429:
                delay = 1.0 + attempt
            else:
                delay = 0.5 * (2 ** attempt)
            sleep(min(3.0, max(0.25, delay)))
    print(f"LLM backend={backend} model={model} elapsed={time.monotonic()-started:.1f}s", flush=True)
    return result, backend, model



def generate_json(prompt, *, review=False, env=None):
    """Return one validated JSON object from the explicitly configured local model."""
    answer, backend, model = generate_text(
        prompt, json_mode=True, review=review, env=env
    )
    try:
        payload = json.loads(answer)
    except (TypeError, json.JSONDecodeError):
        raise ProviderError(backend, "model returned invalid JSON output") from None
    if not isinstance(payload, dict):
        raise ProviderError(backend, "structured inference must return a JSON object")
    return payload, backend, model


def _openai_stream_request(provider, prompt, model, env, json_mode=False, *,
                           cancel_event=None, max_output_chars=100000):
    """Yield bounded OpenAI-compatible SSE text from the loopback model only."""
    if provider == "inferway":
        from inferway_provider import stream
        yield from stream(prompt, model, env, json_mode=json_mode,
                          cancel_event=cancel_event, max_output_chars=max_output_chars)
        return
    if provider != "local":
        raise ProviderError(provider, "external inference backends have been removed")
    if cancel_event is not None and not callable(getattr(cancel_event, "is_set", None)):
        raise ProviderError("local", "cancel_event must expose an is_set() method")
    if cancel_event is not None and cancel_event.is_set():
        raise InferenceCancelled("Local inference was cancelled before the request started.")
    if (isinstance(max_output_chars, bool) or not isinstance(max_output_chars, int)
            or not 1 <= max_output_chars <= 1_000_000):
        raise ProviderError("local", "stream output limit must be between 1 and 1000000 characters")

    url = _local_endpoint(env)
    parsed = urlparse(url)
    timeout = provider_timeout_seconds("local", env)
    body = {
        "model": model,
        "messages": local_chat_messages(prompt),
        "max_tokens": max_output_tokens(env),
        **local_generation_options(env),
        "stream": True,
    }
    if json_mode:
        body["response_format"] = {"type": "json_object"}
    connection = HTTPConnection(parsed.hostname, parsed.port, timeout=timeout)
    response = None
    total_bytes = 0
    total_chars = 0
    try:
        connection.request(
            "POST",
            parsed.path or "/",
            body=json.dumps(body).encode("utf-8"),
            headers={"Content-Type": "application/json", "Accept": "text/event-stream"},
        )
        response = connection.getresponse()
        if not 200 <= response.status < 300:
            raise ProviderError(
                "local", f"HTTP {response.status}", response.status,
                response.status in {408, 429, 500, 502, 503, 504},
                retry_after_seconds=_retry_after_seconds(getattr(response, "headers", None)),
            )
        # A short read timeout makes cancellation responsive after headers arrive;
        # the monotonic deadline still enforces the configured total stream limit.
        if connection.sock is not None:
            connection.sock.settimeout(1.0)
        deadline = time.monotonic() + timeout
        while True:
            if cancel_event is not None and cancel_event.is_set():
                raise InferenceCancelled("Local inference was cancelled.")
            if time.monotonic() >= deadline:
                raise ProviderError("local", "inference stream timed out", retryable=True) from None
            try:
                line = response.readline(65537)
            except SocketTimeout:
                if cancel_event is not None and cancel_event.is_set():
                    raise InferenceCancelled("Local inference was cancelled.")
                if time.monotonic() >= deadline:
                    raise ProviderError("local", "inference stream timed out", retryable=True) from None
                continue
            if not line:
                break
            total_bytes += len(line)
            if total_bytes > 8_000_000 or len(line) > 65536:
                raise ProviderError("local", "stream response exceeded its size limit")
            try:
                event_line = line.decode("utf-8").strip()
            except UnicodeDecodeError:
                raise ProviderError("local", "stream event was not valid UTF-8") from None
            if not event_line or event_line.startswith(":") or not event_line.startswith("data:"):
                continue
            data = event_line[5:].strip()
            if data == "[DONE]":
                break
            try:
                payload = json.loads(data)
            except json.JSONDecodeError:
                raise ProviderError("local", "stream event was not valid JSON") from None
            if not isinstance(payload, dict):
                raise ProviderError("local", "stream event was not a JSON object")
            choices = payload.get("choices")
            if not isinstance(choices, list) or not choices or not isinstance(choices[0], dict):
                continue
            choice = choices[0]
            delta = choice.get("delta")
            chunk = delta.get("content") if isinstance(delta, dict) else None
            if not isinstance(chunk, str):
                chunk = choice.get("text")
            if not isinstance(chunk, str) or not chunk:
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
            raise ProviderError("local", "local model returned an empty streamed response")
    except InferenceCancelled:
        raise
    except ProviderError:
        raise
    except (OSError, HTTPException, TimeoutError) as exc:
        if cancel_event is not None and cancel_event.is_set():
            raise InferenceCancelled("Local inference was cancelled.") from None
        raise ProviderError(
            "local", f"loopback inference stream failed: {type(exc).__name__}", retryable=True
        ) from None
    finally:
        if response is not None:
            try:
                response.close()
            except OSError:
                pass
        try:
            connection.close()
        except OSError:
            pass


def generate_text_stream(prompt, *, json_mode=False, review=False, env=None,
                         cancel_event=None, max_output_chars=100000, sleep=time.sleep):
    """Stream the selected provider with bounded retries before the first token.

    Once any text is emitted, the stream is never restarted, preventing duplicate
    output. Cancellation and HTTP 402 are terminal. Provider/model selection is
    unchanged across attempts.
    """
    env = os.environ if env is None else env
    providers = configured_providers(env, review=review)
    if len(providers) != 1:
        role = "reviewer" if review else "coder"
        raise ProviderError(str(env.get("DW_CODING_PROVIDER", "local")), f"selected backend is not configured for {role}")
    raw_retries = env.get("DW_INFERENCE_MAX_RETRIES", "2")
    if isinstance(raw_retries, bool):
        raise ProviderError(providers[0], "DW_INFERENCE_MAX_RETRIES must be an integer")
    try:
        retries = max(0, min(int(raw_retries), 2))
    except (TypeError, ValueError):
        raise ProviderError(providers[0], "DW_INFERENCE_MAX_RETRIES must be an integer") from None
    backend = providers[0]
    model = model_for(backend, env, review=review)
    started = time.monotonic()
    for attempt in range(retries + 1):
        emitted = False
        try:
            for chunk in _openai_stream_request(
                backend, prompt, model, env, json_mode,
                cancel_event=cancel_event, max_output_chars=max_output_chars,
            ):
                emitted = True
                yield chunk
            break
        except ProviderError as exc:
            if emitted or not exc.retryable or attempt >= retries or exc.status == 402:
                raise
            if exc.retry_after_seconds is not None:
                delay = max(float(exc.retry_after_seconds), 1.0 + attempt)
            elif exc.status == 429:
                delay = 1.0 + attempt
            else:
                delay = 0.5 * (2 ** attempt)
            sleep(min(3.0, max(0.25, delay)))
    print(f"LLM stream backend={backend} model={model} elapsed={time.monotonic()-started:.1f}s", flush=True)


def probe_local_runtime(env=None):
    """Explicitly run one tiny loopback inference request; never expose its response."""
    env = os.environ if env is None else env
    status = local_runtime_status(env)
    result = {
        "backend": "loopback_only",
        "configured": status.get("configured") is True,
        "endpoint_disclosed": False,
        "external_fallback": False,
        "probe": "not_run",
        "process_health": "not_configured",
        "response_disclosed": False,
    }
    if not result["configured"]:
        result["detail"] = "Local inference is not configured; no network request was made."
        return result

    probe_env = dict(env)
    try:
        model = model_for("local", probe_env)
        tokens = max_output_tokens(probe_env)
        timeout = provider_timeout_seconds("local", probe_env)
        probe_env["DW_MAX_OUTPUT_TOKENS"] = str(min(tokens, 8))
        probe_env["DW_LOCAL_TIMEOUT_SECONDS"] = str(min(timeout, 15))
        started = time.monotonic()
        answer = _openai_request(
            "local", "Respond with the single word OK.", model, probe_env, False
        )
        elapsed_ms = max(0, int((time.monotonic() - started) * 1000))
    except ProviderError as exc:
        result.update({
            "probe": "failed",
            "process_health": "failed",
            "error": type(exc).__name__,
            "detail": "The configured local inference probe failed; inspect the local runtime configuration and server logs.",
        })
        return result

    if not isinstance(answer, str) or not answer.strip():
        result.update({
            "probe": "failed",
            "process_health": "failed",
            "error": "EmptyResponse",
            "detail": "The local inference endpoint returned no generated text.",
        })
        return result

    result.update({
        "probe": "passed",
        "process_health": "pass",
        "model_configured": True,
        "latency_ms": elapsed_ms,
        "detail": "A bounded loopback inference request completed successfully.",
    })
    return result
