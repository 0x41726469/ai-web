"""Test untuk konfigurasi hybrid (Server runtime_config.json + Client BYOK + Admin Bootstrap)."""

import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api  # noqa: E402
from services import orchestrator as tools  # noqa: E402
from services import runtime_config  # noqa: E402


class TestHybridConfigAndByok(unittest.TestCase):
    def setUp(self):
        api._RATE_LIMIT_BUCKETS.clear()

    def test_public_models_endpoint_exposes_metadata_without_secrets(self):
        client = TestClient(api.app)
        resp = client.get("/api/models")
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertGreaterEqual(len(body["models"]), 10)
        self.assertGreaterEqual(len(body["councilAnalysts"]), 5)
        self.assertIn("providers", body)
        self.assertIn("adminOnlyModels", body)
        raw_dump = json.dumps(body)
        if tools.ALIBABA_KEY:
            self.assertNotIn(tools.ALIBABA_KEY, raw_dump)
        if tools.GROQ_KEY:
            self.assertNotIn(tools.GROQ_KEY, raw_dump)

    def test_admin_bootstrap_config_crud_and_ssrf_guard(self):
        client = TestClient(api.app)
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "runtime_config.json"
            with (
                patch.object(runtime_config, "RUNTIME_CONFIG_PATH", cfg_path),
                patch.object(tools, "ADMIN_KEY", ""),
                patch.object(runtime_config.config, "ADMIN_KEY", ""),
                patch.object(tools, "ADMIN_EMAILS", frozenset()),
            ):
                # 1. Bootstrap first admin key
                boot = client.post("/api/admin/bootstrap", json={"adminKey": "secret-admin-99"})
                self.assertEqual(boot.status_code, 200)
                self.assertTrue(boot.json()["admin_key_configured"])

                # 2. Second bootstrap must fail with 409
                boot2 = client.post("/api/admin/bootstrap", json={"adminKey": "another-key-99"})
                self.assertEqual(boot2.status_code, 409)

                # 3. Unauthenticated admin config blocked
                self.assertEqual(client.get("/api/admin/config").status_code, 403)

                # 4. Authenticated admin config works and masks keys
                hdrs = {"X-Admin-Key": "secret-admin-99"}
                get_resp = client.get("/api/admin/config", headers=hdrs)
                self.assertEqual(get_resp.status_code, 200)

                # 5. SSRF custom provider URL rejected
                bad_put = client.put(
                    "/api/admin/config",
                    headers=hdrs,
                    json={
                        "customProviders": [
                            {"id": "evil", "label": "Evil", "baseUrl": "http://169.254.169.254/latest"}
                        ]
                    },
                )
                self.assertEqual(bad_put.status_code, 400)

                # 6. Valid update persists to runtime_config.json and updates /api/models
                ok_put = client.put(
                    "/api/admin/config",
                    headers=hdrs,
                    json={
                        "providerKeys": {"gemini": "AQ.test_server_gemini_1234"},
                        "singleModels": [
                            {
                                "id": "gemini-3.5-flash-lite",
                                "name": "Gemini 3.5 Flash Lite",
                                "subtitle": "Fast",
                                "badge": "Free",
                                "group": "fast",
                                "providerId": "gemini",
                                "adminOnly": True,
                                "supportsVision": False,
                            }
                        ],
                    },
                )
                self.assertEqual(ok_put.status_code, 200)
                self.assertTrue(cfg_path.exists())

                models_resp = client.get("/api/models").json()
                self.assertEqual(len(models_resp["models"]), 1)
                self.assertEqual(models_resp["models"][0]["id"], "gemini-3.5-flash-lite")
                self.assertIn("gemini-3.5-flash-lite", models_resp["adminOnlyModels"])
                self.assertNotIn("AQ.test_server_gemini_1234", json.dumps(models_resp))

    def test_byok_unlocks_admin_only_model_and_isolates_per_request(self):
        client = TestClient(api.app)
        seen_keys: list[str] = []

        async def fake_stream_single(candidates, messages, **kwargs):
            routing = tools._resolve_single_routing()
            seen_keys.append(routing[candidates[0]][3])
            yield ("active_model", candidates[0])
            yield ("chunk", "OK BYOK")

        with (
            patch.object(api, "ALLOW_CLIENT_LIVE", True),
            patch.object(tools, "MOCK_MODE", False),
            patch.object(tools, "ADMIN_KEY", "server-admin-secret"),
            patch.object(tools, "ADMIN_EMAILS", frozenset()),
            patch.object(tools, "stream_single_model", side_effect=fake_stream_single),
        ):
            # Tanpa Admin Key dan tanpa BYOK -> 403
            denied = client.post(
                "/api/chat/stream",
                json={
                    "model": "openai/gpt-5.1-codex-mini",
                    "messages": [{"role": "user", "content": "hi"}],
                    "mock_mode": False,
                },
            )
            self.assertEqual(denied.status_code, 403)

            # Dengan BYOK key milik user untuk vercel -> 200 dan pakai key user
            allowed = client.post(
                "/api/chat/stream",
                headers={"X-BYOK-Keys": json.dumps({"vercel": "user-byok-vercel-999"})},
                json={
                    "model": "openai/gpt-5.1-codex-mini",
                    "messages": [{"role": "user", "content": "hi"}],
                    "mock_mode": False,
                },
            )
            self.assertEqual(allowed.status_code, 200)
            self.assertEqual(seen_keys, ["user-byok-vercel-999"])
            # Pastikan ContextVar bersih setelah request selesai
            self.assertEqual(runtime_config.get_byok_keys(), {})


if __name__ == "__main__":
    unittest.main()
