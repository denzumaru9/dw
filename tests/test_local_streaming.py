import json
import unittest
from threading import Event
from socket import timeout as SocketTimeout
from unittest.mock import patch

from dw_engine.conversation import (
    ConversationConfig,
    ConversationEngine,
    ConversationUnavailable,
)
from llm_provider import InferenceCancelled, ProviderError, generate_text_stream


def configured_env():
    return {
        "DW_LOCAL_MODEL_URL": "http://127.0.0.1:11434/v1/chat/completions",
        "DW_LOCAL_MODEL": "test-local-model",
        "DW_LOCAL_TIMEOUT_SECONDS": "20",
    }


class FakeSocket:
    def __init__(self):
        self.timeout = None

    def settimeout(self, value):
        self.timeout = value


class FakeResponse:
    status = 200

    def __init__(self, lines=(), on_read=None):
        self.lines = list(lines)
        self.on_read = on_read
        self.closed = False

    def readline(self, limit):
        if not self.lines:
            return b""
        line = self.lines.pop(0)
        if self.on_read is not None:
            callback, self.on_read = self.on_read, None
            callback()
        return line

    def close(self):
        self.closed = True


class FakeConnection:
    def __init__(self, response):
        self.response = response
        self.sock = FakeSocket()
        self.request_args = None
        self.closed = False

    def request(self, method, path, *, body, headers):
        self.request_args = (method, path, body, headers)

    def getresponse(self):
        return self.response

    def close(self):
        self.closed = True


class LocalInferenceStreamingTests(unittest.TestCase):
    def test_stream_parses_sse_chunks_and_uses_no_authorization_header(self):
        response = FakeResponse([
            b'data: {"choices":[{"delta":{"content":"Halo "}}]}\n',
            b'data: {"choices":[{"delta":{"content":"DW"}}]}\n',
            b"data: [DONE]\n",
        ])
        connection = FakeConnection(response)
        with patch("llm_provider.HTTPConnection", return_value=connection):
            chunks = list(generate_text_stream("prompt", env=configured_env()))

        self.assertEqual(chunks, ["Halo ", "DW"])
        method, path, body, headers = connection.request_args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertTrue(json.loads(body)["stream"])
        self.assertEqual(headers["Accept"], "text/event-stream")
        self.assertNotIn("Authorization", headers)
        self.assertEqual(connection.sock.timeout, 1.0)
        self.assertTrue(response.closed)
        self.assertTrue(connection.closed)

    def test_stream_retries_transient_429_before_first_token(self):
        env = {"DW_CODING_PROVIDER": "inferway", "DW_INFERENCE_MAX_RETRIES": "1"}
        waits = []

        def rate_limited(*_args, **_kwargs):
            raise ProviderError("inferway", "HTTP 429", 429, True, retry_after_seconds=30)
            yield ""

        def recovered(*_args, **_kwargs):
            yield "recovered"

        with patch("llm_provider.configured_providers", return_value=["inferway"]), patch(
            "llm_provider.model_for", return_value="qwen/test"
        ), patch(
            "llm_provider._openai_stream_request", side_effect=[rate_limited(), recovered()]
        ) as request:
            chunks = list(generate_text_stream("prompt", env=env, sleep=waits.append))
        self.assertEqual(chunks, ["recovered"])
        self.assertEqual(request.call_count, 2)
        self.assertEqual(waits, [3.0])

    def test_stream_uses_two_bounded_rate_limit_retries_by_default(self):
        env = {"DW_CODING_PROVIDER": "inferway"}
        waits = []

        def rate_limited(*_args, **_kwargs):
            raise ProviderError("inferway", "HTTP 429", 429, True, retry_after_seconds=1)
            yield ""

        def recovered(*_args, **_kwargs):
            yield "recovered"

        with patch("llm_provider.configured_providers", return_value=["inferway"]), patch(
            "llm_provider.model_for", return_value="qwen/test"
        ), patch(
            "llm_provider._openai_stream_request",
            side_effect=[rate_limited(), rate_limited(), recovered()],
        ) as request:
            chunks = list(generate_text_stream("prompt", env=env, sleep=waits.append))
        self.assertEqual(chunks, ["recovered"])
        self.assertEqual(request.call_count, 3)
        self.assertEqual(waits, [1.0, 2.0])

    def test_stream_never_retries_after_partial_output_or_http_402(self):
        env = {"DW_CODING_PROVIDER": "inferway", "DW_INFERENCE_MAX_RETRIES": "2"}
        waits = []

        def partial_then_rate_limit(*_args, **_kwargs):
            yield "partial"
            raise ProviderError("inferway", "HTTP 429", 429, True, retry_after_seconds=1)

        with patch("llm_provider.configured_providers", return_value=["inferway"]), patch(
            "llm_provider.model_for", return_value="qwen/test"
        ), patch(
            "llm_provider._openai_stream_request", side_effect=[partial_then_rate_limit()]
        ) as request:
            with self.assertRaises(ProviderError):
                list(generate_text_stream("prompt", env=env, sleep=waits.append))
        self.assertEqual(request.call_count, 1)
        self.assertEqual(waits, [])

        def payment_required(*_args, **_kwargs):
            raise ProviderError("inferway", "HTTP 402", 402, False)
            yield ""

        with patch("llm_provider.configured_providers", return_value=["inferway"]), patch(
            "llm_provider.model_for", return_value="qwen/test"
        ), patch(
            "llm_provider._openai_stream_request", side_effect=[payment_required()]
        ) as request:
            with self.assertRaises(ProviderError):
                list(generate_text_stream("prompt", env=env, sleep=waits.append))
        self.assertEqual(request.call_count, 1)
        self.assertEqual(waits, [])

    def test_cancellation_before_request_does_not_open_connection(self):
        cancel = Event()
        cancel.set()
        with patch("llm_provider.HTTPConnection") as connection:
            with self.assertRaises(InferenceCancelled):
                list(generate_text_stream("prompt", env=configured_env(), cancel_event=cancel))
        connection.assert_not_called()

    def test_cancellation_during_stream_closes_response_and_connection(self):
        cancel = Event()
        response = FakeResponse(
            [b'data: {"choices":[{"delta":{"content":"partial"}}]}\n'],
            on_read=cancel.set,
        )
        connection = FakeConnection(response)
        with patch("llm_provider.HTTPConnection", return_value=connection):
            stream = generate_text_stream("prompt", env=configured_env(), cancel_event=cancel)
            self.assertEqual(next(stream), "partial")
            with self.assertRaises(InferenceCancelled):
                next(stream)

        self.assertTrue(response.closed)
        self.assertTrue(connection.closed)


    def test_cancellation_during_idle_socket_read_is_detected(self):
        cancel = Event()

        class IdleResponse(FakeResponse):
            def readline(self, limit):
                cancel.set()
                raise SocketTimeout()

        response = IdleResponse([])
        connection = FakeConnection(response)
        with patch("llm_provider.HTTPConnection", return_value=connection):
            with self.assertRaises(InferenceCancelled):
                list(generate_text_stream("prompt", env=configured_env(), cancel_event=cancel))

        self.assertTrue(response.closed)
        self.assertTrue(connection.closed)

    def test_stream_output_is_bounded(self):
        response = FakeResponse([
            b'data: {"choices":[{"delta":{"content":"too long"}}]}\n',
            b"data: [DONE]\n",
        ])
        connection = FakeConnection(response)
        with patch("llm_provider.HTTPConnection", return_value=connection):
            chunks = list(generate_text_stream(
                "prompt", env=configured_env(), max_output_chars=3
            ))
        self.assertEqual(chunks, ["too"])

    def test_non_success_http_status_is_reported_without_body(self):
        response = FakeResponse([])
        response.status = 503
        connection = FakeConnection(response)
        with patch("llm_provider.HTTPConnection", return_value=connection):
            with self.assertRaises(ProviderError) as caught:
                list(generate_text_stream("prompt", env=configured_env()))
        self.assertEqual(caught.exception.status, 503)
        self.assertTrue(caught.exception.retryable)
        self.assertTrue(response.closed)


class EmptyMailbox:
    def list_history(self, *, after=0, limit=100):
        return []


class ConversationStreamingTests(unittest.TestCase):
    def test_stream_reply_yields_chunks_with_the_same_bounded_context(self):
        captured = {}
        def stream_infer(prompt, *, cancel_event=None, max_output_chars=100000):
            captured["prompt"] = prompt
            captured["cancel_event"] = cancel_event
            captured["max_output_chars"] = max_output_chars
            yield "Halo "
            yield "pemilik"

        cancel = Event()
        engine = ConversationEngine(
            config=ConversationConfig(max_output_chars=100),
            stream_infer=stream_infer,
        )
        chunks = list(engine.stream_reply(EmptyMailbox(), "pesan saat ini", cancel_event=cancel))

        self.assertEqual("".join(chunks), "Halo pemilik")
        self.assertIn("pesan saat ini", captured["prompt"])
        self.assertIs(captured["cancel_event"], cancel)
        self.assertEqual(captured["max_output_chars"], 100)

    def test_stream_reply_caps_combined_output_length(self):
        def stream_infer(prompt, *, cancel_event=None, max_output_chars=100000):
            yield "a" * 60
            yield "b" * 60

        engine = ConversationEngine(
            config=ConversationConfig(max_output_chars=100),
            stream_infer=stream_infer,
        )
        result = "".join(engine.stream_reply(EmptyMailbox(), "pesan"))
        self.assertEqual(len(result), 100)
        self.assertEqual(result, "a" * 60 + "b" * 40)

    def test_stream_reply_propagates_explicit_cancellation(self):
        def stream_infer(prompt, *, cancel_event=None, max_output_chars=100000):
            yield "partial"
            raise InferenceCancelled("cancelled")

        engine = ConversationEngine(stream_infer=stream_infer)
        stream = engine.stream_reply(EmptyMailbox(), "pesan")
        self.assertEqual(next(stream), "partial")
        with self.assertRaises(InferenceCancelled):
            next(stream)

    def test_stream_reply_maps_provider_failure_to_unavailable(self):
        def stream_infer(prompt, *, cancel_event=None, max_output_chars=100000):
            raise ProviderError("local", "private provider detail")
            yield ""

        engine = ConversationEngine(stream_infer=stream_infer)
        with self.assertRaises(ConversationUnavailable) as caught:
            list(engine.stream_reply(EmptyMailbox(), "pesan"))
        self.assertNotIn("private provider detail", str(caught.exception))

    def test_empty_stream_is_not_reported_as_a_success(self):
        engine = ConversationEngine(stream_infer=lambda *args, **kwargs: iter(()))
        with self.assertRaises(ConversationUnavailable):
            list(engine.stream_reply(EmptyMailbox(), "pesan"))

    def test_closing_conversation_stream_closes_provider_generator(self):
        state = {"closed": False}

        def stream_infer(prompt, *, cancel_event=None, max_output_chars=100000):
            try:
                yield "first"
                yield "second"
            finally:
                state["closed"] = True

        engine = ConversationEngine(stream_infer=stream_infer)
        stream = engine.stream_reply(EmptyMailbox(), "pesan")
        self.assertEqual(next(stream), "first")
        stream.close()
        self.assertTrue(state["closed"])


if __name__ == "__main__":
    unittest.main()
