import base64
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import file_parser
from services import orchestrator as tools


class TestAttachmentEvalAndSanitize(unittest.IsolatedAsyncioTestCase):
    def test_code_extensions_sync(self):
        for ext in ("cfg", "toml", "ps1", "bat", "cmd", "tsx", "jsx", "mjs"):
            res = file_parser.extract_file_content(
                f"sample.{ext}", b"echo test"
            )
            self.assertEqual(res["category"], "code", msg=ext)

    async def test_empty_kasus_uses_attachment_name_for_report(self):
        b64 = base64.b64encode(b"ISIAN RAHASIA DOKUMEN PANJANG").decode("ascii")
        req = api.EvaluateRequest(
            kasus="",
            mock_mode=True,
            attachments=[{"file_name": "router_backup.rsc", "file_base64": b64}],
        )
        captured: dict = {}

        def fake_save(kasus_arg, *args, **kwargs):
            captured["kasus"] = kasus_arg
            captured["attachment_names"] = kwargs.get("attachment_names")
            return "hasil/mock.md"

        with patch.object(tools, "simpan_laporan_md", side_effect=fake_save):
            resp = await api.evaluate_stream(req)
            _ = [c async for c in resp.body_iterator]

        self.assertEqual(captured.get("kasus"), "router_backup.rsc")
        self.assertNotIn("ISIAN RAHASIA DOKUMEN PANJANG", captured.get("kasus", ""))


if __name__ == "__main__":
    unittest.main()
