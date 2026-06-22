"""OpenAI-compatible LLM client with AUTOMATIC MODEL FAILOVER.

Free tiers rate-limit per model (RPM/TPM/TPD). With no paid endpoint, the trick
is to keep a *chain* of models: when the active one returns 429, we transparently
advance to the next model and remember that choice (so we don't keep hammering a
model whose daily budget is drained). A token-aware limiter paces requests to
stay under per-minute ceilings in the first place.

Configure chains via env, e.g.:
  LLM_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
  LLM_MODEL_FALLBACKS=openai/gpt-oss-120b,llama-3.1-8b-instant
  CHAT_MODEL=openai/gpt-oss-120b
  CHAT_MODEL_FALLBACKS=llama-3.3-70b-versatile,llama-3.1-8b-instant
"""

from __future__ import annotations

import json
import re
import threading
import time

from openai import OpenAI, RateLimitError

from . import config
from .rate_limit import RateLimiter

_client: OpenAI | None = None
_embed_client: OpenAI | None = None
_limiter = RateLimiter(config.RATE_LIMIT_RPM, config.RATE_LIMIT_TPM)

ENRICH_CHAIN = [config.LLM_MODEL] + config.LLM_MODEL_FALLBACKS
CHAT_CHAIN = [config.CHAT_MODEL] + config.CHAT_MODEL_FALLBACKS

# Per-model cooldown: when a model 429s, skip it until it likely has headroom
# again (honoring the provider's "try again in Ns" hint). This self-heals — a
# model that recovers gets used again — instead of permanently pinning to the
# weakest model in the chain.
_cooldown: dict[str, float] = {}
_cooldown_lock = threading.Lock()
_RETRY_RE = re.compile(r"try again in ([\d.]+)s")


def _retry_after(err: Exception, default: float = 20.0) -> float:
    m = _RETRY_RE.search(str(err))
    return min(float(m.group(1)) + 1, 60.0) if m else default


def client() -> OpenAI:
    global _client
    if _client is None:
        _client = OpenAI(base_url=config.LLM_BASE_URL, api_key=config.LLM_API_KEY,
                         default_headers={"ngrok-skip-browser-warning": "true"},
                         timeout=120.0, max_retries=2)
    return _client


def embed_client() -> OpenAI:
    global _embed_client
    if _embed_client is None:
        _embed_client = OpenAI(base_url=config.EMBED_BASE_URL, api_key=config.EMBED_API_KEY,
                               default_headers={"ngrok-skip-browser-warning": "true"},
                               timeout=120.0, max_retries=2)
    return _embed_client


def _est_tokens(*texts: str) -> int:
    return sum(len(t) for t in texts) // 4 + 256


def _complete(chain_key: str, chain: list[str], messages: list[dict],
              *, response_format=None, temperature: float = 0.2, passes: int = 4) -> str:
    """Run a completion across the failover chain, skipping models on cooldown.

    Makes several passes: each pass tries every model not currently cooling down.
    A 429 puts that model on cooldown (per the provider's hint) and we move on.
    If every model is cooling down, we wait for the soonest to free up. This
    rides out per-minute (TPM) limits and routes around daily-drained models.
    """
    est = _est_tokens(*(m["content"] for m in messages))
    last_err: Exception | None = None
    for _ in range(passes):
        now = time.time()
        with _cooldown_lock:
            ready = [m for m in chain if _cooldown.get(m, 0) <= now]
            soonest = min((_cooldown[m] for m in chain if _cooldown.get(m, 0) > now), default=None)
        if not ready:
            time.sleep(max(0.5, min((soonest or now + 1) - now, 30)))
            continue
        for model in ready:
            try:
                _limiter.acquire(est)
                kw = {"model": model, "messages": messages, "temperature": temperature}
                if response_format:
                    kw["response_format"] = response_format
                resp = client().chat.completions.create(**kw)
                return resp.choices[0].message.content or ""
            except RateLimitError as e:
                last_err = e
                with _cooldown_lock:
                    _cooldown[model] = time.time() + _retry_after(e)
                print(f"[llm] {chain_key}: 429 on '{model}', cooling down ~{_retry_after(e):.0f}s")
                continue
            except Exception as e:  # noqa: BLE001
                last_err = e
                continue
    raise RuntimeError(f"all models in {chain_key} chain unavailable: {last_err}")


def chat_json(system: str, user: str, *, temperature: float = 0.0, retries: int = 1) -> dict:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    last_err: Exception | None = None
    for _ in range(retries + 1):
        try:
            content = _complete("enrich", ENRICH_CHAIN, messages,
                                response_format={"type": "json_object"}, temperature=temperature)
            return json.loads(content or "{}")
        except json.JSONDecodeError as e:
            last_err = e
    raise RuntimeError(f"chat_json failed: {last_err}")


def chat_text(system: str, user: str, *, temperature: float = 0.2) -> str:
    messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
    return _complete("chat", CHAT_CHAIN, messages, temperature=temperature)


def embed(texts: list[str]) -> list[list[float]]:
    resp = embed_client().embeddings.create(model=config.EMBED_MODEL, input=texts)
    return [d.embedding for d in resp.data]


def ping() -> dict:
    try:
        models = [m.id for m in client().models.list().data]
        return {"reachable": True, "base_url": config.LLM_BASE_URL,
                "enrich_chain": ENRICH_CHAIN, "chat_chain": CHAT_CHAIN,
                "embed_model": config.EMBED_MODEL}
    except Exception as e:  # noqa: BLE001
        return {"reachable": False, "base_url": config.LLM_BASE_URL, "error": str(e)}
