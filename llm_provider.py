"""Bounded multi-provider text generation for ENCEP coding and review agents."""
import ipaddress
import json
import os
import random
import time
from urllib.parse import urlparse
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener, urlopen

DEFAULT_ORDER = ("local", "inferway", "gemini", "groq", "openrouter", "cloudflare")
REVIEW_ORDER = ("local", "groq", "openrouter", "cloudflare", "gemini", "inferway")
DEFAULT_MODELS = {"local": "local-coder", "inferway": "inferway/qwen3.8-27b-uncensored", "gemini": "gemini-3.5-flash-lite", "groq": "openai/gpt-oss-20b", "openrouter": "openrouter/free", "cloudflare": ""}
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}
KEY_NAMES = {"inferway": "INFERWAY_API_KEY", "gemini": "GEMINI_API_KEY", "groq": "GROQ_API_KEY", "openrouter": "OPENROUTER_API_KEY", "cloudflare": "CLOUDFLARE_API_TOKEN"}


def external_ai_enabled(env=None):
    """Return whether cloud inference is explicitly authorized; default is fail-closed."""
    env = os.environ if env is None else env
    return env.get("ENCEP_EXTERNAL_AI_ENABLED", "false").strip().lower() in {"1", "true", "yes", "on"}


def _require_external_ai(provider, env):
    if not external_ai_enabled(env):
        raise ProviderError(provider, "external AI is disabled; cloud provider invocation blocked")

class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class ProviderError(RuntimeError):
    def __init__(self, provider, message, status=None, retryable=False):
        super().__init__(f"{provider}: {message}")
        self.provider, self.status, self.retryable = provider, status, retryable

def configured_providers(env=None, review=False, exclude_provider=None):
    env = os.environ if env is None else env
    setting = "ENCEP_REVIEW_PROVIDER_ORDER" if review else "ENCEP_PROVIDER_ORDER"
    default = REVIEW_ORDER if review else DEFAULT_ORDER
    requested = [x.strip().lower() for x in env.get(setting, ",".join(default)).split(",")]
    external_enabled = external_ai_enabled(env)
    order = list(dict.fromkeys(x for x in requested if (x == "local" or (external_enabled and x in KEY_NAMES)) and x != (exclude_provider or "").strip().lower()))
    local_url = env.get("ENCEP_LOCAL_MODEL_URL", "").strip()
    if not local_url:
        order = [name for name in order if name != "local"]
    elif "local" not in order:
        order.insert(0, "local")
    cf_model_keys = ("ENCEP_REVIEW_CLOUDFLARE_MODEL", "CLOUDFLARE_MODEL") if review else ("ENCEP_CLOUDFLARE_MODEL", "CLOUDFLARE_MODEL")
    return [name for name in order if (
        (name == "local" and bool(local_url)) or
        (name in KEY_NAMES and env.get(KEY_NAMES[name], "").strip() and
         (name != "cloudflare" or (env.get("CLOUDFLARE_ACCOUNT_ID", "").strip() and any(env.get(k, "").strip() for k in cf_model_keys))))
    )]

def model_for(provider, env=None, review=False):
    env = os.environ if env is None else env
    prefix = "ENCEP_REVIEW_" if review else "ENCEP_"
    specific = env.get(prefix + provider.upper() + "_MODEL", "").strip()
    if specific: return specific
    if provider == "local":
        return env.get("ENCEP_LOCAL_MODEL", DEFAULT_MODELS[provider]).strip()
    if provider == "gemini":
        return env.get("GEMINI_REVIEW_MODEL" if review else "GEMINI_MODEL", DEFAULT_MODELS[provider]).strip()
    return env.get(provider.upper() + "_MODEL", DEFAULT_MODELS[provider]).strip()

def provider_timeout_seconds(provider, env=None):
    env = os.environ if env is None else env
    key = f"ENCEP_{provider.upper()}_TIMEOUT_SECONDS"
    default = env.get("ENCEP_LOCAL_TIMEOUT_SECONDS", env.get("ENCEP_PROVIDER_TIMEOUT_SECONDS", "90")) if provider == "local" else env.get("ENCEP_PROVIDER_TIMEOUT_SECONDS", "90")
    timeout = max(1, int(env.get(key, default)))
    # Local CPU inference must have a hard upper bound; environment overrides
    # may lower this limit but cannot turn a slow model into an unbounded job.
    return min(timeout, 300) if provider == "local" else timeout

def extract_text(provider, payload):
    if not isinstance(payload, dict):
        raise ProviderError(provider, "response was not a JSON object")
    candidates = []
    choices = payload.get("choices")
    if isinstance(choices, list) and choices and isinstance(choices[0], dict):
        message = choices[0].get("message", {})
        if isinstance(message, dict): candidates.append(message.get("content"))
    result = payload.get("result")
    if isinstance(result, dict):
        candidates.extend(result.get(k) for k in ("response", "text", "output"))
    candidates.append(payload.get("response"))
    for value in candidates:
        if isinstance(value, str) and value.strip():
            return value.strip()
    raise ProviderError(provider, "provider returned empty or missing generated text")

def _openai_request(provider, prompt, model, env, json_mode):
    if provider != "local":
        _require_external_ai(provider, env)
    if provider == "local":
        endpoint = env.get("ENCEP_LOCAL_MODEL_URL", "").strip()
        parsed = urlparse(endpoint)
        try:
            loopback = ipaddress.ip_address(parsed.hostname or "").is_loopback
        except ValueError:
            loopback = (parsed.hostname or "").lower() == "localhost"
        try:
            port = parsed.port
        except ValueError:
            port = None
        if parsed.scheme != "http" or not loopback or not port or parsed.username or parsed.password or parsed.query or parsed.fragment:
            raise ProviderError("local", "local model endpoint must be an explicit HTTP loopback URL with a port")
        url, key = endpoint, ""
    elif provider == "inferway":
        base = env.get("INFERWAY_BASE_URL", "https://api.inferway.ai/v1").strip().rstrip("/")
        url, key = f"{base}/chat/completions", env["INFERWAY_API_KEY"]
    elif provider == "groq":
        url, key = "https://api.groq.com/openai/v1/chat/completions", env["GROQ_API_KEY"]
    elif provider == "openrouter":
        url, key = "https://openrouter.ai/api/v1/chat/completions", env["OPENROUTER_API_KEY"]
    elif provider == "cloudflare":
        account = env["CLOUDFLARE_ACCOUNT_ID"].strip()
        url, key = f"https://api.cloudflare.com/client/v4/accounts/{account}/ai/v1/chat/completions", env["CLOUDFLARE_API_TOKEN"]
    else:
        raise ProviderError(provider, "unknown provider")
    body = {"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1,
            "max_tokens": int(env.get("ENCEP_MAX_OUTPUT_TOKENS", "12000"))}
    if json_mode: body["response_format"] = {"type": "json_object"}
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = f"Bearer {key}"
    if provider == "openrouter":
        headers["HTTP-Referer"] = env.get("OPENROUTER_SITE_URL", "https://github.com/denzumaru9/encep")
        headers["X-Title"] = "ENCEP Autonomous Engineering"
    req = Request(url, data=json.dumps(body).encode(), headers=headers, method="POST")
    try:
        timeout = provider_timeout_seconds(provider, env)
        opener = build_opener(_RejectRedirects()) if provider == "local" else None
        response_context = opener.open(req, timeout=timeout) if opener else urlopen(req, timeout=timeout)
        with response_context as response:
            raw = response.read().decode("utf-8")
    except HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise ProviderError(provider, f"HTTP {exc.code}: {detail}", exc.code, exc.code in RETRYABLE_STATUS) from exc
    except (URLError, TimeoutError, OSError) as exc:
        raise ProviderError(provider, f"network error: {str(exc)[:800]}", retryable=True) from exc
    try: return extract_text(provider, json.loads(raw))
    except json.JSONDecodeError as exc: raise ProviderError(provider, f"invalid JSON response: {exc}") from exc

def _gemini_request(prompt, model, env, json_mode):
    _require_external_ai("gemini", env)
    try:
        from google import genai
    except ImportError as exc: raise ProviderError("gemini", "google-genai SDK is not installed") from exc
    try:
        from google.genai import types
        timeout_ms = provider_timeout_seconds("gemini", env) * 1000
        client = genai.Client(
            api_key=env["GEMINI_API_KEY"],
            http_options=types.HttpOptions(timeout=timeout_ms),
        )
        config = {"max_output_tokens": int(env.get("ENCEP_MAX_OUTPUT_TOKENS", "12000"))}
        if json_mode: config["response_mime_type"] = "application/json"
        response = client.models.generate_content(model=model, contents=prompt, config=config)
    except Exception as exc:
        msg = f"{type(exc).__name__}: {str(exc)[:1000]}"
        upper = msg.upper()
        retryable = any(x in upper for x in ("429", "500", "502", "503", "504", "TIMEOUT", "UNAVAILABLE", "RESOURCE_EXHAUSTED"))
        raise ProviderError("gemini", msg, retryable=retryable) from exc
    text = (response.text or "").strip()
    if not text: raise ProviderError("gemini", "empty response")
    return text

def generate_text(prompt, *, json_mode=False, review=False, env=None, sleep=time.sleep, exclude_provider=None):
    env = os.environ if env is None else env
    providers = configured_providers(env, review=review, exclude_provider=exclude_provider)
    if not providers:
        role = "independent reviewer" if review else "coding agent"
        raise ProviderError("none", f"no eligible provider for {role}; configured coder provider is excluded when independent review is required")
    failures = []
    for provider in providers:
        model = model_for(provider, env, review=review)
        max_attempts = 1 if provider == "local" else 2
        for attempt in range(max_attempts):
            started = time.monotonic()
            try:
                timeout = provider_timeout_seconds(provider, env)
                print(f"LLM provider={provider} model={model} attempt={attempt + 1}/{max_attempts} timeout={timeout}s", flush=True)
                if provider == "gemini":
                    result = _gemini_request(prompt, model, env, json_mode)
                else:
                    result = _openai_request(provider, prompt, model, env, json_mode)
                print(f"LLM provider={provider} completed in {time.monotonic() - started:.1f}s", flush=True)
                return result, provider, model
            except ProviderError as exc:
                print(f"LLM provider={provider} failed after {time.monotonic() - started:.1f}s: {exc}", flush=True)
                failures.append(str(exc))
                if provider != "local" and attempt == 0 and exc.retryable:
                    delay = min(2 ** attempt + random.random(), 3)
                    print(f"Transient {provider} failure; retrying once in {delay:.1f}s")
                    sleep(delay)
                    continue
                print(f"Provider {provider} unavailable; failover: {exc}")
                break
    raise ProviderError("all", "all eligible providers failed: " + " | ".join(failures)[-5000:])
