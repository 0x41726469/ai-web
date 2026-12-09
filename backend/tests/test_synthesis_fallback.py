import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from services import orchestrator as tools


class _FakeDelta:
    def __init__(self, content: str):
        self.content = content


class _FakeChoice:
    def __init__(self, content: str):
        self.delta = _FakeDelta(content)


class _FakeChunk:
    def __init__(self, content: str):
        self.choices = [_FakeChoice(content)]


class _FakeStream:
    def __init__(self, chunks: list[str]):
        self._chunks = chunks
        self._idx = 0

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._idx >= len(self._chunks):
            raise StopAsyncIteration
        val = self._chunks[self._idx]
        self._idx += 1
        return _FakeChunk(val)


class TestSynthesisFallback(unittest.IsolatedAsyncioTestCase):
    async def test_sintesis_falls_back_when_deepseek_quota_exhausted(self):
        called_models: list[str] = []

        async def fake_litellm_stream(model, base_url, api_key, messages, **kwargs):
            called_models.append(model)
            if model == tools.MODEL_SINTESIS:
                raise RuntimeError("Quota exhausted")
            return _FakeStream(["Hasil ", "fallback"])

        with (
            patch.object(tools, "juri_raw_client", tools._DEFAULT_JURI_RAW_CLIENT),
            patch.object(tools, "_create_litellm_stream", side_effect=fake_litellm_stream),
        ):
            chunks = [
                c
                async for c in tools.sintesis_stream_chunks(
                    "tes kasus", "ringkasan debat"
                )
            ]

        self.assertEqual(called_models, [tools.MODEL_SINTESIS, "qwen4-max"])
        self.assertEqual("".join(v for _, v in chunks), "Hasil fallback")


if __name__ == "__main__":
    unittest.main()
