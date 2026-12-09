import asyncio
import base64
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
import orchestrator as tools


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
    def __init__(self, content: str | None = None, reasoning_content: str | None = None):
        self.content = content
        self.reasoning_content = reasoning_content


class _FakeChoice:
    def __init__(self, content: str | None = None, reasoning_content: str | None = None):
        self.delta = _FakeDelta(content=content, reasoning_content=reasoning_content)


class _FakeChunk:
    def __init__(self, content: str | None = None, reasoning_content: str | None = None):
        self.choices = [_FakeChoice(content=content, reasoning_content=reasoning_content)]


class _FakeStream:
    def __init__(self, pieces: list[str], fail_after: bool = False):
        self._pieces = pieces
        self._fail_after = fail_after

    def __aiter__(self):
        return self._gen()

    async def _gen(self):
        for p in self._pieces:
            yield _FakeChunk(content=p)
        if self._fail_after:
            raise RuntimeError("mid-stream disconnect")


class TestP1BackendBugs(unittest.IsolatedAsyncioTestCase):
    async def test_p1_1_evaluate_stream_cancels_tasks_on_disconnect(self):
        cancelled_count = 0
        started_event = asyncio.Event()

        async def slow_mock_analis(cfg, idx, kasus, on_chunk, deep_think=False, on_reasoning=None):
            nonlocal cancelled_count
            started_event.set()
            try:
                await asyncio.sleep(10)
                return {"label": cfg["label"], "jawaban": "ok"}
            except asyncio.CancelledError:
                cancelled_count += 1
                raise

        req = api.EvaluateRequest(kasus="test cancel", mock_mode=True)
        with patch.object(tools, "mock_stream_analis", side_effect=slow_mock_analis):
            resp = await api.evaluate_stream(req)
            agen = resp.body_iterator
            first = await agen.__anext__()  # init event
            self.assertIn("event: init", first)
            # Trigger generator step that spawns analyst tasks and awaits queue.get()
            task = asyncio.create_task(agen.__anext__())
            await asyncio.wait_for(started_event.wait(), timeout=2.0)
            await asyncio.sleep(0.05)
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
            await agen.aclose()

        self.assertEqual(cancelled_count, len(tools.DAFTAR_ANALIS))

    async def test_p1_2_stream_single_model_no_fallback_after_started(self):
        calls: list[str] = []

        class FakeCompletions:
            async def create(self, model, **kwargs):
                calls.append(model)
                if len(calls) == 1:
                    return _FakeStream(["partial "], fail_after=True)
                return _FakeStream(["fallback-should-not-run"])

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.chat = type("Chat", (), {"completions": FakeCompletions()})()

        with patch.object(tools, "AsyncOpenAI", FakeClient):
            items = []
            with self.assertRaises(RuntimeError):
                async for item in tools.stream_single_model(
                    ["qwen/qwen3.8-27b", "qwen4-max"],
                    [{"role": "user", "content": "hi"}],
                ):
                    items.append(item)

        self.assertEqual(calls, ["qwen/qwen3.8-27b"])
        self.assertIn(("content", "partial "), items)

    async def test_p1_2_stream_single_model_falls_back_before_started(self):
        calls: list[str] = []

        class FakeCompletions:
            async def create(self, model, **kwargs):
                calls.append(model)
                if len(calls) == 1:
                    raise RuntimeError("connect fail before start")
                return _FakeStream(["ok-from-second"])

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.chat = type("Chat", (), {"completions": FakeCompletions()})()

        with patch.object(tools, "AsyncOpenAI", FakeClient):
            items = []
            async for item in tools.stream_single_model(
                ["qwen/qwen3.8-27b", "qwen4-max"],
                [{"role": "user", "content": "hi"}],
            ):
                items.append(item)

        self.assertEqual(calls, ["qwen/qwen3.8-27b", "qwen4-max"])
        self.assertIn(("content", "ok-from-second"), items)

    async def test_p1_3_tanya_analis_stream_401_no_retry_and_429_preserves_kwargs(self):
        seen_kwargs: list[dict] = []

        class FakeCompletionsAuth:
            async def create(self, **kwargs):
                seen_kwargs.append(kwargs)
                raise _make_status_error(openai.AuthenticationError, 401, "invalid key")

        class FakeClientAuth:
            def __init__(self, *args, **kwargs):
                self.chat = type("Chat", (), {"completions": FakeCompletionsAuth()})()

        cfg = {
            "label": "qwen4-max (Alibaba)",
            "model": "qwen4-max",
            "base_url": tools.ALIBABA_URL,
            "api_key": "x",
            "delay_awal": 0.0,
        }

        async def noop(_):
            return None

        with patch.object(tools, "AsyncOpenAI", FakeClientAuth):
            with self.assertRaises(openai.AuthenticationError):
                await tools.tanya_analis_stream(cfg, "test", noop, deep_think=True)
        # 401 must immediately raise on attempt 1 without stripping extra_kwargs
        self.assertEqual(len(seen_kwargs), 1)
        self.assertIn("extra_body", seen_kwargs[0])

        seen_kwargs.clear()
        attempts = 0

        class FakeCompletions429ThenOk:
            async def create(self, **kwargs):
                nonlocal attempts
                attempts += 1
                seen_kwargs.append(kwargs)
                if attempts == 1:
                    raise _make_status_error(openai.RateLimitError, 429, "rate limit")
                return _FakeStream(["done"])

        class FakeClient429:
            def __init__(self, *args, **kwargs):
                self.chat = type("Chat", (), {"completions": FakeCompletions429ThenOk()})()

        async def fast_sleep(_):
            return None

        with (
            patch.object(tools, "AsyncOpenAI", FakeClient429),
            patch.object(asyncio, "sleep", side_effect=fast_sleep),
        ):
            res = await tools.tanya_analis_stream(cfg, "test", noop, deep_think=True)
        self.assertEqual(res["jawaban"], "done")
        self.assertEqual(len(seen_kwargs), 2)
        self.assertIn("extra_body", seen_kwargs[1])

    async def test_p1_3b_sintesis_skips_middle_retry_on_500_and_raises_401(self):
        calls: list[tuple[str, bool]] = []

        class FakeCompletions500:
            async def create(self, model, **kwargs):
                calls.append((model, "extra_body" in kwargs))
                if model == tools.MODEL_SINTESIS:
                    raise _make_status_error(openai.InternalServerError, 500, "down")
                return _FakeStream(["ok-qwen4"])

        fake_client = type(
            "C",
            (),
            {"chat": type("Chat", (), {"completions": FakeCompletions500()})()},
        )()

        with patch.object(tools, "juri_raw_client", fake_client):
            out = [
                piece
                async for _, piece in tools.sintesis_stream_chunks(
                    "kasus", "debates", deep_think=True
                )
            ]
        self.assertEqual("".join(out), "ok-qwen4")
        # Must NOT retry MODEL_SINTESIS without extra_body on 500
        self.assertEqual(calls, [(tools.MODEL_SINTESIS, True), ("qwen4-max", True)])

    def test_p1_5_size_and_count_limits(self):
        small_b64 = base64.b64encode(b"hello").decode("ascii")
        too_many = [{"file_name": f"f{i}.txt", "file_base64": small_b64} for i in range(6)]
        _, _, _, _, _, err_many = api._parse_uploaded_attachments(too_many)
        self.assertIsNotNone(err_many)
        self.assertIn("Maksimal 5", err_many)

        too_big = [{"file_name": "big.txt", "file_base64": "A" * (api.MAX_FILE_BASE64_LEN + 1)}]
        _, _, _, _, _, err_big = api._parse_uploaded_attachments(too_big)
        self.assertIsNotNone(err_big)

        long_text = ("x" * 70_000).encode("utf-8")
        long_b64 = base64.b64encode(long_text).decode("ascii")
        blocks, _, _, total_chars, _, err_long = api._parse_uploaded_attachments(
            [{"file_name": "long.txt", "file_base64": long_b64}]
        )
        self.assertIsNone(err_long)
        self.assertEqual(total_chars, 70_000)
        self.assertIn("[dipotong]", blocks[0])
        self.assertLess(len(blocks[0]), 61_000)


if __name__ == "__main__":
    unittest.main()
