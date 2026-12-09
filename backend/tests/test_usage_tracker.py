import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import orchestrator as tools
from services import usage_tracker


class _FakeAsyncHttpResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload

    def json(self):
        return self._payload


class _FakeAsyncClient:
    def __init__(self, handler, *args, **kwargs):
        self._handler = handler

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, url, headers=None):
        return await self._handler(url, headers=headers)


class _FakeGroqStream:
    def __init__(self, chunks: list[str], headers: dict[str, str]):
        self._chunks = chunks
        self._idx = 0
        self._response_headers = headers

    def __aiter__(self):
        return self

    async def __anext__(self):
        if self._idx >= len(self._chunks):
            raise StopAsyncIteration
        val = self._chunks[self._idx]
        self._idx += 1
        return SimpleNamespace(
            choices=[SimpleNamespace(delta=SimpleNamespace(content=val))]
        )


class TestUsageTracker(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        usage_tracker.reset_usage_state_for_tests()

    def tearDown(self):
        usage_tracker.reset_usage_state_for_tests()

    async def test_openrouter_and_vercel_live_fetch_and_cache_ttl(self):
        calls = {"openrouter": 0, "vercel": 0}

        async def fake_get(url, headers=None):
            if url == usage_tracker.OPENROUTER_KEY_URL:
                calls["openrouter"] += 1
                return _FakeAsyncHttpResponse(
                    200,
                    {
                        "data": {
                            "label": "noc-key",
                            "limit": 10.0,
                            "limit_remaining": 8.5,
                            "usage": 1.5,
                            "usage_daily": 0.25,
                            "is_free_tier": False,
                            "free_model_daily_requests": {
                                "used": 12,
                                "limit": 1000,
                                "remaining": 988,
                            },
                        }
                    },
                )
            if url == usage_tracker.VERCEL_CREDITS_URL:
                calls["vercel"] += 1
                return _FakeAsyncHttpResponse(
                    200,
                    {"balance": "4.25", "total_used": "0.75"},
                )
            return _FakeAsyncHttpResponse(404, {})

        with patch.object(
            usage_tracker.httpx,
            "AsyncClient",
            side_effect=lambda *a, **kw: _FakeAsyncClient(fake_get, *a, **kw),
        ):
            first = await usage_tracker.gather_live_provider_usage(
                openrouter_key="or-test",
                vercel_key="vc-test",
                force_refresh=False,
            )
            second = await usage_tracker.gather_live_provider_usage(
                openrouter_key="or-test",
                vercel_key="vc-test",
                force_refresh=False,
            )
            third = await usage_tracker.gather_live_provider_usage(
                openrouter_key="or-test",
                vercel_key="vc-test",
                force_refresh=True,
            )

        self.assertTrue(first["openrouter"]["live"])
        self.assertEqual(
            first["openrouter"]["free_model_daily_requests"],
            {"used": 12, "limit": 1000, "remaining": 988},
        )
        self.assertAlmostEqual(first["openrouter"]["limit_remaining"], 8.5)
        self.assertTrue(first["vercel"]["live"])
        self.assertEqual(first["vercel"]["credit_estimate"], "$4.25")
        self.assertAlmostEqual(first["vercel"]["total_used"], 0.75)

        # Second call hits 30s TTL cache; third forces refresh
        self.assertEqual(calls, {"openrouter": 2, "vercel": 2})
        self.assertEqual(second["vercel"]["credit_estimate"], "$4.25")
        self.assertEqual(third["openrouter"]["label"], "noc-key")

    async def test_groq_headers_captured_from_stream_single_model_and_429(self):
        fake_stream = _FakeGroqStream(
            ["Halo ", "dunia"],
            headers={
                "X-RateLimit-Limit-Requests": "14400",
                "X-RateLimit-Remaining-Requests": "14399",
                "X-RateLimit-Reset-Requests": "1m10s",
                "X-RateLimit-Limit-Tokens": "6000",
                "X-RateLimit-Remaining-Tokens": "5950",
                "X-RateLimit-Reset-Tokens": "12s",
            },
        )

        with (
            patch.object(tools, "GROQ_KEY", "groq-test-key"),
            patch.object(
                tools,
                "SINGLE_MODEL_ROUTING",
                {
                    "qwen/qwen3.8-27b": (
                        "Qwen 3.8 27B",
                        "Groq",
                        tools.GROQ_URL,
                        "groq-test-key",
                    )
                },
            ),
            patch.object(tools, "_create_litellm_stream", new=AsyncMock(return_value=fake_stream)),
        ):
            events = [
                ev
                async for ev in tools.stream_single_model(
                    ["qwen/qwen3.8-27b"],
                    [{"role": "user", "content": "tes groq"}],
                )
            ]

        self.assertTrue(any(k == "content" and v == "Halo " for k, v in events))
        snap = usage_tracker.get_groq_limits_snapshot()
        self.assertIn("qwen/qwen3.8-27b", snap)
        lim = snap["qwen/qwen3.8-27b"]
        self.assertEqual(lim["remaining_requests"], 14399)
        self.assertEqual(lim["limit_requests"], 14400)
        self.assertEqual(lim["remaining_tokens"], 5950)
        self.assertFalse(lim["rate_limited"])

        # Simulate 429 error carrying headers
        err_429 = RuntimeError("429 Too Many Requests")
        err_429.status_code = 429  # type: ignore[attr-defined]
        err_429.headers = {  # type: ignore[attr-defined]
            "x-ratelimit-remaining-requests": "0",
            "x-ratelimit-reset-requests": "30s",
            "retry-after": "30",
        }
        usage_tracker.record_groq_headers(
            "qwen/qwen3.8-27b",
            usage_tracker.extract_error_headers(err_429),
            status_code=429,
        )
        snap2 = usage_tracker.get_groq_limits_snapshot()["qwen/qwen3.8-27b"]
        self.assertTrue(snap2["rate_limited"])
        self.assertEqual(snap2["remaining_requests"], 0)
        self.assertEqual(snap2["retry_after"], "30")

    def test_api_usage_merges_live_openrouter_vercel_and_groq(self):
        usage_tracker.record_groq_headers(
            "openai/gpt-oss-120b",
            {
                "x-ratelimit-limit-requests": "1000",
                "x-ratelimit-remaining-requests": "990",
                "x-ratelimit-limit-tokens": "8000",
                "x-ratelimit-remaining-tokens": "7500",
            },
        )
        live_payload = {
            "fetched_at": "2026-12-09T10:35:00+00:00",
            "openrouter": {
                "live": True,
                "label": "prod-key",
                "limit": None,
                "limit_remaining": None,
                "limit_reset": None,
                "usage": 0.0,
                "usage_daily": 0.0,
                "usage_weekly": 0.0,
                "usage_monthly": 0.0,
                "is_free_tier": True,
                "free_model_daily_requests": {"used": 5, "limit": 50, "remaining": 45},
                "error": None,
            },
            "vercel": {
                "live": True,
                "balance": 5.0,
                "total_used": 0.12,
                "credit_estimate": "$5.00",
                "error": None,
            },
            "groq_limits": usage_tracker.get_groq_limits_snapshot(),
        }

        with tempfile.TemporaryDirectory() as tmp:
            tmp_quota = Path(tmp) / "quota.json"
            tmp_quota.write_text(
                json.dumps({"source": "manual", "alibaba": {"models": []}}),
                encoding="utf-8",
            )
            with (
                patch.object(api, "QUOTA_CONFIG_PATH", tmp_quota),
                patch.object(
                    usage_tracker,
                    "gather_live_provider_usage",
                    new=AsyncMock(return_value=live_payload),
                ) as mock_gather,
            ):
                client = TestClient(api.app)
                resp = client.get("/api/usage?refresh=1")

        self.assertEqual(resp.status_code, 200)
        mock_gather.assert_awaited_once()
        self.assertTrue(mock_gather.await_args.kwargs.get("force_refresh"))
        data = resp.json()
        self.assertTrue(data["openrouter"]["live"])
        self.assertEqual(
            data["openrouter"]["free_model_daily_requests"]["remaining"], 45
        )
        self.assertTrue(data["vercel"]["live"])
        self.assertEqual(data["vercel"]["credit_estimate"], "$5.00")
        self.assertTrue(data["groq"]["live"])
        self.assertEqual(
            data["groq"]["limits"]["openai/gpt-oss-120b"]["remaining_requests"],
            990,
        )


if __name__ == "__main__":
    unittest.main()
