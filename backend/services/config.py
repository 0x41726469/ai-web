"""Konfigurasi provider, model analis, juri, dan routing single-model."""

import os
from dotenv import load_dotenv
from system_one_adapter.providers.openai import AsyncOpenAIProvider

load_dotenv()

MOCK_MODE = os.getenv("MOCK_MODE", "True").strip().lower() in {"1", "true", "yes", "on"}
ADMIN_KEY = os.getenv("ADMIN_KEY", "").strip()
ADMIN_EMAILS: frozenset[str] = frozenset(
    email.strip().lower()
    for email in os.getenv("ADMIN_EMAILS", "").split(",")
    if email.strip()
)
ADMIN_ONLY_MODELS: frozenset[str] = frozenset(
    {
        "alibaba/qwen3.7-flash",
        "alibaba/qwen3-coder-30b-a3b",
        "openai/gpt-5.1-codex-mini",
        "mistral/codestral",
        "alibaba/qwen3-coder-next",
    }
)
REDACT_BEFORE_JURI = os.getenv("REDACT_BEFORE_JURI", "True").strip().lower() in {
    "1",
    "true",
    "yes",
    "on",
}
SENSITIVE_KEYWORDS_EXTRA: list[str] = [
    kw.strip()
    for kw in os.getenv("SENSITIVE_KEYWORDS_EXTRA", "").split(",")
    if kw.strip()
]
ANALYST_TIMEOUT_SECONDS = max(
    1.0, float(os.getenv("ANALYST_TIMEOUT_SECONDS", "75"))
)
ANALYST_DEEP_TIMEOUT_SECONDS = max(
    ANALYST_TIMEOUT_SECONDS,
    float(os.getenv("ANALYST_DEEP_TIMEOUT_SECONDS", "150")),
)

# --- KONFIGURASI ENDPOINT & API KEY ---
ALIBABA_URL = "https://llm-18uya18w2pnfy908.ap-southeast-1.maas.aliyuncs.com/compatible-mode/v1"
ALIBABA_KEY = os.getenv("DASHSCOPE_API_KEY", "")

GROQ_URL = "https://api.groq.com/openai/v1"
GROQ_KEY = os.getenv("GROQ_API_KEY", "")

OPENROUTER_URL = "https://openrouter.ai/api/v1"
OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")

VERCEL_SYSTEMONE_URL = "https://ai-gateway.vercel.sh/typesafe/v1/systemone"
VERCEL_OPENAI_URL = "https://ai-gateway.vercel.sh/v1"
VERCEL_KEY = os.getenv("AI_GATEWAY_API_KEY", "")

OPENCODE_ZEN_SYSTEMONE_URL = "https://opencode.ai/zen/v1/systemone"
OPENCODE_ZEN_KEY = os.getenv("OPENCODE_ZEN_API_KEY", "")

GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
NVIDIA_KEY = os.getenv("NVIDIA_API_KEY", "")

# --- 5 MODEL ANALIS LINTAS-VENDOR (NETCORE ENGINE) ---
DAFTAR_ANALIS = [
    {
        "label": "qwen4-max (Alibaba)",
        "model": "qwen4-max",
        "base_url": ALIBABA_URL,
        "api_key": ALIBABA_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "glm-5.4 (Alibaba)",
        "model": "glm-5.4",
        "base_url": ALIBABA_URL,
        "api_key": ALIBABA_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "nemotron-3-ultra-550b (OpenRouter)",
        "model": "nvidia/nemotron-3-ultra-550b-a55b:free",
        "base_url": OPENROUTER_URL,
        "api_key": OPENROUTER_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "gpt-oss-120b (Groq)",
        "model": "openai/gpt-oss-120b",
        "base_url": GROQ_URL,
        "api_key": GROQ_KEY,
        "delay_awal": 0.0,
    },
    {
        "label": "kimi-k3.1-pro (Alibaba)",
        "model": "kimi-k3.1-pro",
        "base_url": ALIBABA_URL,
        "api_key": ALIBABA_KEY,
        "delay_awal": 0.0,
    },
]

# --- KONFIGURASI JURI & KETUA SIDANG ---
MODEL_JURI_JEV = "jev-1.13-free"
MODEL_JURI_PPLX = "perplexity/pplx-decider-flash-v1.3"
MODEL_JURI_CADANGAN = "perplexity/pplx-decider-v1.3"
MODEL_JURI_QWEN = "deepseek-v4.1-flash-1017"
MODEL_SINTESIS = "deepseek-v4.1-flash-1017"

ANALYST_SYSTEM_PROMPT = (
    "Kamu adalah engineer & analis tajam. Berikan analisis akar masalah, "
    "langkah solusi konkret, dan potensi risikonya secara padat (maksimal 3 poin utama)."
)
ANALYST_DEEP_SYSTEM_PROMPT = (
    "Kamu adalah engineer & analis tajam. Berikan analisis akar masalah mendalam, "
    "langkah solusi konkret, trade-off teknis, dan potensi risikonya secara terstruktur, padat, dan praktis."
)
SYNTHESIS_SYSTEM_PROMPT = (
    "Kamu adalah Ketua Sidang. Gabungkan poin terbaik dari pendapat para model lintas-vendor "
    "di bawah ini menjadi satu jawaban final yang terstruktur, praktis, dan langsung bisa dieksekusi."
)
SYNTHESIS_DEEP_SYSTEM_PROMPT = (
    "Kamu adalah Ketua Sidang. Lakukan penalaran mendalam atas seluruh argumen analis, "
    "timbang trade-off & risikonya, lalu gabungkan menjadi satu jawaban final yang terstruktur, "
    "praktis, dan langsung bisa dieksekusi."
)

# --- SINGLE-MODEL ROUTING & TIERS ---
SINGLE_MODEL_ROUTING = {
    "qwen/qwen3.8-27b": ("Qwen 3.8 27B", "Groq", GROQ_URL, GROQ_KEY),
    "nvidia/nemotron-3.5-lightning-free": ("Nemotron 3.5 Lightning", "Vercel", VERCEL_OPENAI_URL, VERCEL_KEY),
    "openai/gpt-oss-120b": ("GPT-OSS 120B", "Groq", GROQ_URL, GROQ_KEY),
    "qwen4-35b-a3b": ("Qwen 4 35B-A3B", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "nvidia/nemotron-3-ultra-550b-a55b:free": ("Nemotron 3 Ultra 550B", "OpenRouter", OPENROUTER_URL, OPENROUTER_KEY),
    "qwen4-max": ("Qwen 4 Max", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "glm-5.4": ("GLM-5.4", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "kimi-k3.1-pro": ("Kimi K3.1 Pro", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "qwen3.8-omni-flash": ("Qwen 3.8 Omni Flash", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "nvidia/nemotron-3.5-super-vl:free": ("Nemotron 3.5 Super VL", "OpenRouter", OPENROUTER_URL, OPENROUTER_KEY),
    "deepseek-v4.1-flash-1017": ("DeepSeek V4.1 Flash", "Alibaba", ALIBABA_URL, ALIBABA_KEY),
    "alibaba/qwen3.7-flash": ("Qwen 3.7 Flash", "Vercel", VERCEL_OPENAI_URL, VERCEL_KEY),
    "alibaba/qwen3-coder-30b-a3b": ("Qwen 3 Coder 30B", "Vercel", VERCEL_OPENAI_URL, VERCEL_KEY),
    "openai/gpt-5.1-codex-mini": ("GPT-5.1 Codex Mini", "Vercel", VERCEL_OPENAI_URL, VERCEL_KEY),
    "mistral/codestral": ("Codestral", "Vercel", VERCEL_OPENAI_URL, VERCEL_KEY),
    "alibaba/qwen3-coder-next": ("Qwen 3 Coder Next", "Vercel", VERCEL_OPENAI_URL, VERCEL_KEY),
}

TIER_FALLBACKS: dict[str, list[str]] = {
    "fast": [
        "deepseek-v4.1-flash-1017",
        "qwen/qwen3.8-27b",
        "nvidia/nemotron-3.5-lightning-free",
        "openai/gpt-oss-120b",
        "qwen4-35b-a3b",
    ],
    "reasoning": [
        "qwen4-max",
        "glm-5.4",
        "kimi-k3.1-pro",
        "nvidia/nemotron-3-ultra-550b-a55b:free",
        "deepseek-v4.1-flash-1017",
    ],
    "vision": [
        "qwen3.8-omni-flash",
        "nvidia/nemotron-3.5-super-vl:free",
    ],
}

MODEL_TIER_MAP: dict[str, str] = {
    model_id: tier
    for tier, models in reversed(list(TIER_FALLBACKS.items()))
    for model_id in models
}


def buat_provider_typesafe(nama_model: str, base_url: str, api_key: str) -> AsyncOpenAIProvider:
    return AsyncOpenAIProvider(
        nama_model,
        api_key=api_key,
        base_url=base_url,
        api="chat_completions",
    )
