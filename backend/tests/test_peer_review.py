import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import orchestrator as tools
from services import peer_review


def _parse_sse_events(body: str) -> list[tuple[str, dict]]:
    events: list[tuple[str, dict]] = []
    for raw_block in body.replace("\r\n", "\n").split("\n\n"):
        if not raw_block.strip():
            continue
        ev_name = "message"
        data_lines: list[str] = []
        for line in raw_block.split("\n"):
            if line.startswith("event:"):
                ev_name = line[6:].strip()
            elif line.startswith("data:"):
                data_lines.append(line[5:].strip())
        if data_lines:
            events.append((ev_name, json.loads("\n".join(data_lines))))
    return events


class TestCrossPeerReview(unittest.IsolatedAsyncioTestCase):
    async def test_anonymization_redaction_restoration_and_borda_scores(self):
        analyst_results = [
            {"label": "qwen4-max (Alibaba)", "jawaban": "Audit 10.20.30.40 selesai, cek BGP."},
            {"label": "glm-5.4 (Alibaba)", "jawaban": "Cek OSPF di rtr-jkt1 dan firewall rule."},
            {"label": "gpt-oss-120b (Groq)", "jawaban": "Jawaban sangat panjang: " + ("x" * 3000)},
        ]
        reviewer_cfgs = [
            {"label": "qwen4-max (Alibaba)", "model": "qwen4-max", "base_url": tools.ALIBABA_URL, "api_key": "k1"},
            {"label": "gpt-oss-120b (Groq)", "model": "openai/gpt-oss-120b", "base_url": tools.GROQ_URL, "api_key": "k2"},
        ]
        seen_prompts: dict[str, str] = {}

        async def fake_reviewer(cfg: dict, prompt_user: str) -> str:
            seen_prompts[cfg["label"]] = prompt_user
            # Pastikan tidak membocorkan label model asli atau IP mentah
            self.assertNotIn("qwen4-max (Alibaba)", prompt_user)
            self.assertNotIn("10.20.30.40", prompt_user)
            self.assertIn("[IP-1]", prompt_user)
            # Cari label anonim yang memegang jawaban "Audit [IP-1]" di bagian Kumpulan Jawaban Anonim
            answers_part = prompt_user.split("Kumpulan Jawaban Anonim:\n", 1)[1]
            target_anon = "Analis A"
            for section in answers_part.split("=== "):
                if "Audit [IP-1]" in section:
                    target_anon = section.split(" ===")[0].strip()
                    break
            others = [lbl for lbl in ("Analis A", "Analis B", "Analis C") if lbl != target_anon]
            return (
                f"- {target_anon} paling tepat menangani [IP-1].\n"
                + json.dumps({"ranking": [target_anon, others[0], others[1]]})
            )

        out = await peer_review.run_cross_peer_review(
            "Audit 10.20.30.40 pada rtr-jkt1",
            analyst_results,
            reviewer_cfgs,
            reviewer_fn=fake_reviewer,
            redact_enabled=True,
            seed=42,
        )

        self.assertTrue(out["enabled"])
        self.assertEqual(out["reviewer_count"], 2)
        self.assertEqual(out["scores"]["qwen4-max (Alibaba)"], 1.0)
        # Groq prompt harus dipangkas agar aman terhadap 8.000 TPM
        self.assertIn("[dipotong agar muat TPM]", seen_prompts["gpt-oss-120b (Groq)"])
        # Output critique harus sudah di-de-anonimkan & di-de-redaksi
        for rev in out["reviews"]:
            self.assertIn("qwen4-max (Alibaba)", rev["critique"])
            self.assertIn("10.20.30.40", rev["critique"])
            self.assertNotIn("[IP-1]", rev["critique"])
            self.assertNotIn("Analis ", rev["critique"])
            self.assertEqual(rev["ranking"][0], "qwen4-max (Alibaba)")

    async def test_partial_and_total_reviewer_failures_degrade_gracefully(self):
        analyst_results = [
            {"label": "qwen4-max (Alibaba)", "jawaban": "Jawaban satu lengkap."},
            {"label": "glm-5.4 (Alibaba)", "jawaban": "Jawaban dua lengkap."},
        ]
        reviewer_cfgs = [
            {"label": "qwen4-max (Alibaba)", "model": "qwen4-max", "base_url": tools.ALIBABA_URL, "api_key": "k1"},
            {"label": "glm-5.4 (Alibaba)", "model": "glm-5.4", "base_url": tools.ALIBABA_URL, "api_key": "k2"},
        ]

        async def flaky_reviewer(cfg: dict, prompt_user: str) -> str:
            if cfg["model"] == "glm-5.4":
                raise RuntimeError("429 upstream")
            return '- Analis A bagus.\n{"ranking": ["Analis A", "Analis B"]}'

        partial = await peer_review.run_cross_peer_review(
            "tes flaky",
            analyst_results,
            reviewer_cfgs,
            reviewer_fn=flaky_reviewer,
            seed=7,
        )
        self.assertEqual(partial["reviewer_count"], 1)
        self.assertEqual(partial["total_reviewers"], 2)
        self.assertTrue(len(partial["scores"]) == 2)

        async def all_fail(cfg: dict, prompt_user: str) -> str:
            raise RuntimeError("boom")

        failed = await peer_review.run_cross_peer_review(
            "tes all fail",
            analyst_results,
            reviewer_cfgs,
            reviewer_fn=all_fail,
            seed=7,
        )
        self.assertEqual(failed["reviewer_count"], 0)
        self.assertEqual(failed["scores"], {})
        self.assertEqual(failed["summary_block"], "")

    def test_evaluate_stream_runs_peer_review_only_when_deep_think_enabled(self):
        client = TestClient(api.app)

        # 1. deep_think=False -> tidak ada peer_review_start / peer_review_result
        resp_std = client.post(
            "/api/evaluate/stream",
            json={"kasus": "Cek latency jaringan", "mock_mode": True, "deep_think": False},
        )
        self.assertEqual(resp_std.status_code, 200)
        evs_std = [ev for ev, _ in _parse_sse_events(resp_std.text)]
        self.assertNotIn("peer_review_start", evs_std)
        self.assertNotIn("peer_review_result", evs_std)

        # 2. deep_think=True -> emit peer_review_start & peer_review_result sebelum jury_start
        resp_dt = client.post(
            "/api/evaluate/stream",
            json={"kasus": "Cek latency jaringan", "mock_mode": True, "deep_think": True},
        )
        self.assertEqual(resp_dt.status_code, 200)
        parsed_dt = _parse_sse_events(resp_dt.text)
        evs_dt = [ev for ev, _ in parsed_dt]
        self.assertIn("peer_review_start", evs_dt)
        self.assertIn("peer_review_result", evs_dt)
        self.assertLess(evs_dt.index("peer_review_result"), evs_dt.index("jury_start"))
        pr_payload = next(d for ev, d in parsed_dt if ev == "peer_review_result")
        self.assertTrue(pr_payload["enabled"])
        self.assertEqual(pr_payload["reviewer_count"], len(tools.DAFTAR_ANALIS))
        self.assertTrue(len(pr_payload["scores"]) > 0)

    def test_live_evaluate_passes_peer_review_summary_to_synthesis(self):
        client = TestClient(api.app)
        captured_synthesis: dict[str, str] = {}

        async def fake_analyst(
            cfg, kasus, on_chunk, deep_think=False, on_reasoning=None, stream_timeout=None
        ):
            await on_chunk(f"isi dari {cfg['label']}")
            return {"label": cfg["label"], "jawaban": f"isi dari {cfg['label']}"}

        async def fake_jury(kasus, analyst_results, **kwargs):
            return {
                "prob_model": {r["label"]: 0.5 for r in analyst_results},
                "prob_risiko": {"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1},
                "skor_sepakat": 0.75,
                "sepakat_metode": "jaccard",
                "confidence": 0.85,
                "juri_aktif": "jev-1.13-free",
                "juri_dipakai": "jev-1.13-free",
                "juri_mode": "jev",
                "juri_runs": 1,
                "prob_model_spread": 0.0,
            }

        async def fake_peer_review(kasus, analyst_results, reviewer_cfgs, **kwargs):
            return {
                "enabled": True,
                "reviewer_count": len(reviewer_cfgs),
                "total_reviewers": len(reviewer_cfgs),
                "scores": {analyst_results[0]["label"]: 1.0, analyst_results[1]["label"]: 0.0},
                "reviews": [],
                "summary_block": "KOREKSI_PEER_PENTING: tambahkan rollback script.",
            }

        async def fake_sintesis(kasus, gabungan_teks, deep_think=False):
            captured_synthesis["gabungan"] = gabungan_teks
            yield ("content", "Sintesis final siap.")

        with (
            patch.object(tools, "MOCK_MODE", False),
            patch.object(api, "ALLOW_CLIENT_LIVE", True),
            patch.object(tools, "DAFTAR_ANALIS", tools.DAFTAR_ANALIS[:2]),
            patch.object(tools, "tanya_analis_stream", side_effect=fake_analyst),
            patch.object(tools, "evaluate_council_jury", side_effect=fake_jury),
            patch.object(tools, "run_cross_peer_review", side_effect=fake_peer_review),
            patch.object(tools, "sintesis_stream_chunks", side_effect=fake_sintesis),
            patch.object(tools, "simpan_laporan_md", return_value="mock.md"),
        ):
            resp = client.post(
                "/api/evaluate/stream",
                json={"kasus": "Audit BGP", "mock_mode": False, "deep_think": True},
            )

        self.assertEqual(resp.status_code, 200)
        self.assertIn("KOREKSI_PEER_PENTING: tambahkan rollback script.", captured_synthesis.get("gabungan", ""))

    async def test_call_reviewer_llm_skips_temperature_for_kimi_k3_and_retries_on_bad_request(self):
        from types import SimpleNamespace
        from services import peer_review

        seen_calls: list[dict] = []

        async def fake_acompletion(**kwargs):
            seen_calls.append(dict(kwargs))
            if kwargs["model"] == "openai/other-model" and "temperature" in kwargs:
                err = RuntimeError("temperature unsupported")
                err.status_code = 400
                raise err
            return SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content='{"ranking":[],"koreksi":""}'))]
            )

        with patch.object(peer_review.litellm, "acompletion", side_effect=fake_acompletion):
            res_kimi = await peer_review._call_reviewer_llm(
                {
                    "label": "kimi-k3.1-pro (Alibaba)",
                    "model": "kimi-k3.1-pro",
                    "base_url": "https://example.invalid/v1",
                    "api_key": "k-test",
                },
                "prompt",
            )
            res_other = await peer_review._call_reviewer_llm(
                {
                    "label": "other",
                    "model": "other-model",
                    "base_url": "https://example.invalid/v1",
                    "api_key": "k-test",
                },
                "prompt",
            )

        self.assertIn("ranking", res_kimi)
        self.assertIn("ranking", res_other)
        self.assertNotIn("temperature", seen_calls[0])
        self.assertIn("temperature", seen_calls[1])
        self.assertNotIn("temperature", seen_calls[2])


if __name__ == "__main__":
    unittest.main()
