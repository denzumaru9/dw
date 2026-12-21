import asyncio
import os
import unittest
from unittest.mock import patch

from dw_memory_service.app import MAX_REQUEST_BYTES, MAX_RESPONSE_BYTES, _json, app


async def invoke_app(*, method, path, query=b"", headers=None, body=b""):
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "https",
        "path": path,
        "raw_path": path.encode("ascii"),
        "query_string": query,
        "root_path": "",
        "headers": [(k.lower().encode("latin-1"), v.encode("latin-1"))
                    for k, v in (headers or {}).items()],
        "client": ("127.0.0.1", 12345),
        "server": ("localhost", 443),
        "state": {},
    }
    messages = []
    delivered = False

    async def receive():
        nonlocal delivered
        if delivered:
            return {"type": "http.disconnect"}
        delivered = True
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message):
        messages.append(message)

    await app(scope, receive, send)
    status = next(m["status"] for m in messages if m["type"] == "http.response.start")
    payload = b"".join(m.get("body", b"") for m in messages if m["type"] == "http.response.body")
    return status, payload


class MemoryApiMiddlewareTests(unittest.TestCase):
    def test_streaming_body_limit_rejects_chunked_oversized_upload(self):
        status, payload = asyncio.run(invoke_app(
            method="POST",
            path="/v1/memory/events:batch",
            headers={"content-type": "application/json"},
            body=b"x" * (MAX_REQUEST_BYTES + 1),
        ))
        self.assertEqual(status, 413)
        self.assertIn(b"request_too_large", payload)

    def test_json_response_cap_rejects_oversized_serialization(self):
        response = _json({"payload": "x" * MAX_RESPONSE_BYTES}, 200, "request-01")
        self.assertEqual(response.status_code, 502)
        self.assertIn(b"response_too_large", response.body)

    def test_api_rejects_duplicate_or_extra_download_query_parameters(self):
        status, payload = asyncio.run(invoke_app(
            method="GET",
            path="/v1/memory/events",
            query=b"after=0&limit=10&limit=20",
        ))
        self.assertEqual(status, 400)
        self.assertIn(b"invalid_query", payload)


    def test_api_rejects_oversized_query_before_parsing(self):
        status, payload = asyncio.run(invoke_app(
            method="GET",
            path="/v1/memory/events",
            query=b"after=" + (b"9" * 3_000) + b"&limit=10",
        ))
        self.assertEqual(status, 400)
        self.assertIn(b"query_too_large", payload)

    def test_api_rejects_download_pages_over_service_response_budget(self):
        status, payload = asyncio.run(invoke_app(
            method="GET",
            path="/v1/memory/events",
            query=b"after=0&limit=51",
        ))
        self.assertEqual(status, 400)
        self.assertIn(b"invalid_query", payload)

    def test_liveness_and_readiness_do_not_disclose_configuration(self):
        status, payload = asyncio.run(invoke_app(method="GET", path="/v1/health"))
        self.assertEqual(status, 200)
        self.assertIn(b'"status":"ok"', payload)
        with patch.dict(os.environ, {}, clear=True):
            status, payload = asyncio.run(invoke_app(method="GET", path="/v1/ready"))
        self.assertEqual(status, 503)
        self.assertIn(b"not_ready", payload)
        self.assertNotIn(b"DATABASE_URL", payload)
        self.assertNotIn(b"DW_GATEWAY_HMAC_KEYS", payload)

    def test_api_rejects_wrong_method_before_database_access(self):
        status, payload = asyncio.run(invoke_app(
            method="POST",
            path="/v1/memory/sync-state",
        ))
        self.assertEqual(status, 405)
        self.assertIn(b"method_not_allowed", payload)


if __name__ == "__main__":
    unittest.main()
