"""Enrichment core (Module 2). One LLM call per conversation → sentiment,
inferred CSAT, resolution, solution quality, issue category, summary + entities.

Concurrency/durability is handled by Celery (see tasks.py); this module just
holds the per-conversation logic, which is idempotent and cached by transcript
hash so re-runs only touch changed conversations.
"""

from __future__ import annotations

import hashlib

from . import db
from .llm import chat_json
from . import config

ISSUE_CATEGORIES = [
    "Refund", "Subscription/Cancellation", "Photo Quality", "Credits",
    "Payment/Billing Error", "Editing/Feature Request", "Account/Login",
    "Delivery/Turnaround", "Other",
]
ENTITY_KINDS = ["product", "feature", "price", "quantity", "request"]

SYSTEM = (
    "You analyze customer-support conversations for Aragon.ai (an AI headshot "
    "product). Read the transcript and return STRICT JSON only. Be concise and "
    "factual; do not invent details that are not in the transcript."
)

PROMPT_TEMPLATE = """Analyze this support conversation and return JSON with EXACTLY these keys:

{{
  "sentiment": "positive" | "neutral" | "negative",
  "inferred_csat": <integer 1-5, your best estimate of how satisfied the customer ended up>,
  "resolution_status": "resolved" | "unresolved" | "escalated",
  "solution_quality": <integer 1-5, how good/complete the agent's solution was>,
  "quality_reason": "<one short sentence justifying solution_quality>",
  "issue_category": one of {categories},
  "summary": "<one sentence summary of the conversation>",
  "entities": [
     {{"kind": "product"|"feature"|"price"|"quantity"|"request",
       "value": "<short canonical name>", "quantity": <number or null>,
       "context": "<short quote or paraphrase>"}}
  ]
}}

Rules:
- entities: products/plans, prices (kind 'price', amount in quantity), credit/photo
  quantities (kind 'quantity'), explicit feature requests (kind 'request'). [] if none. Max 8.
- Use ONLY the allowed issue_category values.

TRANSCRIPT:
{transcript}
"""


def _transcript(cur, cid: str, limit_chars: int = 3500) -> str:
    cur.execute(
        """SELECT author_type, author_name, body FROM messages
           WHERE conversation_id=%s AND part_type='comment'
             AND author_type IN ('user','admin') AND body IS NOT NULL AND body <> ''
           ORDER BY seq""", (cid,))
    lines = [f"{'Customer' if a=='user' else f'Agent ({n})'}: {b}" for a, n, b in cur.fetchall()]
    return "\n".join(lines)[:limit_chars]


def _norm_sent(v):
    return v if v in ("positive", "neutral", "negative") else "neutral"


def _clamp(v):
    try:
        return max(1, min(5, int(round(float(v)))))
    except (TypeError, ValueError):
        return None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _clean(v):
    return None if v is None else str(v).strip()[:300]


def pending_ids() -> list[str]:
    """Conversations with a transcript but no enrichment row yet."""
    with db.connection() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT DISTINCT m.conversation_id
               FROM messages m
               LEFT JOIN conversation_enrichment e ON e.conversation_id = m.conversation_id
               WHERE m.part_type='comment' AND m.author_type IN ('user','admin')
                 AND m.body IS NOT NULL AND m.body <> '' AND e.conversation_id IS NULL""")
        return [r[0] for r in cur.fetchall()]


def enrich_one(cid: str) -> str:
    """Enrich a single conversation. Raises on LLM failure so Celery can retry."""
    with db.connection() as conn, conn.cursor() as cur:
        transcript = _transcript(cur, cid)
        if not transcript.strip():
            return "skipped_empty"
        h = hashlib.sha256(transcript.encode()).hexdigest()
        cur.execute("SELECT transcript_hash FROM conversation_enrichment WHERE conversation_id=%s", (cid,))
        ex = cur.fetchone()
        if ex and ex[0] == h:
            return "cached"

        data = chat_json(SYSTEM, PROMPT_TEMPLATE.format(categories=ISSUE_CATEGORIES, transcript=transcript))
        cat = data.get("issue_category")
        if cat not in ISSUE_CATEGORIES:
            cat = "Other"

        cur.execute(
            """INSERT INTO conversation_enrichment
               (conversation_id, transcript_hash, sentiment, inferred_csat, resolution_status,
                solution_quality, quality_reason, issue_category, summary, model)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
               ON CONFLICT (conversation_id) DO UPDATE SET
                 transcript_hash=EXCLUDED.transcript_hash, sentiment=EXCLUDED.sentiment,
                 inferred_csat=EXCLUDED.inferred_csat, resolution_status=EXCLUDED.resolution_status,
                 solution_quality=EXCLUDED.solution_quality, quality_reason=EXCLUDED.quality_reason,
                 issue_category=EXCLUDED.issue_category, summary=EXCLUDED.summary,
                 model=EXCLUDED.model, enriched_at=now()""",
            (cid, h, _norm_sent(data.get("sentiment")), _clamp(data.get("inferred_csat")),
             data.get("resolution_status"), _clamp(data.get("solution_quality")),
             data.get("quality_reason"), cat, data.get("summary"), config.LLM_MODEL))

        cur.execute("DELETE FROM extracted_entities WHERE conversation_id=%s", (cid,))
        for ent in (data.get("entities") or [])[:8]:
            if ent.get("kind") not in ENTITY_KINDS:
                continue
            cur.execute(
                "INSERT INTO extracted_entities (conversation_id, kind, value, quantity, context) "
                "VALUES (%s,%s,%s,%s,%s)",
                (cid, ent.get("kind"), _clean(ent.get("value")), _num(ent.get("quantity")), _clean(ent.get("context"))))
        conn.commit()
        return "enriched"
