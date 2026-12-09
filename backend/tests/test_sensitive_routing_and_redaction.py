import base64
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import orchestrator as tools


def _parse_sse_events(raw_text: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for block in raw_text.strip().split("\n\n"):
        ev_name = "message"
        data_line = ""
        for line in block.splitlines():
            if line.startswith("event:"):
                ev_name = line.split(":", 1)[1].strip()
            elif line.startswith("data:"):
                data_line = line.split(":", 1)[1].strip()
        if data_line:
            events.append((ev_name, json.loads(data_line)))
    return events


class TestSensitiveRoutingAndRedaction(unittest.TestCase):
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

    def test_manual_free_model_stripped_when_sensitive(self):
        candidates, _ = tools.resolve_auto_route(
            "nvidia/nemotron-3-ultra-550b-a55b:free",
            "Audit config ini",
            sensitive=True,
        )
        self.assertTrue(len(candidates) > 0)
        for m in candidates:
            self.assertNotIn(":free", m)

    def test_non_sensitive_code_routes_to_qwen4_max_and_avoids_particle(self):
        candidates, _ = tools.resolve_auto_route(
            "auto",
            "Tolong buat script python",
            file_categories=["code"],
            sensitive=False,
        )
        self.assertEqual(candidates, ["qwen4-max", "openai/gpt-oss-120b"])
        self.assertNotIn("particle-ai/particle-1:free", candidates)

    def test_manual_free_model_with_sensitive_attachment_routed_away_from_free(self):
        client = TestClient(api.app)
        rsc_b64 = base64.b64encode(b"/ip address add address=10.0.0.1/24\n").decode("ascii")
        resp = client.post(
            "/api/chat/stream",
            json={
                "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
                "messages": [{"role": "user", "content": "Cek config ini"}],
                "attachments": [{"file_name": "router.rsc", "file_base64": rsc_b64}],
                "mock_mode": True,
            },
        )
        self.assertEqual(resp.status_code, 200)
        events = _parse_sse_events(resp.text)
        init_ev = next(d for ev, d in events if ev == "init")
        self.assertNotIn(":free", init_ev["routed_model"])

    def test_pasted_sensitive_text_without_attachment_redacted_and_routed_safely(self):
        client = TestClient(api.app)
        captured_prompts: list[str] = []

        async def fake_mock_stream(model, prompt, **kwargs):
            captured_prompts.append(prompt)
            yield ("content", "ok")

        with patch.object(tools, "mock_stream_single_model", side_effect=fake_mock_stream):
            resp = client.post(
                "/api/chat/stream",
                json={
                    "model": "auto",
                    "messages": [
                        {
                            "role": "user",
                            "content": "Cek router terbaru ini:\n/ip address add address=10.0.0.1/24\nenable secret 5 mySuperHash99",
                        }
                    ],
                    "mock_mode": True,
                },
            )
        self.assertEqual(resp.status_code, 200)
        events = _parse_sse_events(resp.text)
        init_ev = next(d for ev, d in events if ev == "init")
        self.assertNotIn(":free", init_ev["routed_model"])
        self.assertEqual(len(captured_prompts), 1)
        self.assertNotIn("mySuperHash99", captured_prompts[0])
        self.assertIn("[REDACTED]", captured_prompts[0])

    def test_council_sensitive_filters_free_analysts_and_disables_auto_search(self):
        client = TestClient(api.app)
        resp = client.post(
            "/api/evaluate/stream",
            json={
                "kasus": "Tolong audit terbaru:\n/interface bridge add name=br0\nDB_PASSWORD=RahasiaCouncil1",
                "mock_mode": True,
            },
        )
        self.assertEqual(resp.status_code, 200)
        events = _parse_sse_events(resp.text)
        init_ev = next(d for ev, d in events if ev == "init")
        analysts = init_ev["analysts"]
        self.assertTrue(len(analysts) > 0)
        for a in analysts:
            self.assertNotIn(":free", a["model"])
        search_events = [d for ev, d in events if ev == "search_start"]
        self.assertEqual(search_events, [])

    def test_web_search_query_redacts_secrets(self):
        rewritten = tools.rewrite_search_query(
            "cari bug DB_PASSWORD=SecretQuery123 token sk-live1234567890abcd"
        )
        self.assertNotIn("SecretQuery123", rewritten)
        self.assertNotIn("sk-live1234567890abcd", rewritten)
        self.assertIn("[REDACTED]", rewritten)


if __name__ == "__main__":
    unittest.main()
