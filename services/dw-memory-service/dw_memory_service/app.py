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
app = FastAPI(
    title="DW Memory Service",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


def _json(payload: dict, status: int, request_id: str) -> JSONResponse:
    return JSONResponse(
        payload,
        status_code=status,
        headers={
            "cache-control": "no-store",
            "x-content-type-options": "nosniff",
            "referrer-policy": "no-referrer",
            "x-request-id": request_id,
        },
    )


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


@app.middleware("http")
async def request_limits(request: Request, call_next):
    request_id = str(uuid4())
    request.state.request_id = request_id
    if request.method not in {"GET", "POST"}:
        return _json({"error": "method_not_allowed"}, 405, request_id)
    route_methods = {
        "/v1/memory/events:batch": "POST",
        "/v1/memory/events": "GET",
        "/v1/memory/sync-state": "GET",
        "/v1/health": "GET",
    }
    expected_method = route_methods.get(request.url.path)
    if expected_method is None:
        return _json({"error": "not_found"}, 404, request_id)
    if request.method != expected_method:
        return _json({"error": "method_not_allowed"}, 405, request_id)
    query_items = list(request.query_params.multi_items())
    if request.url.path == "/v1/memory/events":
        if (
            len(query_items) != 2
            or {key for key, _ in query_items} != {"after", "limit"}
            or len({key for key, _ in query_items}) != 2
        ):
            return _json({"error": "invalid_query"}, 400, request_id)
        query = dict(query_items)
        if (
            not query["after"].isascii() or not query["after"].isdecimal()
            or not query["limit"].isascii() or not query["limit"].isdecimal()
            or int(query["after"]) > 9_223_372_036_854_775_807
            or not 1 <= int(query["limit"]) <= 500
        ):
            return _json({"error": "invalid_query"}, 400, request_id)
    elif query_items:
        return _json({"error": "unexpected_query"}, 400, request_id)
    if request.method == "GET" and (
        request.headers.get("content-length") not in (None, "0")
        or request.headers.get("transfer-encoding") is not None
    ):
        return _json({"error": "unexpected_request_body"}, 400, request_id)
    raw_length = request.headers.get("content-length")
    if raw_length is not None:
        if not raw_length.isascii() or not raw_length.isdecimal():
            return _json({"error": "invalid_content_length"}, 400, request_id)
        if int(raw_length) > MAX_REQUEST_BYTES:
            return _json({"error": "request_too_large"}, 413, request_id)
    if request.method == "POST":
        if request.headers.get("content-type", "").split(";", 1)[0].strip().lower() != "application/json":
            return _json({"error": "invalid_content_type"}, 415, request_id)
        body_buffer = bytearray()
        async for chunk in request.stream():
            if len(body_buffer) + len(chunk) > MAX_REQUEST_BYTES:
                return _json({"error": "request_too_large"}, 413, request_id)
            body_buffer.extend(chunk)
        body = bytes(body_buffer)
        if raw_length is not None and int(raw_length) != len(body):
            return _json({"error": "invalid_content_length"}, 400, request_id)
        request._body = body
    response = await call_next(request)
    response.headers.setdefault("cache-control", "no-store")
    response.headers.setdefault("x-content-type-options", "nosniff")
    response.headers.setdefault("referrer-policy", "no-referrer")
    response.headers.setdefault("x-request-id", request_id)
    return response


@app.get("/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "service": "dw-memory-service"}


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
