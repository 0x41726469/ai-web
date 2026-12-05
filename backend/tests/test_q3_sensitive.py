import sys
import unittest
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import tools


class TestQ3SensitiveRouting(unittest.TestCase):
    def test_sensitive_avoids_openrouter_free_models(self):
        candidates, prefix = tools.resolve_auto_route(
            "auto",
            "Tolong audit konfigurasi router ini",
            file_categories=["code"],
            sensitive=True,
        )
        self.assertEqual(prefix, "Auto")
        self.assertEqual(candidates, ["qwen4-max", "openai/gpt-oss-120b"])
        for m in candidates:
            self.assertNotIn(":free", m)

    def test_non_sensitive_code_keeps_particle_route(self):
        candidates, _ = tools.resolve_auto_route(
            "auto",
            "Tolong buat script python",
            file_categories=["code"],
            sensitive=False,
        )
        self.assertEqual(candidates[0], "particle-ai/particle-1:free")


if __name__ == "__main__":
    unittest.main()
