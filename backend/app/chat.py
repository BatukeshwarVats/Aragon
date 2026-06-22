"""RAG chatbot (Module 3) — Postgres + pgvector.

Hybrid grounding: every answer gets BOTH a compact exact statistics context (so
counts are correct) AND the top-k most relevant conversations from pgvector
search (so qualitative answers are grounded). Degrades gracefully if the
embedding endpoint is briefly unavailable — answers from stats only.
"""

from __future__ import annotations

from . import analytics, insights, vectorstore
from .llm import chat_text


def _stats_context() -> str:
    ov = analytics.overview()
    agents = analytics.agent_leaderboard()
    try:
        ins = insights.overview()
    except Exception:  # noqa: BLE001
        ins = {}
    lines = [
        "=== DATASET STATISTICS (exact) ===",
        f"Total conversations: {ov['total_conversations']} "
        f"({ov['closed']} closed, {ov['open']} open, {ov['snoozed']} snoozed)",
        f"Customers: {ov['customers']}",
        f"Avg first reply: {ov['avg_first_reply_sec']}s; Avg CSAT (real): {ov['avg_csat']} "
        f"from {ov['rated_count']} ratings",
    ]
    for a in agents:
        lines.append(f"Agent {a['name']}: {a['conversations']} conversations, "
                     f"median first reply {a['median_first_reply_sec']}s, CSAT {a['avg_csat']}")
    if ins.get("issues"):
        lines.append("Top issue categories: " + ", ".join(f"{i['category']} ({i['count']})" for i in ins["issues"][:8]))
    if ins.get("products"):
        lines.append("Products mentioned: " + ", ".join(f"{p['value']} ({p['count']})" for p in ins["products"][:8]))
    if ins.get("sentiment"):
        lines.append("Sentiment: " + ", ".join(f"{k}={v}" for k, v in ins["sentiment"].items()))
    return "\n".join(lines)


SYSTEM = (
    "You are an analyst assistant for Aragon.ai's customer-support data. Answer "
    "the user's question using ONLY the provided statistics and retrieved "
    "conversations. Give exact numbers from the statistics block when relevant. "
    "When you use a specific conversation, cite it as [conversation <id>]. If the "
    "context doesn't contain the answer, say so plainly. Be concise."
)


def ask(question: str, k: int = 6) -> dict:
    retrieval_available = True
    try:
        hits = vectorstore.search(question, k=k)
    except Exception:  # noqa: BLE001
        hits = []
        retrieval_available = False

    retrieved = "\n\n".join(f"[conversation {h['conversation_id']}]\n{h['document']}" for h in hits)
    note = "" if retrieval_available else (
        "\n(NOTE: semantic retrieval is unavailable right now — answer from the "
        "statistics above only, and say you couldn't pull specific example conversations.)")
    user = (f"{_stats_context()}\n\n=== RETRIEVED CONVERSATIONS ===\n{retrieved or '(none)'}{note}\n\n"
            f"=== QUESTION ===\n{question}")
    answer = chat_text(SYSTEM, user, temperature=0.2)
    sources = [{
        "conversation_id": h["conversation_id"], "score": round(h["score"], 3),
        "preview": (h["document"].split("Summary:", 1)[-1] if "Summary:" in h["document"]
                    else h["document"])[:160].strip(),
    } for h in hits]
    return {"answer": answer, "sources": sources, "retrieval_available": retrieval_available}
