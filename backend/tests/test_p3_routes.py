import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
import tools


class TestP3RoutesAndQuota(unittest.TestCase):
    def test_p3_4_resolve_auto_route_coding_pattern_narrowed(self):
        # Prose containing broad words ('error', 'js', 'html', 'css') should NOT trigger coding route
        for prompt in (
            "Ada error koneksi internet di kantor",
            "Kenapa js atau html dan css lambat di browser?",
        ):
            candidates, _ = tools.resolve_auto_route("auto", prompt)
            self.assertEqual(candidates[0], "qwen/qwen3.8-27b", msg=prompt)

        # Specific coding signals MUST trigger coding route
        for prompt in (
            "Tolong buatkan script python untuk backup router",
            "Konfigurasi routeros mikrotik firewall",
            "```python\nprint('hi')\n```",
            "Perbaiki query sql ini",
        ):
            candidates, _ = tools.resolve_auto_route("auto", prompt)
            self.assertEqual(candidates[0], "particle-ai/particle-1:free", msg=prompt)

    def test_p3_7_usage_reads_quota_json_and_preserves_shape(self):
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
