"""Runtime config for the scalable stack (Postgres + pgvector + Celery/Redis).

All LLM access is OpenAI-compatible, so the same code path serves Ollama
(local / via ngrok) and any cloud provider — only env changes. The chat and
embedding models may live on different providers.
"""

import os

# ── Storage ─────────────────────────────────────────────────────────
DATABASE_URL = os.getenv(
    "DATABASE_URL", "postgresql://aragon:aragon@localhost:5432/aragon"
)
REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

# ── Chat / enrichment provider ──────────────────────────────────────
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "http://localhost:11434/v1")
LLM_API_KEY = os.getenv("LLM_API_KEY", "ollama")

# Enrichment model (structured JSON extraction). A comma-separated list defines
# the AUTOMATIC FAILOVER CHAIN: on a 429/rate-limit, we transparently fall back
# to the next model. This is how we survive free-tier limits with no paid plan.
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b-instruct")
LLM_MODEL_FALLBACKS = [
    m.strip() for m in os.getenv("LLM_MODEL_FALLBACKS", "").split(",") if m.strip()
]

# Chatbot model (freeform prose) + its own failover chain.
CHAT_MODEL = os.getenv("CHAT_MODEL", LLM_MODEL)
CHAT_MODEL_FALLBACKS = [
    m.strip() for m in os.getenv("CHAT_MODEL_FALLBACKS", "").split(",") if m.strip()
]

# ── Embedding provider (defaults to the chat provider unless overridden) ──
EMBED_BASE_URL = os.getenv("EMBED_BASE_URL", LLM_BASE_URL)
EMBED_API_KEY = os.getenv("EMBED_API_KEY", LLM_API_KEY)
EMBED_MODEL = os.getenv("EMBED_MODEL", "nomic-embed-text")
EMBED_DIM = int(os.getenv("EMBED_DIM", "768"))  # nomic-embed-text = 768

# ── Job + rate-limit tuning ─────────────────────────────────────────
ENRICH_CONCURRENCY = int(os.getenv("ENRICH_CONCURRENCY", "6"))
# Token-aware rate limiting for the chat/enrichment provider (Groq free tier).
# Set RATE_LIMIT_RPM=0 to disable (e.g. local Ollama — no limits).
RATE_LIMIT_RPM = int(os.getenv("RATE_LIMIT_RPM", "28"))
RATE_LIMIT_TPM = int(os.getenv("RATE_LIMIT_TPM", "28000"))
