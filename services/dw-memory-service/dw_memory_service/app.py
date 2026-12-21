"""Narrow HTTPS memory API; no repository, shell, or administrative surface."""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from typing import Iterator
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from psycopg import Error as PsycopgError, errors as psycopg_errors

from .db import connect_database
from .encryption import EncryptionError, EncryptionKeyring
from .events import (
    MemoryEventError,
    download_events,
    ingest_event_batch,
    read_sync_state,
)
from .gateway_auth import (
    GatewayAuthError,
    authenticate_gateway_request,
    parse_gateway_keyring,
)


MAX_REQUEST_BYTES = 1_048_576
MAX_QUERY_BYTES = 2_048
MAX_RESPONSE_BYTES = 1_048_576
app = FastAPI(
    title="DW Memory Service",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def _json(payload: dict, status: int, request_id: str) -> JSONResponse:
    headers = {
        "cache-control": "no-store",
        "x-content-type-options": "nosniff",
        "referrer-policy": "no-referrer",
        "x-request-id": request_id,
    }
    response = JSONResponse(payload, status_code=status, headers=headers)
    if len(response.body) > MAX_RESPONSE_BYTES:
        return JSONResponse({"error": "response_too_large"}, status_code=502, headers=headers)
    return response


def _runtime_keyrings() -> tuple[dict[str, bytes], EncryptionKeyring]:
    gateway = parse_gateway_keyring(os.environ.get("DW_GATEWAY_HMAC_KEYS"))
    encryption = EncryptionKeyring.from_env(
        os.environ.get("DW_MEMORY_ENCRYPTION_KEYS"),
        os.environ.get("DW_MEMORY_ENCRYPTION_ACTIVE_KEY_ID"),
    )
    return gateway, encryption


@contextmanager
def _database() -> Iterator:
    connection = connect_database()
    try:
        yield connection
    finally:
        connection.close()


class _BodyTooLarge(Exception):
    pass


class RequestGuardMiddleware:
    """Pure ASGI guard that enforces route and streaming body limits."""

    def __init__(self, application):
        self.application = application

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.application(scope, receive, send)
            return

        request_id = str(uuid4())
        scope.setdefault("state", {})["request_id"] = request_id
        path = scope.get("path", "/")
        method = scope.get("method", "GET").upper()
        route_methods = {
            "/v1/memory/events:batch": "POST",
            "/v1/memory/events": "GET",
            "/v1/memory/sync-state": "GET",
            "/v1/health": "GET",
            "/v1/ready": "GET",
        }
        expected_method = route_methods.get(path)
        if expected_method is None:
            await self._respond(scope, receive, send, 404, "not_found", request_id)
            return
        if method != expected_method:
            await self._respond(scope, receive, send, 405, "method_not_allowed", request_id)
            return

        raw_headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        raw_query = scope.get("query_string", b"")
        if len(raw_query) > MAX_QUERY_BYTES:
            await self._respond(scope, receive, send, 400, "query_too_large", request_id)
            return
        try:
            query_text = raw_query.decode("ascii")
        except UnicodeDecodeError:
            await self._respond(scope, receive, send, 400, "invalid_query", request_id)
            return
        from urllib.parse import parse_qsl
        query_items = parse_qsl(query_text, keep_blank_values=True, strict_parsing=bool(query_text))
        if path == "/v1/memory/events":
            keys = [key for key, _ in query_items]
            query = dict(query_items)
            if (
                len(query_items) != 2
                or set(keys) != {"after", "limit"}
                or len(set(keys)) != 2
                or not query["after"].isascii()
                or not query["after"].isdecimal()
                or len(query["after"]) > 19
                or not query["limit"].isascii()
                or not query["limit"].isdecimal()
                or len(query["limit"]) > 3
                or int(query["after"]) > 9_223_372_036_854_775_807
                or not 1 <= int(query["limit"]) <= 50
            ):
                await self._respond(scope, receive, send, 400, "invalid_query", request_id)
                return
        elif query_items:
            await self._respond(scope, receive, send, 400, "unexpected_query", request_id)
            return

        content_length = raw_headers.get("content-length")
        if content_length is not None:
            if not content_length.isascii() or not content_length.isdecimal() or len(content_length) > 10:
                await self._respond(scope, receive, send, 400, "invalid_content_length", request_id)
                return
            if int(content_length) > MAX_REQUEST_BYTES:
                await self._respond(scope, receive, send, 413, "request_too_large", request_id)
                return

        if method == "POST":
            media_type = raw_headers.get("content-type", "").split(";", 1)[0].strip().lower()
            if media_type != "application/json":
                await self._respond(scope, receive, send, 415, "invalid_content_type", request_id)
                return
        elif content_length not in (None, "0") or "transfer-encoding" in raw_headers:
            await self._respond(scope, receive, send, 400, "unexpected_request_body", request_id)
            return

        total_bytes = 0
        response_started = False

        async def limited_receive():
            nonlocal total_bytes
            message = await receive()
            if message.get("type") == "http.request":
                total_bytes += len(message.get("body", b""))
                if total_bytes > MAX_REQUEST_BYTES:
                    raise _BodyTooLarge()
            return message

        async def guarded_send(message):
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
                headers = list(message.get("headers", []))
                present = {key.lower() for key, _ in headers}
                defaults = (
                    (b"cache-control", b"no-store"),
                    (b"x-content-type-options", b"nosniff"),
                    (b"referrer-policy", b"no-referrer"),
                    (b"x-request-id", request_id.encode("ascii")),
                )
                for key, value in defaults:
                    if key not in present:
                        headers.append((key, value))
                message["headers"] = headers
            await send(message)

        try:
            await self.application(scope, limited_receive, guarded_send)
        except _BodyTooLarge:
            if not response_started:
                await self._respond(scope, receive, send, 413, "request_too_large", request_id)

    @staticmethod
    async def _respond(scope, receive, send, status, code, request_id):
        response = JSONResponse(
            {"error": code},
            status_code=status,
            headers={
                "cache-control": "no-store",
                "x-content-type-options": "nosniff",
                "referrer-policy": "no-referrer",
                "x-request-id": request_id,
            },
        )
        await response(scope, receive, send)


app.add_middleware(RequestGuardMiddleware)

@app.get("/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "dw-memory-service"}


@app.get("/v1/ready")
def ready(request: Request):
    try:
        _runtime_keyrings()
        with _database() as connection:
            tables = connection.execute(
                "SELECT to_regclass('dw_installations'), to_regclass('dw_memory_events')"
            ).fetchone()
            if not tables or not all(tables):
                raise RuntimeError("schema_not_ready")
        return _json({"status": "ready", "service": "dw-memory-service"}, 200, request.state.request_id)
    except (GatewayAuthError, EncryptionError, RuntimeError, PsycopgError):
        return _json({"status": "not_ready", "service": "dw-memory-service"}, 503, request.state.request_id)


def _authenticate(request: Request, body: bytes):
    gateway_keys, encryption_keys = _runtime_keyrings()
    with _database() as connection:
        identity = authenticate_gateway_request(
            connection,
            request.method,
            request.url.path + (("?" + request.url.query) if request.url.query else ""),
            request.headers,
            body,
            gateway_keys,
        )
    return identity, encryption_keys


@app.post("/v1/memory/events:batch")
async def upload_events(request: Request):
    body = await request.body()
    try:
        identity, encryption_keys = _authenticate(request, body)
        parsed = json.loads(body)
        if not isinstance(parsed, dict) or set(parsed) != {"events"}:
            raise MemoryEventError(400, "invalid_event_batch")
        with _database() as connection:
            result = ingest_event_batch(
                connection,
                owner_id=identity.owner_id,
                installation_id=identity.installation_id,
                events=parsed["events"],
                keyring=encryption_keys,
            )
        return _json(result, 200, request.state.request_id)
    except GatewayAuthError as exc:
        return _json({"error": exc.code}, exc.status_code, request.state.request_id)
    except MemoryEventError as exc:
        return _json({"error": exc.code}, exc.status_code, request.state.request_id)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return _json({"error": "invalid_json"}, 400, request.state.request_id)
    except psycopg_errors.UniqueViolation:
        return _json({"error": "event_conflict"}, 409, request.state.request_id)
    except (EncryptionError, RuntimeError, PsycopgError):
        return _json({"error": "memory_service_unavailable"}, 503, request.state.request_id)


@app.get("/v1/memory/events")
def get_events(request: Request, after: int, limit: int):
    try:
        identity, encryption_keys = _authenticate(request, b"")
        with _database() as connection:
            result = download_events(
                connection,
                owner_id=identity.owner_id,
                installation_id=identity.installation_id,
                after=after,
                limit=limit,
                keyring=encryption_keys,
            )
        return _json(result, 200, request.state.request_id)
    except GatewayAuthError as exc:
        return _json({"error": exc.code}, exc.status_code, request.state.request_id)
    except MemoryEventError as exc:
        return _json({"error": exc.code}, exc.status_code, request.state.request_id)
    except (EncryptionError, RuntimeError, PsycopgError):
        return _json({"error": "memory_service_unavailable"}, 503, request.state.request_id)


@app.get("/v1/memory/sync-state")
def get_sync_state(request: Request):
    try:
        identity, _ = _authenticate(request, b"")
        with _database() as connection:
            state = read_sync_state(
                connection,
                owner_id=identity.owner_id,
                installation_id=identity.installation_id,
            )
        return _json({
            **state,
            "schema_version": 1,
        }, 200, request.state.request_id)
    except GatewayAuthError as exc:
        return _json({"error": exc.code}, exc.status_code, request.state.request_id)
    except MemoryEventError as exc:
        return _json({"error": exc.code}, exc.status_code, request.state.request_id)
    except (EncryptionError, RuntimeError, PsycopgError):
        return _json({"error": "memory_service_unavailable"}, 503, request.state.request_id)
