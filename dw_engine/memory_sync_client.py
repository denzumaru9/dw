"""Explicit HTTPS client for the dedicated DW memory gateway.

Constructing the client performs no network activity. Callers must explicitly
invoke an operation and supply an installation credential from secure runtime
configuration; credentials are never written to the local memory database.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import random
import re
import ssl
import time
import uuid
from typing import Any, Callable
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit, urlunsplit
from urllib.request import (
    HTTPRedirectHandler,
    HTTPSHandler,
    Request,
    build_opener,
)

from .memory_sync_contracts import CURRENT_SCHEMA_VERSION, validate_event_envelope


class SyncClientError(RuntimeError):
    """Raised for invalid configuration or an invalid gateway response."""


class SyncHTTPError(SyncClientError):
    """HTTP failure with bounded, non-sensitive gateway diagnostics."""

    def __init__(
        self,
        status_code: int,
        error_code: str | None = None,
        request_id: str | None = None,
        edge_ray: str | None = None,
        server: str | None = None,
        content_type: str | None = None,
        cf_mitigated: bool = False,
        request_method: str | None = None,
        request_path: str | None = None,
    ):
        self.status_code = status_code
        self.error_code = error_code
        self.request_id = request_id
        self.edge_ray = edge_ray
        self.server = server
        self.content_type = content_type
        self.cf_mitigated = cf_mitigated
        self.request_method = request_method
        self.request_path = request_path
        details = f"Memory gateway returned HTTP {status_code}"
        if error_code:
            details += f" ({error_code})"
        super().__init__(details + ".")


class _NoRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class MemorySyncClient:
    MAX_RESPONSE_BYTES = 1_048_576
    MAX_REQUEST_BYTES = 1_048_576
    MAX_BATCH_EVENTS = 100
    MAX_DOWNLOAD_PAGE_SIZE = 50
    RETRYABLE_STATUSES = {408, 425, 429, 500, 502, 503, 504}

    def __init__(
        self,
        endpoint: str,
        installation_token: str,
        *,
        timeout: float = 10.0,
        max_attempts: int = 3,
        transport: Callable | None = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: Callable[[float], float] | None = None,
        installation_id: str | None = None,
    ):
        if not isinstance(endpoint, str):
            raise SyncClientError("Gateway endpoint must be an HTTPS URL.")
        try:
            parsed = urlsplit(endpoint)
            hostname = parsed.hostname
            port = parsed.port
        except ValueError:
            raise SyncClientError("Gateway endpoint is malformed.") from None
        if (
            parsed.scheme.lower() != "https"
            or not hostname
            or (port is not None and not 1 <= port <= 65535)
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
            or any(segment == ".." for segment in parsed.path.split("/"))
        ):
            raise SyncClientError("Gateway endpoint must be a fixed HTTPS origin without credentials, traversal, or query.")
        if not isinstance(installation_token, str) or not re.fullmatch(r"[A-Za-z0-9._~+/=-]{32,4096}", installation_token):
            raise SyncClientError("A bounded installation credential is required.")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or not 1 <= timeout <= 60:
            raise SyncClientError("Timeout must be between 1 and 60 seconds.")
        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int) or not 1 <= max_attempts <= 5:
            raise SyncClientError("Retry attempts must be between 1 and 5.")
        self.endpoint = urlunsplit((parsed.scheme, parsed.netloc, parsed.path.rstrip("/"), "", ""))
        self._installation_token = installation_token
        self.installation_id = None
        selected_installation_id = installation_id or os.environ.get("DW_MEMORY_INSTALLATION_ID")
        if selected_installation_id is not None:
            self.set_installation_id(selected_installation_id)
        self.timeout = float(timeout)
        self.max_attempts = max_attempts
        self._transport = transport or self._https_transport
        self._sleep = sleep
        self._jitter = jitter or (lambda maximum: random.uniform(0, maximum))

    @classmethod
    def _https_transport(cls, method: str, url: str, headers: dict, body: bytes | None, timeout: float):
        request = Request(url, data=body, headers=headers, method=method)
        opener = build_opener(
            HTTPSHandler(context=ssl.create_default_context()),
            _NoRedirectHandler(),
        )
        try:
            with opener.open(request, timeout=timeout) as response:
                return response.status, response.read(cls.MAX_RESPONSE_BYTES + 1), dict(response.headers.items())
        except HTTPError as error:
            return error.code, error.read(cls.MAX_RESPONSE_BYTES + 1), dict(error.headers.items())

    def set_installation_id(self, installation_id: str) -> None:
        if not isinstance(installation_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,96}", installation_id):
            raise SyncClientError("A valid installation ID is required for signed memory requests.")
        self.installation_id = installation_id

    def _request_json(self, method: str, path: str, *, query: dict | None = None, payload: dict | None = None) -> dict:
        if (not path.startswith("/v1/memory/") and path != "/v1/terminal/inference") or "://" in path or ".." in path:
            raise SyncClientError("Gateway path is not approved.")
        url = self.endpoint + path
        if query:
            url += "?" + urlencode(query)
        body = None if payload is None else json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode("utf-8")
        if body is not None and len(body) > self.MAX_REQUEST_BYTES:
            raise SyncClientError("Memory gateway request exceeds the configured size limit.")
        if not self.installation_id:
            raise SyncClientError("A valid installation ID is required for signed memory requests.")
        parsed_url = urlsplit(url)
        path_and_query = parsed_url.path + (("?" + parsed_url.query) if parsed_url.query else "")
        body_digest = hashlib.sha256(body or b"").hexdigest()
        last_error: Exception | None = None
        for attempt in range(self.max_attempts):
            timestamp = str(int(time.time()))
            nonce = str(uuid.uuid4())
            key_id = "installation-v1"
            canonical = "\n".join((
                method.upper(),
                path_and_query,
                timestamp,
                nonce,
                body_digest,
                self.installation_id,
                key_id,
            ))
            signature = hmac.new(
                self._installation_token.encode("utf-8"),
                canonical.encode("utf-8"),
                hashlib.sha256,
            ).hexdigest()
            headers = {
                "Accept": "application/json",
                "User-Agent": "DW-MemorySyncClient/1.0",
                "Authorization": f"Bearer {self._installation_token}",
                "X-DW-Installation-ID": self.installation_id,
                "X-DW-Gateway-Key-ID": key_id,
                "X-DW-Gateway-Timestamp": timestamp,
                "X-DW-Gateway-Nonce": nonce,
                "X-DW-Body-SHA256": body_digest,
                "X-DW-Gateway-Signature": signature,
            }
            if body is not None:
                headers["Content-Type"] = "application/json"
            try:
                transport_result = self._transport(method, url, headers, body, self.timeout)
                if not isinstance(transport_result, tuple) or len(transport_result) not in (2, 3):
                    raise SyncClientError("Memory gateway transport returned an invalid response.")
                status, response_body = transport_result[:2]
                response_headers = transport_result[2] if len(transport_result) == 3 else {}
                if not isinstance(response_headers, dict):
                    raise SyncClientError("Memory gateway transport returned invalid response metadata.")
                normalized_headers = {
                    str(key).lower(): value for key, value in response_headers.items()
                    if isinstance(key, str)
                }
                request_id_value = normalized_headers.get("x-request-id")
                request_id = (
                    request_id_value.strip()
                    if isinstance(request_id_value, str)
                    and re.fullmatch(r"[A-Za-z0-9._:-]{1,128}", request_id_value.strip())
                    else None
                )
                edge_ray_value = normalized_headers.get("cf-ray")
                edge_ray = (
                    edge_ray_value.strip()
                    if isinstance(edge_ray_value, str)
                    and re.fullmatch(r"[A-Fa-f0-9]{16,32}-[A-Za-z0-9]{3,5}", edge_ray_value.strip())
                    else None
                )
                server_value = normalized_headers.get("server")
                server = (
                    server_value.strip().lower()
                    if isinstance(server_value, str)
                    and re.fullmatch(r"[A-Za-z0-9._-]{1,64}", server_value.strip())
                    else None
                )
                content_type_value = normalized_headers.get("content-type")
                content_type = None
                if isinstance(content_type_value, str):
                    media_type = content_type_value.split(";", 1)[0].strip().lower()
                    if re.fullmatch(r"[a-z0-9.+-]+/[a-z0-9.+-]+", media_type):
                        content_type = media_type
                cf_mitigated = normalized_headers.get("cf-mitigated") == "challenge"
                error_code = None
                if isinstance(response_body, bytes) and len(response_body) <= 16_384:
                    try:
                        error_payload = json.loads(response_body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        error_payload = None
                    if isinstance(error_payload, dict):
                        candidate = error_payload.get("error")
                        if isinstance(candidate, str) and re.fullmatch(r"[a-z0-9_]{1,64}", candidate):
                            error_code = candidate
            except (TimeoutError, OSError) as exc:
                last_error = exc
                if attempt + 1 >= self.max_attempts:
                    raise SyncClientError("Memory gateway request failed after bounded retries.") from None
                maximum = min(0.25 * (2 ** attempt), 4.0)
                self._sleep(max(0.0, min(float(self._jitter(maximum)), maximum)))
                continue
            if not isinstance(status, int) or isinstance(status, bool):
                raise SyncClientError("Memory gateway transport returned an invalid status.")
            if status in self.RETRYABLE_STATUSES:
                if attempt + 1 >= self.max_attempts:
                    raise SyncHTTPError(
                        status, error_code, request_id, edge_ray, server, content_type,
                        cf_mitigated, method.upper(), path if re.fullmatch(r"/v1/memory/[a-z0-9:/-]{1,64}", path) else None,
                    )
                maximum = min(0.25 * (2 ** attempt), 4.0)
                self._sleep(max(0.0, min(float(self._jitter(maximum)), maximum)))
                continue
            if status < 200 or status >= 300:
                raise SyncHTTPError(
                        status, error_code, request_id, edge_ray, server, content_type,
                        cf_mitigated, method.upper(), path if re.fullmatch(r"/v1/memory/[a-z0-9:/-]{1,64}", path) else None,
                    )
            if not isinstance(response_body, bytes) or len(response_body) > self.MAX_RESPONSE_BYTES:
                raise SyncClientError("Memory gateway response exceeds the configured size limit.")
            try:
                result = json.loads(response_body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise SyncClientError("Memory gateway returned invalid JSON.") from None
            if not isinstance(result, dict):
                raise SyncClientError("Memory gateway response must be a JSON object.")
            return result
        raise SyncClientError("Memory gateway request failed.") from last_error

    def terminal_inference(self, prompt: str, *, max_tokens: int = 700, temperature: float = 0.1) -> dict[str, str]:
        """Call the authenticated, bounded Workers AI fallback exactly once."""
        if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 20_000:
            raise ValueError("Inference prompt must contain 1 to 20,000 characters.")
        if isinstance(max_tokens, bool) or not isinstance(max_tokens, int) or not 1 <= max_tokens <= 2048:
            raise ValueError("Inference token limit must be between 1 and 2048.")
        if isinstance(temperature, bool) or not isinstance(temperature, (int, float)) or not 0 <= temperature <= 1:
            raise ValueError("Inference temperature must be between 0 and 1.")
        result = self._request_json(
            "POST", "/v1/terminal/inference",
            payload={"prompt": prompt, "max_tokens": max_tokens, "temperature": temperature},
        )
        text = result.get("text")
        model = result.get("model")
        if not isinstance(text, str) or not text.strip() or not isinstance(model, str) or not model.strip():
            raise SyncClientError("Workers AI gateway returned an invalid inference result.")
        return {"text": text.strip(), "model": model.strip()}

    def upload_batch(self, events: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
        if not isinstance(events, list) or not 1 <= len(events) <= self.MAX_BATCH_EVENTS:
            raise ValueError("Upload batch must contain 1 to 100 events.")
        event_ids = set()
        for event in events:
            validate_event_envelope(event)
            if event["event_id"] in event_ids:
                raise SyncClientError("Upload batch contains a duplicate event ID.")
            event_ids.add(event["event_id"])
        result = self._request_json(
            "POST", "/v1/memory/events:batch", payload={"events": events}
        )
        accepted = result.get("accepted")
        # The service rejects a batch atomically with an HTTP error, so its
        # successful response has no rejected list. Accept an explicit empty
        # list too for compatible gateways.
        rejected = result.get("rejected", [])
        if not isinstance(accepted, list) or not isinstance(rejected, list):
            raise SyncClientError("Upload response has an invalid acknowledgement shape.")
        normalized_accepted = []
        accepted_ids = set()
        server_sequences = set()
        for item in accepted:
            if (
                not isinstance(item, dict)
                or set(item) not in (
                    {"event_id", "server_sequence"},
                    {"event_id", "server_sequence", "duplicate"},
                )
            ):
                raise SyncClientError("Upload acknowledgement is malformed.")
            event_id = item["event_id"]
            sequence = item["server_sequence"]
            duplicate = item.get("duplicate", False)
            if not isinstance(duplicate, bool):
                raise SyncClientError("Upload acknowledgement duplicate marker is invalid.")
            if (
                not isinstance(event_id, str)
                or event_id not in event_ids
                or event_id in accepted_ids
                or isinstance(sequence, bool)
                or not isinstance(sequence, int)
                or sequence < 1
                or sequence in server_sequences
            ):
                raise SyncClientError("Upload acknowledgement does not match the submitted batch.")
            accepted_ids.add(event_id)
            server_sequences.add(sequence)
            normalized_accepted.append({"event_id": event_id, "server_sequence": sequence})
        normalized_rejected = []
        rejected_ids = set()
        for item in rejected:
            if not isinstance(item, dict) or set(item) != {"event_id", "code"}:
                raise SyncClientError("Upload rejection is malformed.")
            event_id, code = item["event_id"], item["code"]
            if (
                not isinstance(event_id, str)
                or event_id not in event_ids
                or event_id in accepted_ids
                or event_id in rejected_ids
                or not isinstance(code, str)
                or not code
                or len(code) > 64
            ):
                raise SyncClientError("Upload rejection does not match the submitted batch.")
            rejected_ids.add(event_id)
            normalized_rejected.append({"event_id": event_id, "code": code})
        if accepted_ids | rejected_ids != event_ids:
            raise SyncClientError("Upload response omitted one or more submitted events.")
        return {"accepted": normalized_accepted, "rejected": normalized_rejected}

    def fetch_events(self, *, after: int, limit: int = 50) -> dict[str, Any]:
        if isinstance(after, bool) or not isinstance(after, int) or after < 0:
            raise ValueError("Download cursor must be a non-negative integer.")
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= self.MAX_DOWNLOAD_PAGE_SIZE:
            raise ValueError("Download page limit must be between 1 and 50.")
        result = self._request_json(
            "GET", "/v1/memory/events", query={"after": after, "limit": limit}
        )
        events = result.get("events")
        next_cursor = result.get("next_cursor")
        has_more = result.get("has_more")
        tombstone_cutoff = result.get("tombstone_through_server_sequence")
        if (
            not isinstance(events, list)
            or len(events) > limit
            or isinstance(next_cursor, bool)
            or not isinstance(next_cursor, int)
            or next_cursor < after
            or not isinstance(has_more, bool)
            or isinstance(tombstone_cutoff, bool)
            or not isinstance(tombstone_cutoff, int)
            or tombstone_cutoff < 0
        ):
            raise SyncClientError("Download response has an invalid page shape.")
        previous_sequence = after
        normalized = []
        for item in events:
            if not isinstance(item, dict):
                raise SyncClientError("Downloaded event is malformed.")
            item_keys = set(item)
            if item_keys not in (
                {"server_sequence", "envelope"},
                {"server_sequence", "envelope", "previous_event_digest", "event_digest"},
            ):
                raise SyncClientError("Downloaded event is malformed.")
            if "previous_event_digest" in item and (
                not isinstance(item["previous_event_digest"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["previous_event_digest"])
                or not isinstance(item["event_digest"], str)
                or not re.fullmatch(r"[0-9a-f]{64}", item["event_digest"])
            ):
                raise SyncClientError("Downloaded event integrity metadata is malformed.")
            sequence = item["server_sequence"]
            if isinstance(sequence, bool) or not isinstance(sequence, int) or sequence <= previous_sequence:
                raise SyncClientError("Downloaded server sequences are not strictly increasing.")
            normalized.append({"server_sequence": sequence, "envelope": item["envelope"]})
            previous_sequence = sequence
        expected_cursor = previous_sequence if normalized else max(after, tombstone_cutoff)
        if next_cursor != expected_cursor or (has_more and not normalized):
            raise SyncClientError("Download cursor does not match the returned page.")
        return {
            "events": normalized,
            "next_cursor": next_cursor,
            "has_more": has_more,
            "tombstone_through_server_sequence": tombstone_cutoff,
        }

    def sync_state(self) -> dict[str, Any]:
        result = self._request_json("GET", "/v1/memory/sync-state")
        schema_version = result.get("schema_version")
        tombstone_cutoff = result.get("tombstone_through_server_sequence")
        if (
            isinstance(schema_version, bool)
            or not isinstance(schema_version, int)
            or schema_version != CURRENT_SCHEMA_VERSION
        ):
            raise SyncClientError("Sync state has an unsupported schema version.")
        if (
            isinstance(tombstone_cutoff, bool)
            or not isinstance(tombstone_cutoff, int)
            or tombstone_cutoff < 0
        ):
            raise SyncClientError("Sync state has an invalid tombstone cutoff.")
        return result

    def load_task_ledger_snapshot(self) -> dict[str, Any] | None:
        """Load the latest authenticated and encrypted task-ledger snapshot."""
        try:
            result = self._request_json("GET", "/v1/memory/snapshots/latest")
        except SyncHTTPError as exc:
            if exc.status_code == 404:
                return None
            raise
        version, payload = result.get("snapshot_version"), result.get("payload")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1 or not isinstance(payload, dict):
            raise SyncClientError("Task ledger snapshot response is malformed.")
        return {"snapshot_version": version, "payload": payload}

    def save_task_ledger_snapshot(self, payload: dict[str, Any], *, expected_version: int) -> dict[str, Any]:
        """Persist a versioned ledger snapshot using compare-and-swap."""
        if isinstance(expected_version, bool) or not isinstance(expected_version, int) or expected_version < 0:
            raise ValueError("Snapshot version must be a non-negative integer.")
        result = self._request_json("POST", "/v1/memory/snapshots",
                                    payload={"expected_version": expected_version, "payload": payload})
        version = result.get("snapshot_version")
        if isinstance(version, bool) or not isinstance(version, int) or version < 1:
            raise SyncClientError("Task ledger snapshot acknowledgement is malformed.")
        return {"snapshot_version": version, "created": bool(result.get("created", False))}
