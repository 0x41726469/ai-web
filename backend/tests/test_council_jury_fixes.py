import asyncio
import json
import random
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import openai
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import api
from services import orchestrator as tools
from services import jury as jury_svc
from services import redact as redact_svc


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


class TestCouncilJuryFixes(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        api._RATE_LIMIT_BUCKETS.clear()

    def test_defaults_and_redact_sensitif_patterns_and_false_positives(self):
        self.assertEqual(tools.ANALYST_TIMEOUT_SECONDS, 75.0)
        self.assertEqual(tools.ANALYST_DEEP_TIMEOUT_SECONDS, 150.0)
        self.assertTrue(tools.REDACT_BEFORE_JURI)

        state = tools.RedactionState()
        q_text = (
            "Audit router rtr-jkt-01 (core01.corp.local) IP 10.20.30.40 "
            "dan IPv6 2001:db8::1 MAC aa:bb:cc:dd:ee:ff di PT Acme. "
            "Region ap-southeast-1 mengalami core-dump pada rtr-jakarta."
        )
        ans_text = (
            "Node 10.20.30.40 pada sw-dist-02 terhubung ke rtr-jkt-01 "
            "dengan MAC aabb.ccdd.eeff dan community=publicRo99 token sk-secret12345678."
        )
        red_q = tools.redact_sensitif(q_text, extra_keywords=["PT Acme"], state=state)
        red_a = tools.redact_sensitif(ans_text, extra_keywords=["PT Acme"], state=state)

        # Sensitif tersamarkan dengan placeholder konsisten lintas pertanyaan & jawaban
        self.assertIn("[IP-1]", red_q)
        self.assertIn("[IP-1]", red_a)
        self.assertNotIn("10.20.30.40", red_q)
        self.assertNotIn("10.20.30.40", red_a)
        self.assertNotIn("2001:db8::1", red_q)
        self.assertNotIn("aa:bb:cc:dd:ee:ff", red_q)
        self.assertNotIn("aabb.ccdd.eeff", red_a)
        self.assertNotIn("core01.corp.local", red_q)
        self.assertNotIn("rtr-jkt-01", red_q)
        self.assertNotIn("rtr-jkt-01", red_a)
        self.assertNotIn("sw-dist-02", red_a)
        self.assertNotIn("PT Acme", red_q)
        self.assertNotIn("publicRo99", red_a)
        self.assertNotIn("sk-secret12345678", red_a)

        # Placeholder konsisten untuk rtr-jkt-01 di kedua teks
        rtr_placeholder = state.value_to_placeholder["rtr-jkt-01"]
        self.assertIn(rtr_placeholder, red_q)
        self.assertIn(rtr_placeholder, red_a)

        # False positive tidak boleh tersamarkan
        self.assertIn("ap-southeast-1", red_q)
        self.assertIn("core-dump", red_q)
        self.assertIn("rtr-jakarta", red_q)

        # De-redaksi mengembalikan nilai asli
        restored = tools.deredact_sensitif(red_q, state)
        self.assertEqual(restored, q_text)

    def test_mechanical_jaccard_strips_stopwords_and_code_fences(self):
        a1 = (
            "Untuk masalah ini terapkan circuit breaker dan queue asinkron.\n"
            "```python\nprint('unique_code_token_alpha')\n```"
        )
        a2 = (
            "The solution is circuit breaker with queue asinkron.\n"
            "```bash\necho unique_code_token_beta\n```"
        )
        score = tools.hitung_skor_sepakat_mekanis([a1, a2])
        # Code fences dibuang & stopwords (untuk/ini/dan/the/is/with) dibuang ->
        # {masalah, terapkan, circuit, breaker, queue, asinkron} vs {solution, circuit, breaker, queue, asinkron}
        # intersection=4, union=7 => 4/7 = 0.5714
        self.assertAlmostEqual(score, round(4 / 7, 4), places=4)
        self.assertNotIn("skor_sepakat", tools.JuryStructuredEvaluation.model_fields)

    async def test_anti_bias_shuffle_redaction_and_full_text_restoration_all_paths(self):
        analysts = [
            {"label": "qwen4-max (Alibaba)", "jawaban": "Gunakan BGP failover di 10.10.1.1 dan rtr-core-01."},
            {"label": "glm-5.4 (Alibaba)", "jawaban": "Aktifkan BFD pada 10.10.1.1 menuju sw-agg-02."},
            {"label": "gpt-oss-120b (Groq)", "jawaban": "Audit link flapping pada rtr-core-01."},
        ]

        seen_inputs: list[tuple[str, str, list[str]]] = []

        async def fake_jev_fail(kasus_in, gabungan_in, model_sukses):
            seen_inputs.append(("jev", kasus_in, list(model_sukses)))
            # Tidak boleh ada nama model asli maupun IP/hostname asli
            self.assertNotIn("qwen4-max", gabungan_in)
            self.assertNotIn("10.10.1.1", gabungan_in)
            self.assertNotIn("rtr-core-01", gabungan_in)
            self.assertEqual(model_sukses, ["Analis A", "Analis B", "Analis C"])
            raise RuntimeError("jev down")

        async def fake_instructor_ok(kasus_in, gabungan_in, model_sukses):
            seen_inputs.append(("instructor", kasus_in, list(model_sukses)))
            # Redaksi dijalankan SEKALI sebelum percabangan -> instructor juga menerima teks teredaksi & anonim
            self.assertNotIn("qwen4-max", gabungan_in)
            self.assertNotIn("10.10.1.1", kasus_in)
            self.assertNotIn("10.10.1.1", gabungan_in)
            self.assertNotIn("rtr-core-01", gabungan_in)

            return (
                {"Analis A": 0.6, "Analis B": 0.3, "Analis C": 0.1},
                {"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1},
                0.0,
                0.91,
                "qwen4-max (Alibaba)",
                {
                    "mode": "instructor",
                    "model": "qwen4-max",
                    "keputusan_akhir": (
                        "Analis A unggul untuk rute [IP-1] di [HOST-1], "
                        "sedangkan Analis B melengkapi konfigurasi."
                    ),
                },
            )

        res = await tools.evaluate_council_jury(
            "Diagnosa link 10.10.1.1 pada rtr-core-01",
            analysts,
            jev_fn=fake_jev_fail,
            instructor_fn=fake_instructor_ok,
            use_jev=True,
            redact_before_juri=True,
            rng=random.Random(42),
        )

        self.assertEqual([x[0] for x in seen_inputs], ["jev", "jev", "jev", "instructor"])
        self.assertEqual(res["juri_mode"], "instructor")
        self.assertEqual(res["juri_dipakai"], "qwen4-max")
        self.assertEqual(res["sepakat_metode"], "jaccard")
        self.assertEqual(res["juri_runs"], 1)
        self.assertEqual(res["prob_model_spread"], 0.0)

        # Verifikasi prob_model di-de-anonimkan sesuai urutan fallback dan tidak ada label Analis X
        top_model = max(res["prob_model"], key=res["prob_model"].get)
        self.assertAlmostEqual(res["prob_model"][top_model], 0.6)
        self.assertEqual(sorted(res["prob_model"].values()), [0.1, 0.3, 0.6])

        # Verifikasi teks keputusan_akhir tidak membocorkan label 'Analis X' atau placeholder '[IP-n]'/'[HOST-n]'
        keputusan = res["keputusan_akhir"]
        self.assertNotIn("Analis A", keputusan)
        self.assertNotIn("Analis B", keputusan)
        self.assertNotIn("[IP-", keputusan)
        self.assertNotIn("[HOST-", keputusan)
        self.assertIn(top_model, keputusan)
        self.assertIn("10.10.1.1", keputusan)
        self.assertIn("rtr-core-01", keputusan)

    async def test_systemone_and_typesafe_prompts_exclude_sepakat_and_track_metadata(self):
        captured_payloads: list[dict] = []

        def fake_post(payload_bytes, url="", api_key=""):
            payload = json.loads(payload_bytes.decode("utf-8"))
            captured_payloads.append(payload)
            return {
                "model": "jev-1.13-free",
                "answers": {
                    "model_terbaik": {
                        "probabilities": {"Analis A": 0.7, "Analis B": 0.3},
                        "confidence": 0.88,
                    },
                    "tingkat_risiko": {
                        "probabilities": {"rendah": 0.8, "sedang": 0.15, "tinggi": 0.05},
                    },
                },
            }

        analysts = [
            {"label": "m1", "jawaban": "Pakai failover BGP untuk 10.0.0.1"},
            {"label": "m2", "jawaban": "Pakai failover BGP pada 10.0.0.1"},
        ]

        with (
            patch.object(jury_svc, "_post_systemone_sync", side_effect=fake_post),
            patch.object(jury_svc, "OPENCODE_ZEN_KEY", "zen-test-key"),
        ):
            res = await tools.evaluate_council_jury(
                "Cek 10.0.0.1",
                analysts,
                use_jev=True,
                redact_before_juri=True,
                rng=random.Random(7),
            )

        self.assertEqual(len(captured_payloads), 1)
        self.assertNotIn("sepakat", captured_payloads[0]["questions"])
        self.assertEqual(res["juri_mode"], "jev")
        self.assertEqual(res["juri_dipakai"], "jev-1.13-free")
        self.assertEqual(res["sepakat_metode"], "jaccard")
        self.assertGreater(res["skor_sepakat"], 0.5)

        # Uji fallback: Jev gagal -> instructor gagal -> typesafe_fallback
        class FakeAdapter:
            def __init__(self, **kwargs):
                self.seen_questions = None

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

            async def system_one(self, state, questions, model):
                self.seen_questions = questions
                assert "sepakat" not in questions
                return SimpleNamespace(
                    choices={
                        "model_terbaik": SimpleNamespace(
                            probabilities={k: 0.5 for k in questions["model_terbaik"].criteria}
                        ),
                        "tingkat_risiko": SimpleNamespace(
                            probabilities={"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1}
                        ),
                    }
                )

        async def fail_jev(*args, **kwargs):
            raise RuntimeError("jev failed")

        with (
            patch.object(jury_svc, "AsyncSystemOneAdapterClient", FakeAdapter),
            patch.object(jury_svc, "buat_provider_typesafe", return_value="fake-provider"),
            patch.object(jury_svc, "ALIBABA_KEY", "test-key"),
            patch.object(jury_svc, "GROQ_KEY", "groq-key"),
            patch.object(
                jury_svc.instructor,
                "from_litellm",
                return_value=SimpleNamespace(
                    chat=SimpleNamespace(
                        completions=SimpleNamespace(
                            create=lambda **kw: (_ for _ in ()).throw(RuntimeError("instructor fail"))
                        )
                    )
                ),
            ),
        ):
            res_fb = await tools.evaluate_council_jury(
                "Cek 10.0.0.1",
                analysts,
                jev_fn=fail_jev,
                use_jev=True,
                redact_before_juri=True,
                rng=random.Random(7),
            )
        self.assertEqual(res_fb["juri_mode"], "typesafe_fallback")
        self.assertEqual(res_fb["juri_dipakai"], tools.MODEL_JURI_QWEN)

    async def test_evaluate_stream_analyst_timeout_continues_with_min_2_and_closes_streams(self):
        closed_streams = 0
        closed_clients = 0

        class SlowHangingStream:
            def __aiter__(self):
                return self

            async def __anext__(self):
                await asyncio.sleep(5)
                return SimpleNamespace(choices=[])

            async def aclose(self):
                nonlocal closed_streams
                closed_streams += 1

        class FastStream:
            def __init__(self, text):
                self._items = [SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text, reasoning_content=None))])]
                self._idx = 0

            def __aiter__(self):
                return self

            async def __anext__(self):
                if self._idx >= len(self._items):
                    raise StopAsyncIteration
                val = self._items[self._idx]
                self._idx += 1
                return val

            async def aclose(self):
                nonlocal closed_streams
                closed_streams += 1

        class FakeCompletions:
            async def create(self, model, **kwargs):
                if "glm" in model or "nemotron" in model:
                    return SlowHangingStream()
                return FastStream("Terapkan BGP graceful restart.")

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.chat = SimpleNamespace(completions=FakeCompletions())

            async def close(self):
                nonlocal closed_clients
                closed_clients += 1

        async def fake_eval_jury(kasus, analyst_results_list, **kwargs):
            self.assertEqual(len(analyst_results_list), 3)
            return {
                "prob_model": {r["label"]: round(1 / 3, 4) for r in analyst_results_list},
                "prob_risiko": {"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1},
                "skor_sepakat": 0.85,
                "sepakat_metode": "jaccard",
                "confidence": 0.9,
                "juri_aktif": "jev-1.13-free",
                "juri_dipakai": "jev-1.13-free",
                "juri_mode": "jev",
            }

        async def fake_synth(*args, **kwargs):
            yield ("content", "Keputusan final")

        req = api.EvaluateRequest(kasus="Audit BGP", mock_mode=False)
        with (
            patch.object(api, "ALLOW_CLIENT_LIVE", True),
            patch.object(tools, "MOCK_MODE", False),
            patch.object(tools, "ANALYST_TIMEOUT_SECONDS", 0.08),
            patch.object(tools, "AsyncOpenAI", FakeClient),
            patch.object(tools, "evaluate_council_jury", side_effect=fake_eval_jury),
            patch.object(tools, "sintesis_stream_chunks", side_effect=fake_synth),
            patch.object(tools, "simpan_laporan_md", return_value="hasil/test.md"),
        ):
            resp = await api.evaluate_stream(req)
            raw = "".join([c async for c in resp.body_iterator])

        events = _parse_sse_events(raw)
        timed_out_events = [
            d for ev, d in events if ev == "analyst_done" and d.get("timed_out") is True
        ]
        self.assertEqual(len(timed_out_events), 2)
        self.assertGreaterEqual(closed_streams, 5)
        self.assertGreaterEqual(closed_clients, 5)

        jury_ev = next(d for ev, d in events if ev == "jury_result")
        self.assertEqual(jury_ev["juri_dipakai"], "jev-1.13-free")
        self.assertEqual(jury_ev["juri_mode"], "jev")
        self.assertEqual(jury_ev["sepakat_metode"], "jaccard")

        done_ev = next(d for ev, d in events if ev == "done")
        self.assertEqual(done_ev["juri_dipakai"], "jev-1.13-free")
        self.assertEqual(done_ev["juri_mode"], "jev")

    async def test_evaluate_stream_deep_think_uses_deep_timeout(self):
        seen_stream_timeouts = []
        seen_deep_think = []

        async def fake_tanya_analis_stream(
            cfg, kasus, on_chunk, deep_think=False, on_reasoning=None, stream_timeout=None
        ):
            seen_deep_think.append(deep_think)
            seen_stream_timeouts.append(stream_timeout)
            return {
                "label": cfg["label"],
                "provider": cfg["provider"],
                "jawaban": "Analisis lengkap BGP.",
                "durasi": 0.1,
                "prompt_tokens": 10,
                "completion_tokens": 20,
                "total_tokens": 30,
            }

        async def fake_eval_jury(kasus, analyst_results_list, **kwargs):
            return {
                "prob_model": {r["label"]: 0.5 for r in analyst_results_list},
                "prob_risiko": {"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1},
                "skor_sepakat": 0.85,
                "sepakat_metode": "jaccard",
                "confidence": 0.9,
                "juri_aktif": "jev-1.13-free",
                "juri_dipakai": "jev-1.13-free",
                "juri_mode": "jev",
            }

        async def fake_synth(*args, **kwargs):
            yield ("content", "Keputusan final")

        req = api.EvaluateRequest(kasus="Audit BGP", mock_mode=False, deep_think=True)
        with (
            patch.object(api, "ALLOW_CLIENT_LIVE", True),
            patch.object(tools, "MOCK_MODE", False),
            patch.object(tools, "ANALYST_TIMEOUT_SECONDS", 75.0),
            patch.object(tools, "ANALYST_DEEP_TIMEOUT_SECONDS", 150.0),
            patch.object(tools, "DAFTAR_ANALIS", tools.DAFTAR_ANALIS[:2]),
            patch.object(tools, "tanya_analis_stream", side_effect=fake_tanya_analis_stream),
            patch.object(tools, "evaluate_council_jury", side_effect=fake_eval_jury),
            patch.object(tools, "sintesis_stream_chunks", side_effect=fake_synth),
            patch.object(tools, "simpan_laporan_md", return_value="hasil/test.md"),
        ):
            resp = await api.evaluate_stream(req)
            _ = "".join([c async for c in resp.body_iterator])

        self.assertEqual(seen_deep_think, [True, True])
        self.assertEqual(seen_stream_timeouts, [150.0, 150.0])

    async def test_tanya_analis_stream_does_not_retry_after_partial_output(self):
        attempts = 0

        class PartialThenTimeoutStream:
            def __init__(self):
                self._step = 0

            def __aiter__(self):
                return self

            async def __anext__(self):
                if self._step == 0:
                    self._step += 1
                    return SimpleNamespace(
                        choices=[
                            SimpleNamespace(
                                delta=SimpleNamespace(content=None, reasoning_content="Berpikir...")
                            )
                        ]
                    )
                raise TimeoutError("stream timed out mid-generation")

            async def aclose(self):
                return None

        class FakeCompletions:
            async def create(self, **kwargs):
                nonlocal attempts
                attempts += 1
                return PartialThenTimeoutStream()

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.chat = SimpleNamespace(completions=FakeCompletions())

            async def close(self):
                return None

        cfg = {
            "nama": "qwen4-max",
            "provider": "Alibaba",
            "model": "qwen4-max",
            "api_key": "test-key",
            "base_url": "https://example.invalid/v1",
        }
        async def noop(*_args):
            return None

        with patch.object(tools, "AsyncOpenAI", FakeClient):
            with self.assertRaises(TimeoutError):
                await tools.tanya_analis_stream(
                    cfg,
                    "Audit BGP",
                    on_chunk=noop,
                    deep_think=True,
                    on_reasoning=noop,
                    stream_timeout=150.0,
                )

        self.assertEqual(attempts, 1)

    async def test_evaluate_stream_idle_timeout_allows_long_active_stream(self):
        async def active_slow_mock(cfg, idx, kasus, on_chunk, deep_think=False, on_reasoning=None):
            for step in range(4):
                await asyncio.sleep(0.04)
                if idx == 0:
                    await on_chunk(f"chunk-{step} ")
                else:
                    await on_reasoning(f"reason-{step} ")
            if idx == 1:
                await on_chunk("final-answer")
            return {"label": cfg["label"], "jawaban": f"jawaban-{idx}"}

        async def fake_eval_jury(kasus, analyst_results_list, **kwargs):
            return {
                "prob_model": {r["label"]: 0.5 for r in analyst_results_list},
                "prob_risiko": {"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1},
                "skor_sepakat": 0.85,
                "sepakat_metode": "jaccard",
                "confidence": 0.9,
                "juri_aktif": "mock-juri",
                "juri_dipakai": "mock-juri",
                "juri_mode": "mock",
            }

        async def fake_synth(*args, **kwargs):
            yield ("content", "Keputusan final")

        req = api.EvaluateRequest(kasus="Audit BGP", mock_mode=True, deep_think=True)
        with (
            patch.object(tools, "ANALYST_TIMEOUT_SECONDS", 0.08),
            patch.object(tools, "DAFTAR_ANALIS", tools.DAFTAR_ANALIS[:2]),
            patch.object(tools, "mock_stream_analis", side_effect=active_slow_mock),
            patch.object(tools, "mock_evaluasi_juri", side_effect=fake_eval_jury),
            patch.object(tools, "mock_sintesis_stream_chunks", side_effect=fake_synth),
            patch.object(tools, "simpan_laporan_md", return_value="hasil/test.md"),
        ):
            resp = await api.evaluate_stream(req)
            raw = "".join([c async for c in resp.body_iterator])

        events = _parse_sse_events(raw)
        done_events = [d for ev, d in events if ev == "analyst_done"]
        self.assertEqual(len(done_events), 2)
        self.assertTrue(all(d.get("status") == "done" for d in done_events))
        self.assertFalse(any(d.get("timed_out") for d in done_events))
        self.assertTrue(any(ev == "done" for ev, _ in events))

    async def test_evaluate_stream_passes_system_prompt_to_analysts_and_synthesis(self):
        analyst_prompts: list[str] = []
        synth_prompts: list[str] = []

        async def fake_analyst(
            cfg,
            kasus,
            on_chunk,
            deep_think=False,
            on_reasoning=None,
            stream_timeout=None,
            system_prompt="",
        ):
            analyst_prompts.append(system_prompt)
            return {"label": cfg["label"], "jawaban": "Analisa BGP."}

        async def fake_eval_jury(kasus, analyst_results_list, **kwargs):
            return {
                "prob_model": {r["label"]: 0.5 for r in analyst_results_list},
                "prob_risiko": {"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1},
                "skor_sepakat": 0.85,
                "sepakat_metode": "jaccard",
                "confidence": 0.9,
                "juri_aktif": "jev-1.13-free",
                "juri_dipakai": "jev-1.13-free",
                "juri_mode": "jev",
            }

        async def fake_synth(kasus, gabungan_teks, deep_think=False, system_prompt=""):
            synth_prompts.append(system_prompt)
            yield ("content", "Keputusan final")

        req = api.EvaluateRequest(
            kasus="Audit BGP",
            mock_mode=False,
            system_prompt="Panggil user gua, pakai gaya santai.",
        )
        with (
            patch.object(api, "ALLOW_CLIENT_LIVE", True),
            patch.object(tools, "MOCK_MODE", False),
            patch.object(tools, "DAFTAR_ANALIS", tools.DAFTAR_ANALIS[:2]),
            patch.object(tools, "tanya_analis_stream", side_effect=fake_analyst),
            patch.object(tools, "evaluate_council_jury", side_effect=fake_eval_jury),
            patch.object(tools, "sintesis_stream_chunks", side_effect=fake_synth),
            patch.object(tools, "simpan_laporan_md", return_value="hasil/test.md"),
        ):
            resp = await api.evaluate_stream(req)
            _ = "".join([c async for c in resp.body_iterator])

        self.assertEqual(analyst_prompts, ["Panggil user gua, pakai gaya santai."] * 2)
        self.assertEqual(synth_prompts, ["Panggil user gua, pakai gaya santai."])

    def test_evaluate_stream_fails_clearly_when_fewer_than_2_analysts_succeed(self):
        client = TestClient(api.app)

        async def mostly_fail(cfg, idx, kasus, on_chunk, deep_think=False, on_reasoning=None):
            if idx == 0:
                return {"label": cfg["label"], "jawaban": "Hanya satu berhasil"}
            await asyncio.sleep(5)
            return {"label": cfg["label"], "jawaban": "terlambat"}

        with (
            patch.object(tools, "ANALYST_TIMEOUT_SECONDS", 0.08),
            patch.object(tools, "mock_stream_analis", side_effect=mostly_fail),
        ):
            resp = client.post(
                "/api/evaluate/stream",
                json={"kasus": "Tes gagal", "mock_mode": True},
            )
        self.assertEqual(resp.status_code, 200)
        events = _parse_sse_events(resp.text)
        err_events = [d for ev, d in events if ev == "error"]
        self.assertEqual(len(err_events), 1)
        self.assertIn("minimal 2 analis", err_events[0]["message"])
        self.assertEqual([ev for ev, _ in events if ev == "jury_result"], [])

    def test_mock_mode_preserves_086_and_adds_metadata(self):
        client = TestClient(api.app)
        with patch.object(tools, "simpan_laporan_md", return_value="hasil/mock.md"):
            resp = client.post(
                "/api/evaluate/stream",
                json={"kasus": "Tes mock metadata", "mock_mode": True},
            )
        self.assertEqual(resp.status_code, 200)
        events = _parse_sse_events(resp.text)
        jury_ev = next(d for ev, d in events if ev == "jury_result")
        self.assertEqual(jury_ev["skor_sepakat"], 0.86)
        self.assertEqual(jury_ev["juri_mode"], "mock")
        self.assertEqual(jury_ev["sepakat_metode"], "mock")
        self.assertTrue(bool(jury_ev["juri_dipakai"]))
        done_ev = next(d for ev, d in events if ev == "done")
        self.assertEqual(done_ev["juri_mode"], "mock")
        self.assertEqual(done_ev["juri_dipakai"], jury_ev["juri_dipakai"])

    def test_redact_ipv4_fqdn_trailing_period_and_multi_dot_guards(self):
        text = (
            "Router di 10.1.2.3. Dan host router.corp.local. "
            "OID 1.2.3.4.5 atau domain gw.corp.local.example.com tetap utuh."
        )
        out = tools.redact_sensitif(text)
        self.assertIn("Router di [IP-1].", out)
        self.assertIn("host [HOST-1].", out)
        self.assertNotIn("10.1.2.3", out)
        self.assertNotIn("router.corp.local", out)
        self.assertIn("1.2.3.4.5", out)
        self.assertIn("gw.corp.local.example.com", out)

    def test_redact_sensitif_redos_bounded_under_1s(self):
        payload = "-" * 20_000
        start = time.perf_counter()
        out = tools.redact_sensitif(payload)
        elapsed = time.perf_counter() - start
        self.assertEqual(out, payload)
        self.assertLess(elapsed, 1.0)

    def test_redact_ipv6_ignores_cpp_namespaces_and_times_but_redacts_real_ipv6(self):
        text = (
            "Gunakan std::string atau Foo::bar pada jam 12:30:45; "
            "link-local fe80::1 dan global 2001:db8::ff00:42:8329 harus disamarkan."
        )
        out = tools.redact_sensitif(text)
        self.assertIn("std::string", out)
        self.assertIn("Foo::bar", out)
        self.assertIn("12:30:45", out)
        self.assertNotIn("fe80::1", out)
        self.assertNotIn("2001:db8::ff00:42:8329", out)
        self.assertIn("[IPV6-1]", out)
        self.assertIn("[IPV6-2]", out)

    async def test_tanya_analis_stream_keeps_client_open_across_retries_and_closes_litellm_streams(self):
        client_instances: list[object] = []

        class FakeStream:
            def __init__(self, pieces):
                self._pieces = list(pieces)
                self._idx = 0
                self.closed = False

            def __aiter__(self):
                return self

            async def __anext__(self):
                if self._idx >= len(self._pieces):
                    raise StopAsyncIteration
                val = self._pieces[self._idx]
                self._idx += 1
                return SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content=val, reasoning_content=None))]
                )

            async def aclose(self):
                self.closed = True

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.closed = False
                self.attempt = 0
                self.streams: list[FakeStream] = []
                self.closed_at_attempt_2: bool | None = None
                client_instances.append(self)
                self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

            async def _create(self, **kwargs):
                self.attempt += 1
                if self.attempt == 1:
                    req = SimpleNamespace(method="POST", url="https://example.com", headers={})
                    resp = SimpleNamespace(status_code=429, headers={}, request=req, text="429", history=[], next_request=None)
                    raise openai.RateLimitError(message="429", response=resp, body=None)
                # Pada attempt ke-2, client belum boleh ditutup!
                self.closed_at_attempt_2 = self.closed
                s = FakeStream(["ok-retry"])
                self.streams.append(s)
                return s

            async def close(self):
                self.closed = True

        cfg = {
            "label": "qwen4-max (Alibaba)",
            "model": "qwen4-max",
            "base_url": tools.ALIBABA_URL,
            "api_key": "k",
            "delay_awal": 0.0,
        }

        async def noop(_):
            return None

        async def fast_sleep(_):
            return None

        with (
            patch.object(tools, "AsyncOpenAI", FakeClient),
            patch.object(asyncio, "sleep", side_effect=fast_sleep),
        ):
            res = await tools.tanya_analis_stream(cfg, "tes retry", noop)

        self.assertEqual(res["jawaban"], "ok-retry")
        self.assertEqual(len(client_instances), 1)
        fc = client_instances[0]
        self.assertFalse(fc.closed_at_attempt_2)
        self.assertTrue(fc.closed)
        self.assertTrue(all(s.closed for s in fc.streams))

        # Uji jalur litellm (CustomStreamWrapper-style: aclose() dan fallback completion_stream)
        from litellm.litellm_core_utils.streaming_handler import CustomStreamWrapper

        self.assertTrue(hasattr(CustomStreamWrapper, "aclose"))

        inner_closed = False

        class FakeInnerStream:
            async def aclose(self):
                nonlocal inner_closed
                inner_closed = True

        class FakeLiteLLMWrapperNoAclose:
            def __init__(self):
                self.completion_stream = FakeInnerStream()

            def __aiter__(self):
                return self

            async def __anext__(self):
                await asyncio.sleep(5)
                return SimpleNamespace(choices=[])

        async def fake_litellm_stream(*args, **kwargs):
            return FakeLiteLLMWrapperNoAclose()

        with (
            patch.object(tools, "AsyncOpenAI", tools._DEFAULT_ASYNC_OPENAI),
            patch.object(tools, "_create_litellm_stream", side_effect=fake_litellm_stream),
        ):
            with self.assertRaises(asyncio.TimeoutError):
                await asyncio.wait_for(
                    tools.tanya_analis_stream(cfg, "tes timeout", noop),
                    timeout=0.05,
                )
        self.assertTrue(inner_closed)

    def test_single_active_analyst_runs_jury_and_distinguishes_failure_message(self):
        client = TestClient(api.app)
        single_analyst = [tools.DAFTAR_ANALIS[0]]

        with (
            patch.object(tools, "DAFTAR_ANALIS", single_analyst),
            patch.object(tools, "simpan_laporan_md", return_value="hasil/single.md"),
        ):
            ok_resp = client.post(
                "/api/evaluate/stream",
                json={"kasus": "Tes 1 analis aktif", "mock_mode": True},
            )
        self.assertEqual(ok_resp.status_code, 200)
        ok_events = _parse_sse_events(ok_resp.text)
        self.assertEqual(len([ev for ev, _ in ok_events if ev == "jury_result"]), 1)
        self.assertEqual([ev for ev, _ in ok_events if ev == "error"], [])

        async def fail_single(*args, **kwargs):
            raise RuntimeError("boom")

        with (
            patch.object(tools, "DAFTAR_ANALIS", single_analyst),
            patch.object(tools, "mock_stream_analis", side_effect=fail_single),
        ):
            err_resp = client.post(
                "/api/evaluate/stream",
                json={"kasus": "Tes 1 analis gagal", "mock_mode": True},
            )
        err_events = _parse_sse_events(err_resp.text)
        err_msgs = [d["message"] for ev, d in err_events if ev == "error"]
        self.assertEqual(len(err_msgs), 1)
        self.assertIn("Satu-satunya analis aktif", err_msgs[0])
        self.assertNotIn("minimal 2 analis", err_msgs[0])

    async def test_evaluate_council_jury_logs_warning_exception_type_only_on_jev_failure(self):
        analysts = [
            {"label": "m1", "jawaban": "Gunakan failover BGP."},
            {"label": "m2", "jawaban": "Gunakan failover BGP."},
        ]

        async def fail_jev(*args, **kwargs):
            raise RuntimeError("SECRET_INTERNAL_PAYLOAD_DETAIL")

        async def ok_instructor(kasus_in, gabungan_in, model_sukses):
            return (
                {"Analis A": 0.5, "Analis B": 0.5},
                {"rendah": 0.8, "sedang": 0.1, "tinggi": 0.1},
                0.0,
                0.9,
                "qwen4-max (Alibaba)",
                {"mode": "instructor", "model": "qwen4-max"},
            )

        with self.assertLogs("netcore.jury", level="WARNING") as cm:
            res = await tools.evaluate_council_jury(
                "Tes log jev",
                analysts,
                jev_fn=fail_jev,
                instructor_fn=ok_instructor,
                use_jev=True,
                rng=random.Random(1),
            )

        self.assertEqual(res["juri_mode"], "instructor")
        joined_logs = "\n".join(cm.output)
        self.assertIn("RuntimeError", joined_logs)
        self.assertNotIn("SECRET_INTERNAL_PAYLOAD_DETAIL", joined_logs)

    async def test_single_active_analyst_live_sets_skor_sepakat_none_and_na_method(self):
        self.assertIsNone(tools.hitung_skor_sepakat_mekanis([]))
        self.assertIsNone(tools.hitung_skor_sepakat_mekanis(["Hanya satu jawaban"]))

        single_analyst = [tools.DAFTAR_ANALIS[0]]

        class FastSingleStream:
            def __init__(self):
                self._done = False

            def __aiter__(self):
                return self

            async def __anext__(self):
                if self._done:
                    raise StopAsyncIteration
                self._done = True
                return SimpleNamespace(
                    choices=[SimpleNamespace(delta=SimpleNamespace(content="Solusi tunggal.", reasoning_content=None))]
                )

            async def aclose(self):
                return None

        class FakeClient:
            def __init__(self, *args, **kwargs):
                self.chat = SimpleNamespace(
                    completions=SimpleNamespace(create=lambda **kw: self._create())
                )

            async def _create(self):
                return FastSingleStream()

            async def close(self):
                return None

        async def ok_instructor(kasus_in, gabungan_in, model_sukses):
            self.assertEqual(model_sukses, ["Analis A"])
            return (
                {"Analis A": 1.0},
                {"rendah": 0.9, "sedang": 0.1, "tinggi": 0.0},
                0.0,
                0.95,
                "qwen4-max (Alibaba)",
                {"mode": "instructor", "model": "qwen4-max"},
            )

        async def fake_synth(*args, **kwargs):
            yield ("content", "Ringkasan tunggal")

        req = api.EvaluateRequest(kasus="Audit 1 analis aktif", mock_mode=False)
        with (
            patch.object(api, "ALLOW_CLIENT_LIVE", True),
            patch.object(tools, "MOCK_MODE", False),
            patch.object(tools, "DAFTAR_ANALIS", single_analyst),
            patch.object(tools, "OPENCODE_ZEN_KEY", ""),
            patch.object(tools, "AsyncOpenAI", FakeClient),
            patch.object(tools, "evaluasi_via_instructor", side_effect=ok_instructor),
            patch.object(tools, "sintesis_stream_chunks", side_effect=fake_synth),
            patch.object(tools, "simpan_laporan_md", return_value="hasil/single_live.md") as save_mock,
        ):
            resp = await api.evaluate_stream(req)
            raw = "".join([c async for c in resp.body_iterator])

        events = _parse_sse_events(raw)
        jury_ev = next(d for ev, d in events if ev == "jury_result")
        self.assertIsNone(jury_ev["skor_sepakat"])
        self.assertEqual(jury_ev["sepakat_metode"], "n/a")
        done_ev = next(d for ev, d in events if ev == "done")
        self.assertEqual(done_ev["sepakat_metode"], "n/a")

        # Pastikan simpan_laporan_md nyata juga aman menerima skor_sepakat=None
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            orig_file = Path(tools.simpan_laporan_md.__globals__["__file__"])
            fake_mod_file = Path(tmp) / "services" / "reports.py"
            fake_mod_file.parent.mkdir(parents=True, exist_ok=True)
            with patch.dict(tools.simpan_laporan_md.__globals__, {"__file__": str(fake_mod_file)}):
                rel = tools.simpan_laporan_md(
                    "Tes 1 analis",
                    "qwen4-max",
                    {"qwen4-max (Alibaba)": 1.0},
                    {"rendah": 0.9, "sedang": 0.1, "tinggi": 0.0},
                    None,
                    0.95,
                    "Ringkasan",
                    sepakat_metode="n/a",
                )
                content = (Path(tmp) / rel).read_text(encoding="utf-8")
                self.assertIn("**Skor Konsensus Lintas-Vendor:** N/A", content)
        self.assertTrue(save_mock.called)

    def test_space_separated_secrets_redacted_and_safe_phrases_preserved(self):
        cases_redacted = [
            ("rtr-jkt1 10.1.2.3. community public123", ["public123", "10.1.2.3", "rtr-jkt1"]),
            ("community public123", ["public123"]),
            ("snmp community public123 di 10.1.2.3", ["public123", "10.1.2.3"]),
            ("password Rahasia123 buat admin", ["Rahasia123"]),
            ("pakai password P@ssw0rd! ya", ["P@ssw0rd!"]),
            ("secret is abc-123-xyz", ["abc-123-xyz"]),
        ]
        for raw, secrets in cases_redacted:
            state = tools.RedactionState()
            red = tools.redact_sensitif(raw, state=state)
            for s in secrets:
                self.assertNotIn(s, red, msg=f"{s} leaked in {red}")
            self.assertIn("[SECRET-", red, msg=raw)
            self.assertEqual(tools.deredact_sensitif(red, state), raw)

        safe_phrases = [
            "ganti password admin kemarin; token expired",
            "community string itu apa",
            "password policy 8 karakter",
        ]
        for phrase in safe_phrases:
            state = tools.RedactionState()
            red = tools.redact_sensitif(phrase, state=state)
            self.assertEqual(red, phrase, msg=f"False positive redaction: {red}")

        for payload in ("password " * 20_000, "-" * 20_000):
            start = time.perf_counter()
            out = tools.redact_sensitif(payload)
            elapsed = time.perf_counter() - start
            self.assertEqual(out, payload)
            self.assertLess(elapsed, 1.0)

    async def test_jev_multi_permutation_averaging_and_partial_failure(self):
        analysts = [
            {"label": "model-alpha", "jawaban": "ALPHA_MARKER terapkan BGP graceful restart."},
            {"label": "model-beta", "jawaban": "BETA_MARKER aktifkan BFD timer cepat."},
            {"label": "model-gamma", "jawaban": "GAMMA_MARKER audit link interface core."},
        ]

        seen_orders: list[tuple[str, ...]] = []

        def _identify_order(gabungan_in: str) -> tuple[str, ...]:
            order: list[str] = []
            for block in gabungan_in.split("=== Pendapat "):
                if not block.strip():
                    continue
                if "ALPHA_MARKER" in block:
                    order.append("model-alpha")
                elif "BETA_MARKER" in block:
                    order.append("model-beta")
                elif "GAMMA_MARKER" in block:
                    order.append("model-gamma")
            return tuple(order)

        # Jev palsu memberi skor berbeda berdasarkan posisi urutan (bias posisi):
        # posisi Analis A selalu dapat +0.10 ekstra, lalu dinormalisasi / diset eksplisit per urutan
        run_configs: list[tuple[dict[str, float], dict[str, float], float]] = [
            # Run 0: Analis A=0.60, Analis B=0.25, Analis C=0.15
            ({"Analis A": 0.60, "Analis B": 0.25, "Analis C": 0.15}, {"rendah": 0.6, "sedang": 0.3, "tinggi": 0.1}, 0.80),
            # Run 1: Analis A=0.50, Analis B=0.30, Analis C=0.20
            ({"Analis A": 0.50, "Analis B": 0.30, "Analis C": 0.20}, {"rendah": 0.7, "sedang": 0.2, "tinggi": 0.1}, 0.90),
            # Run 2: Analis A=0.40, Analis B=0.35, Analis C=0.25
            ({"Analis A": 0.40, "Analis B": 0.35, "Analis C": 0.25}, {"rendah": 0.8, "sedang": 0.1, "tinggi": 0.1}, 0.85),
        ]
        # Namun untuk menguji de-anonimisasi per-run, kita beri bobot berdasarkan identitas asli + posisi:
        # model-alpha selalu paling kuat tetapi skornya bervariasi per urutan (0.70, 0.55, 0.52)
        call_counter = 0

        async def fake_jev_varying(kasus_in, gabungan_in, model_sukses):
            nonlocal call_counter
            idx = call_counter
            call_counter += 1
            order = _identify_order(gabungan_in)
            seen_orders.append(order)

            # Petakan skor asli per model pada run ini lalu ubah ke kunci Analis A/B/C
            alpha_scores = [0.70, 0.55, 0.52]
            beta_scores = [0.20, 0.30, 0.28]
            gamma_scores = [0.10, 0.15, 0.20]
            real_map = {
                "model-alpha": alpha_scores[idx],
                "model-beta": beta_scores[idx],
                "model-gamma": gamma_scores[idx],
            }
            anon_scores = {anon: real_map[real] for anon, real in zip(model_sukses, order)}
            _, risk, conf = run_configs[idx]
            return (
                anon_scores,
                risk,
                0.0,
                conf,
                "jev-1.13-free",
                {
                    "mode": "jev",
                    "model": "jev-1.13-free",
                    "keputusan_akhir": f"Run {idx}: {model_sukses[0]} teratas",
                },
            )

        res = await tools.evaluate_council_jury(
            "Audit BGP failover",
            analysts,
            jev_fn=fake_jev_varying,
            use_jev=True,
            redact_before_juri=False,
            rng=random.Random(123),
        )

        # 3 panggilan paralel dengan 3 urutan berbeda
        self.assertEqual(call_counter, 3)
        self.assertEqual(len(set(seen_orders)), 3)
        self.assertEqual(res["juri_runs"], 3)
        self.assertEqual(res["juri_mode"], "jev")
        self.assertEqual(res["juri_dipakai"], "jev-1.13-free")

        # Rata-rata per model setelah de-anonimisasi per run
        self.assertAlmostEqual(res["prob_model"]["model-alpha"], round((0.70 + 0.55 + 0.52) / 3, 4))
        self.assertAlmostEqual(res["prob_model"]["model-beta"], round((0.20 + 0.30 + 0.28) / 3, 4))
        self.assertAlmostEqual(res["prob_model"]["model-gamma"], round((0.10 + 0.15 + 0.20) / 3, 4))
        self.assertAlmostEqual(res["prob_model_spread"], round(0.70 - 0.52, 4))
        self.assertAlmostEqual(res["prob_risiko"]["rendah"], round((0.6 + 0.7 + 0.8) / 3, 4))
        self.assertAlmostEqual(res["confidence"], round((0.80 + 0.90 + 0.85) / 3, 4))
        self.assertNotIn("Analis ", res["keputusan_akhir"])

        # Uji kegagalan parsial: 1 dari 3 gagal -> tetap pakai 2 hasil sukses
        partial_idx = 0

        async def fake_jev_partial(kasus_in, gabungan_in, model_sukses):
            nonlocal partial_idx
            idx = partial_idx
            partial_idx += 1
            if idx == 1:
                raise RuntimeError("SECRET_TRANSIENT_FAILURE")
            order = _identify_order(gabungan_in)
            alpha_val = 0.72 if idx == 0 else 0.58
            real_map = {
                "model-alpha": alpha_val,
                "model-beta": round(1.0 - alpha_val - 0.10, 4),
                "model-gamma": 0.10,
            }
            anon_scores = {anon: real_map[real] for anon, real in zip(model_sukses, order)}
            return (
                anon_scores,
                {"rendah": 0.8, "sedang": 0.15, "tinggi": 0.05},
                0.0,
                0.88,
                "jev-1.13-free",
                {"mode": "jev", "model": "jev-1.13-free"},
            )

        with self.assertLogs("netcore.jury", level="WARNING") as cm:
            res_partial = await tools.evaluate_council_jury(
                "Audit BGP failover",
                analysts,
                jev_fn=fake_jev_partial,
                use_jev=True,
                redact_before_juri=False,
                rng=random.Random(123),
            )
        self.assertEqual(res_partial["juri_runs"], 2)
        self.assertEqual(res_partial["juri_mode"], "jev")
        self.assertAlmostEqual(res_partial["prob_model"]["model-alpha"], round((0.72 + 0.58) / 2, 4))
        self.assertAlmostEqual(res_partial["prob_model_spread"], round(0.72 - 0.58, 4))
        self.assertIn("RuntimeError", "\n".join(cm.output))
        self.assertNotIn("SECRET_TRANSIENT_FAILURE", "\n".join(cm.output))

    def test_model_placements_council_jury_autorouter_and_deepseek_suffix(self):
        analyst_models = [cfg["model"] for cfg in tools.DAFTAR_ANALIS]
        self.assertEqual(
            analyst_models,
            [
                "qwen4-max",
                "glm-5.4",
                "nvidia/nemotron-3-ultra-550b-a55b:free",
                "openai/gpt-oss-120b",
                "kimi-k3.1-pro",
            ],
        )
        self.assertNotIn("particle-ai/particle-1:free", analyst_models)
        self.assertEqual(tools.DAFTAR_ANALIS[4]["label"], "kimi-k3.1-pro (Alibaba)")
        self.assertEqual(tools.DAFTAR_ANALIS[4]["base_url"], tools.ALIBABA_URL)

        # Juri cadangan & suffix -1017
        self.assertEqual(tools.MODEL_JURI_QWEN, "deepseek-v4.1-flash-1017")
        self.assertNotIn("deepseek-v4.1-flash", tools.SINGLE_MODEL_ROUTING)
        self.assertIn("deepseek-v4.1-flash-1017", tools.SINGLE_MODEL_ROUTING)
        for tier_models in tools.TIER_FALLBACKS.values():
            self.assertNotIn("deepseek-v4.1-flash", tier_models)
            self.assertNotIn("particle-ai/particle-1:free", tier_models)
        self.assertIn("deepseek-v4.1-flash-1017", tools.TIER_FALLBACKS["fast"])
        self.assertIn("deepseek-v4.1-flash-1017", tools.TIER_FALLBACKS["reasoning"])
        self.assertEqual(tools.MODEL_TIER_MAP["deepseek-v4.1-flash-1017"], "fast")

        # particle-1 dicabut dari dropdown manual (SINGLE_MODEL_ROUTING), TIER_FALLBACKS, dan auto-router
        self.assertNotIn("particle-ai/particle-1:free", tools.SINGLE_MODEL_ROUTING)
        for prompt in (
            "buatkan script python",
            "x" * 3500,
            "halo dunia",
        ):
            routed, _ = tools.resolve_auto_route("auto", prompt)
            self.assertNotIn("particle-ai/particle-1:free", routed)

        general_route, _ = tools.resolve_auto_route("auto", "halo dunia")
        self.assertEqual(
            general_route,
            [
                "deepseek-v4.1-flash-1017",
                "qwen/qwen3.8-27b",
                "nvidia/nemotron-3.5-lightning-free",
                "qwen4-35b-a3b",
            ],
        )

        coding_route, _ = tools.resolve_auto_route("auto", "buatkan script python")
        self.assertEqual(coding_route, ["qwen4-max", "openai/gpt-oss-120b"])

        # Model Vercel berbayar tersedia di dropdown manual (SINGLE_MODEL_ROUTING), tidak di Council/TIER_FALLBACKS/Auto-Router
        vercel_paid_models = (
            "alibaba/qwen3.7-flash",
            "alibaba/qwen3-coder-30b-a3b",
            "openai/gpt-5.1-codex-mini",
            "mistral/codestral",
            "alibaba/qwen3-coder-next",
        )
        for vm in vercel_paid_models:
            self.assertIn(vm, tools.SINGLE_MODEL_ROUTING)
            self.assertNotIn(vm, analyst_models)
            for tier_models in tools.TIER_FALLBACKS.values():
                self.assertNotIn(vm, tier_models)
            for prompt in ("buatkan script python", "x" * 3500, "halo dunia"):
                routed, _ = tools.resolve_auto_route("auto", prompt)
                self.assertNotIn(vm, routed)



if __name__ == "__main__":
    unittest.main()
