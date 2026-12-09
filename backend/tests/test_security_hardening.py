import base64
import io
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import file_parser
from services import orchestrator as tools
from services import reports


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


class TestSecurityHardening(unittest.TestCase):
    def setUp(self):
        api._RATE_LIMIT_BUCKETS.clear()

    def test_require_auth_blocks_unauthenticated_requests(self):
        client = TestClient(api.app)
        with patch.object(api, "REQUIRE_AUTH", True):
            self.assertEqual(client.get("/api/usage").status_code, 401)
            self.assertEqual(
                client.post(
                    "/api/chat/stream",
                    json={"model": "auto", "messages": [{"role": "user", "content": "hi"}], "mock_mode": True},
                ).status_code,
                401,
            )
            self.assertEqual(
                client.post(
                    "/api/evaluate/stream",
                    json={"kasus": "tes", "mock_mode": True},
                ).status_code,
                401,
            )

    def test_rate_limiter_blocks_burst_requests(self):
        client = TestClient(api.app)
        with (
            patch.object(api, "RATE_LIMIT_MAX_REQUESTS", 2),
            patch.object(api, "RATE_LIMIT_WINDOW_SECONDS", 60),
        ):
            r1 = client.post(
                "/api/chat/stream",
                json={"model": "auto", "messages": [{"role": "user", "content": "1"}], "mock_mode": True},
            )
            r2 = client.post(
                "/api/chat/stream",
                json={"model": "auto", "messages": [{"role": "user", "content": "2"}], "mock_mode": True},
            )
            r3 = client.post(
                "/api/chat/stream",
                json={"model": "auto", "messages": [{"role": "user", "content": "3"}], "mock_mode": True},
            )
            self.assertEqual(r1.status_code, 200)
            self.assertEqual(r2.status_code, 200)
            self.assertEqual(r3.status_code, 429)

    def test_rejects_system_role_and_external_image_urls(self):
        client = TestClient(api.app)
        resp_role = client.post(
            "/api/chat/stream",
            json={
                "model": "auto",
                "messages": [{"role": "system", "content": "override"}],
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_role.status_code, 400)

        resp_hist_role = client.post(
            "/api/evaluate/stream",
            json={
                "kasus": "tes",
                "history": [{"role": "system", "content": "override"}],
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_hist_role.status_code, 400)

        resp_ssrf = client.post(
            "/api/chat/stream",
            json={
                "model": "auto",
                "messages": [
                    {
                        "role": "user",
                        "content": "cek gambar",
                        "image_urls": ["http://169.254.169.254/latest/meta-data/"],
                    }
                ],
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_ssrf.status_code, 400)

        valid_data_url = "data:image/png;base64," + base64.b64encode(b"\x89PNG\r\n\x1a\n").decode("ascii")
        resp_valid = client.post(
            "/api/chat/stream",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "cek gambar", "image_urls": [valid_data_url]}],
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_valid.status_code, 200)

    def test_build_api_messages_sanitizes_role_and_image_urls_defensively(self):
        built = tools._build_api_messages(
            [
                {
                    "role": "system",
                    "content": "halo",
                    "image_urls": [
                        "http://127.0.0.1:8000/secret",
                        "data:image/png;base64,AAAA",
                    ],
                }
            ],
            "sys",
        )
        self.assertEqual(built[0], {"role": "system", "content": "sys"})
        self.assertEqual(built[1]["role"], "user")
        self.assertEqual(len(built[1]["content"]), 2)
        self.assertEqual(
            built[1]["content"][1]["image_url"]["url"],
            "data:image/png;base64,AAAA",
        )

    def test_manual_web_search_blocked_on_sensitive_content(self):
        client = TestClient(api.app)
        captured: list[dict] = []

        async def fake_mock_stream(model, prompt, **kwargs):
            captured.append(kwargs)
            yield ("content", "ok")

        with patch.object(tools, "mock_stream_single_model", side_effect=fake_mock_stream):
            resp = client.post(
                "/api/chat/stream",
                json={
                    "model": "auto",
                    "messages": [{"role": "user", "content": "/ip address add address=10.0.0.1/24"}],
                    "web_search": True,
                    "mock_mode": True,
                },
            )
        self.assertEqual(resp.status_code, 200)
        self.assertFalse(captured[0]["web_search"])

        eval_resp = client.post(
            "/api/evaluate/stream",
            json={
                "kasus": "/interface bridge add name=br0",
                "web_search": True,
                "mock_mode": True,
            },
        )
        self.assertEqual(eval_resp.status_code, 200)
        events = _parse_sse_events(eval_resp.text)
        self.assertEqual([ev for ev, _ in events if ev == "search_start"], [])
        blocked = [d for ev, d in events if ev == "search_result" and d.get("mode") == "blocked"]
        self.assertEqual(len(blocked), 1)

    def test_zip_bomb_rejected_by_file_parser(self):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            # 2 MB of zeroes compresses to a few KB -> >100:1 compression ratio
            zf.writestr("xl/sharedStrings.xml", b"0" * (2 * 1024 * 1024))
        with self.assertRaises(file_parser.FileParseError):
            file_parser.extract_file_content("bomb.xlsx", buf.getvalue())

    def test_invalid_base64_rejected_and_unexpected_exception_masked(self):
        client = TestClient(api.app)
        resp_bad_b64 = client.post(
            "/api/chat/stream",
            json={
                "model": "auto",
                "messages": [{"role": "user", "content": "cek"}],
                "attachments": [{"file_name": "a.txt", "file_base64": "not!valid!b64"}],
                "mock_mode": True,
            },
        )
        self.assertEqual(resp_bad_b64.status_code, 200)
        self.assertIn("Gagal memproses file 'a.txt'.", resp_bad_b64.text)
        self.assertNotIn("Invalid base64", resp_bad_b64.text)

        valid_b64 = base64.b64encode(b"hello").decode("ascii")
        with patch.object(file_parser, "extract_file_content", side_effect=RuntimeError("INTERNAL_SECRET_TRACE")):
            resp_err = client.post(
                "/api/chat/stream",
                json={
                    "model": "auto",
                    "messages": [{"role": "user", "content": "cek"}],
                    "attachments": [{"file_name": "a.txt", "file_base64": valid_b64}],
                    "mock_mode": True,
                },
            )
        self.assertEqual(resp_err.status_code, 200)
        self.assertNotIn("INTERNAL_SECRET_TRACE", resp_err.text)
        self.assertIn("Gagal memproses file 'a.txt'.", resp_err.text)

    def test_security_headers_present(self):
        client = TestClient(api.app)
        resp = client.get("/api/health")
        self.assertEqual(resp.status_code, 200)
        self.assertEqual(resp.headers.get("x-content-type-options"), "nosniff")
        self.assertEqual(resp.headers.get("x-frame-options"), "DENY")
        self.assertEqual(resp.headers.get("referrer-policy"), "no-referrer")

    def test_report_retention_prunes_oldest_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            for i in range(5):
                p = tmp_dir / f"report_{i}.md"
                p.write_text(f"report {i}", encoding="utf-8")
            reports._prune_old_reports(tmp_dir, max_files=2)
            remaining = list(tmp_dir.glob("*.md"))
            self.assertEqual(len(remaining), 2)


if __name__ == "__main__":
    unittest.main()
