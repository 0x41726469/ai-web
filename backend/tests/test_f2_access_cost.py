import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
import tools


class TestF2AccessAndCost(unittest.TestCase):
    def test_client_mock_mode_false_cannot_override_server_mock_mode(self):
        client = TestClient(api.app)
        with (
            patch.object(tools, "MOCK_MODE", True),
            patch.object(api, "ALLOW_CLIENT_LIVE", False),
        ):
            resp = client.post(
                "/api/chat/stream",
                json={
                    "model": "auto",
                    "messages": [{"role": "user", "content": "halo"}],
                    "mock_mode": False,
                },
            )
            self.assertEqual(resp.status_code, 200)
            self.assertIn('"mock_mode": true', resp.text)

            eval_resp = client.post(
                "/api/evaluate/stream",
                json={
                    "kasus": "tes evaluasi",
                    "mock_mode": False,
                },
            )
            self.assertEqual(eval_resp.status_code, 200)
            self.assertIn('"mock_mode": true', eval_resp.text)

    def test_unknown_model_rejected(self):
        client = TestClient(api.app)
        resp = client.post(
            "/api/chat/stream",
            json={
                "model": "unknown-vendor/nonexistent-model",
                "messages": [{"role": "user", "content": "halo"}],
                "mock_mode": True,
            },
        )
        self.assertEqual(resp.status_code, 400)

    def test_allowed_special_models_accepted(self):
        client = TestClient(api.app)
        for model_id in ("auto", "qwen4-max"):
            resp = client.post(
                "/api/chat/stream",
                json={
                    "model": model_id,
                    "messages": [{"role": "user", "content": "halo"}],
                    "mock_mode": True,
                },
            )
            self.assertEqual(resp.status_code, 200, msg=model_id)

    def test_input_and_body_limits_enforced(self):
        client = TestClient(api.app)
        # system_prompt terlalu panjang
        resp_sys = client.post(
            "/api/chat/stream",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "halo"}],
                "system_prompt": "a" * (api.MAX_SYSTEM_PROMPT_CHARS + 1),
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_sys.status_code, 400)

        # jumlah messages melebihi batas
        resp_msgs = client.post(
            "/api/chat/stream",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "hi"}] * (api.MAX_MESSAGES_COUNT + 1),
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_msgs.status_code, 400)

        # history di evaluate melebihi batas
        resp_hist = client.post(
            "/api/evaluate/stream",
            json={
                "kasus": "tes",
                "history": [{"role": "user", "content": "hi"}] * (api.MAX_HISTORY_COUNT + 1),
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_hist.status_code, 400)

        # body size melebihi batas
        with patch.object(api, "MAX_REQUEST_BODY_BYTES", 128):
            resp_body = client.post(
                "/api/chat/stream",
                json={
                    "model": "auto",
                    "messages": [{"role": "user", "content": "x" * 200}],
                    "mock_mode": True,
                },
            )
            self.assertEqual(resp_body.status_code, 413)


if __name__ == "__main__":
    unittest.main()
