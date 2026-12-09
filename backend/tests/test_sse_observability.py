import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import openai

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import orchestrator as tools


def _make_status_error(cls, status_code: int, message: str = "err"):
    req = SimpleNamespace(
        method="POST",
        url="https://example.com/v1/chat/completions",
        headers={},
    )
    resp = SimpleNamespace(
        status_code=status_code,
        headers={},
        request=req,
        text=message,
        history=[],
        next_request=None,
    )
    return cls(message=message, response=resp, body=None)


class _FakeDelta:
    def __init__(self, content: str | None = None):
        self.content = content
        self.reasoning_content = None


class _FakeChoice:
    def __init__(self, content: str | None = None):
        self.delta = _FakeDelta(content=content)


class _FakeChunk:
    def __init__(self, content: str | None = None):
        self.choices = [_FakeChoice(content=content)]


class _FakeStream:
    def __init__(self, pieces: list[str]):
        self._pieces = pieces

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for p in self._pieces:
            yield _FakeChunk(content=p)


class TestSseObservability(unittest.IsolatedAsyncioTestCase):
    async def test_fallback_event_emitted_on_429_and_in_sse(self):
        routing_override = {
            "m1": ("Model Satu", "Groq", tools.GROQ_URL, "key-1"),
            "m2": ("Model Dua", "Vercel", tools.VERCEL_OPENAI_URL, "key-2"),
        }

        class FakeCompletions:
            async def create(self, model, **kwargs):
                if model == "m1":
                    raise _make_status_error(openai.RateLimitError, 429, "limit")
                return _FakeStream(["halo"])

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.chat = type("Chat", (), {"completions": FakeCompletions()})()

        with (
            patch.dict(tools.SINGLE_MODEL_ROUTING, routing_override, clear=False),
            patch.object(tools, "AsyncOpenAI", FakeClient),
        ):
            events = [
                ev
                async for ev in tools.stream_single_model(
                    ["m1", "m2"], [{"role": "user", "content": "test"}]
                )
            ]

        fallbacks = [p for k, p in events if k == "fallback"]
        self.assertEqual(len(fallbacks), 1)
        self.assertEqual(fallbacks[0]["from_model"], "m1")
        self.assertEqual(fallbacks[0]["to_model"], "m2")
        self.assertEqual(fallbacks[0]["reason"], "429")
        self.assertIn(("content", "halo"), events)

        # Verify api.chat_stream forwards SSE fallback event
        req = api.SingleChatRequest(
            model="m1",
            messages=[{"role": "user", "content": "test"}],
            mock_mode=False,
        )
        with (
            patch.object(api, "ALLOW_CLIENT_LIVE", True),
            patch.object(tools, "resolve_auto_route", return_value=(["m1", "m2"], "")),
            patch.dict(tools.SINGLE_MODEL_ROUTING, routing_override, clear=False),
            patch.object(tools, "AsyncOpenAI", FakeClient),
        ):
            resp = await api.chat_stream(req)
            chunks = [chunk async for chunk in resp.body_iterator]
        joined = "".join(chunks)
        self.assertIn("event: fallback", joined)
        self.assertIn('"from_model": "m1"', joined)
        self.assertIn('"to_model": "m2"', joined)
        self.assertIn('"reason": "429"', joined)

    async def test_empty_key_skipped_and_all_fail_summary(self):
        routing_override = {
            "m_empty": ("Model Kosong", "Groq", tools.GROQ_URL, ""),
            "m_fail": ("Model Gagal", "Vercel", tools.VERCEL_OPENAI_URL, "key-2"),
        }
        called_models: list[str] = []

        class FakeCompletions:
            async def create(self, model, **kwargs):
                called_models.append(model)
                raise _make_status_error(openai.AuthenticationError, 401, "bad key")

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.chat = type("Chat", (), {"completions": FakeCompletions()})()

        events = []
        with (
            patch.dict(tools.SINGLE_MODEL_ROUTING, routing_override, clear=False),
            patch.object(tools, "AsyncOpenAI", FakeClient),
        ):
            with self.assertRaises(RuntimeError) as ctx:
                async for ev in tools.stream_single_model(
                    ["m_empty", "m_fail"], [{"role": "user", "content": "test"}]
                ):
                    events.append(ev)

        # m_empty must never invoke AsyncOpenAI client
        self.assertEqual(called_models, ["m_fail"])
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0][0], "fallback")
        self.assertEqual(events[0][1]["reason"], "API key kosong")

        summary = str(ctx.exception)
        self.assertIn("Model Kosong (Groq): API key kosong", summary)
        self.assertIn("Model Gagal (Vercel): 401", summary)


if __name__ == "__main__":
    unittest.main()
