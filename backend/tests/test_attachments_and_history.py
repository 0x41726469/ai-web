import base64
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import orchestrator as tools


class TestAttachmentsAndHistory(unittest.IsolatedAsyncioTestCase):
    async def test_attachment_text_emitted_with_redaction(self):
        b64 = base64.b64encode(b"password=secret123\nhost=core-1").decode("ascii")
        req = api.SingleChatRequest(
            model="auto",
            messages=[{"role": "user", "content": "cek config"}],
            mock_mode=True,
            attachments=[{"file_name": "core.conf", "file_base64": b64}],
        )
        resp = await api.chat_stream(req)
        chunks = [c async for c in resp.body_iterator]
        joined = "".join(chunks)
        self.assertIn("event: attachment_text", joined)
        self.assertIn("core.conf", joined)
        self.assertNotIn("secret123", joined)
        self.assertIn("[REDACTED]", joined)

    async def test_council_history_sent_only_to_analysts(self):
        seen_analyst_prompts: list[str] = []
        seen_jury_kasus: list[str] = []
        seen_synth_kasus: list[str] = []

        async def fake_analis(cfg, idx, kasus, on_chunk, deep_think=False, on_reasoning=None):
            seen_analyst_prompts.append(kasus)
            return {"label": cfg["label"], "jawaban": "ok"}

        async def fake_jury(kasus, model_sukses):
            seen_jury_kasus.append(kasus)
            return ({m: 0.2 for m in model_sukses}, {"rendah": 1.0}, 0.9, 0.9, "MockJury")

        async def fake_synth(kasus, gabungan_teks, deep_think=False):
            seen_synth_kasus.append(kasus)
            yield ("content", "final")

        req = api.EvaluateRequest(
            kasus="Pertanyaan baru",
            mock_mode=True,
            history=[
                {"role": "user", "content": "Turn 1 user"},
                {"role": "assistant", "content": "Turn 1 assistant"},
            ],
        )
        with (
            patch.object(tools, "mock_stream_analis", side_effect=fake_analis),
            patch.object(tools, "mock_evaluasi_juri", side_effect=fake_jury),
            patch.object(tools, "mock_sintesis_stream_chunks", side_effect=fake_synth),
            patch.object(tools, "simpan_laporan_md", return_value="hasil/test.md"),
        ):
            resp = await api.evaluate_stream(req)
            _ = [c async for c in resp.body_iterator]

        self.assertEqual(len(seen_analyst_prompts), len(tools.DAFTAR_ANALIS))
        for p in seen_analyst_prompts:
            self.assertIn("Turn 1 user", p)
            self.assertIn("Turn 1 assistant", p)
            self.assertIn("Pertanyaan baru", p)
        self.assertEqual(seen_jury_kasus, ["Pertanyaan baru"])
        self.assertEqual(seen_synth_kasus, ["Pertanyaan baru"])


if __name__ == "__main__":
    unittest.main()
