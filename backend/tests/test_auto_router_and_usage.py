import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import orchestrator as tools


class TestAutoRouterAndUsage(unittest.TestCase):
    def test_resolve_auto_route_coding_pattern_narrowed(self):
        # Prose containing broad words ('error', 'js', 'html', 'css') should NOT trigger coding route
        for prompt in (
            "Ada error koneksi internet di kantor",
            "Kenapa js atau html dan css lambat di browser?",
        ):
            candidates, _ = tools.resolve_auto_route("auto", prompt)
            self.assertEqual(candidates[0], "deepseek-v4.1-flash-1017", msg=prompt)

        # Specific coding signals MUST trigger coding route (qwen4-max primary, gpt-oss-120b fallback)
        for prompt in (
            "Tolong buatkan script python untuk backup router",
            "Konfigurasi routeros mikrotik firewall",
            "```python\nprint('hi')\n```",
            "Perbaiki query sql ini",
        ):
            candidates, _ = tools.resolve_auto_route("auto", prompt)
            self.assertEqual(candidates, ["qwen4-max", "openai/gpt-oss-120b"], msg=prompt)

        # Sensitive flag MUST override _CODING_PATTERN (never route to :free)
        candidates, _ = tools.resolve_auto_route(
            "auto",
            "Konfigurasi routeros mikrotik firewall",
            sensitive=True,
        )
        self.assertEqual(candidates, ["qwen4-max", "openai/gpt-oss-120b"])
        for m in candidates:
            self.assertNotIn(":free", m)

    def test_usage_reads_quota_json_and_preserves_shape(self):
        sample_quota = {
            "source": "manual",
            "alibaba": {
                "endpoint": "ap-southeast-1.maas.aliyuncs.com",
                "models": [
                    {
                        "name": "Qwen 4 Max",
                        "model": "qwen4-max",
                        "remaining": "100,000 tokens",
                        "badge": "100K",
                        "expires": "Active",
                    }
                ],
            },
            "vercel": {"credit_estimate": "$5.00", "models": ["test-vercel"]},
            "groq": {"model": "qwen/qwen3.8-27b"},
            "openrouter": {"models": ["test-openrouter"]},
        }
        with tempfile.TemporaryDirectory() as tmp:
            tmp_quota = Path(tmp) / "quota.json"
            tmp_quota.write_text(json.dumps(sample_quota), encoding="utf-8")
            with (
                patch.object(api, "QUOTA_CONFIG_PATH", tmp_quota),
                patch.object(
                    api.usage_tracker,
                    "gather_live_provider_usage",
                    return_value={
                        "fetched_at": "2026-12-09T00:00:00+00:00",
                        "openrouter": {"live": False},
                        "vercel": {"live": False},
                        "groq_limits": {},
                    },
                ),
            ):
                client = TestClient(api.app)
                resp = client.get("/api/usage")
        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertEqual(data.get("source"), "manual")
        for key in ("mock_mode", "alibaba", "vercel", "groq", "openrouter"):
            self.assertIn(key, data)
        self.assertTrue(len(data["alibaba"]["models"]) > 0)


if __name__ == "__main__":
    unittest.main()
