"""Module 2 aggregations — org & product insights (Postgres edition)."""

from __future__ import annotations

from psycopg.rows import dict_row

from . import db


def _rows(sql: str, params: tuple = ()):
    with db.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _f(x, nd=2):
    return round(float(x), nd) if x is not None else None


def coverage() -> dict:
    total = _rows("SELECT COUNT(*) n FROM conversations")[0]["n"]
    enriched = _rows("SELECT COUNT(*) n FROM conversation_enrichment")[0]["n"]
    return {"total": total, "enriched": enriched, "pct": round(100 * enriched / total) if total else 0}


def issue_breakdown() -> list[dict]:
    rows = _rows(
        """SELECT e.issue_category cat, COUNT(*) n,
                  AVG(c.time_to_first_close) avg_resolution,
                  AVG(COALESCE(c.rating, e.inferred_csat)) avg_csat
           FROM conversation_enrichment e
           JOIN conversations c ON c.id = e.conversation_id
           WHERE e.issue_category IS NOT NULL
           GROUP BY e.issue_category ORDER BY n DESC""")
    return [{"category": r["cat"], "count": r["n"],
             "avg_resolution_sec": round(float(r["avg_resolution"])) if r["avg_resolution"] else None,
             "avg_csat": _f(r["avg_csat"])} for r in rows]


def top_entities(kind: str, limit: int = 12) -> list[dict]:
    rows = _rows(
        """SELECT LOWER(TRIM(value)) v, COUNT(*) n, AVG(quantity) avg_qty
           FROM extracted_entities WHERE kind=%s AND value IS NOT NULL AND value <> ''
           GROUP BY v ORDER BY n DESC LIMIT %s""", (kind, limit))
    return [{"value": r["v"], "count": r["n"], "avg_quantity": _f(r["avg_qty"])} for r in rows]


def sentiment_breakdown() -> dict:
    rows = _rows("SELECT sentiment, COUNT(*) n FROM conversation_enrichment WHERE sentiment IS NOT NULL GROUP BY sentiment")
    return {r["sentiment"]: r["n"] for r in rows}


def resolution_breakdown() -> dict:
    rows = _rows("SELECT resolution_status s, COUNT(*) n FROM conversation_enrichment WHERE resolution_status IS NOT NULL GROUP BY s")
    return {r["s"]: r["n"] for r in rows}


def satisfaction_blended() -> dict:
    real = _rows("SELECT AVG(rating) a, COUNT(*) n FROM conversations WHERE rating IS NOT NULL")[0]
    inferred = _rows(
        """SELECT AVG(e.inferred_csat) a, COUNT(*) n
           FROM conversation_enrichment e JOIN conversations c ON c.id=e.conversation_id
           WHERE c.rating IS NULL AND e.inferred_csat IS NOT NULL""")[0]
    return {"real": {"avg": _f(real["a"]), "count": real["n"]},
            "inferred": {"avg": _f(inferred["a"]), "count": inferred["n"]}}


def feature_requests(limit: int = 20) -> list[dict]:
    rows = _rows(
        """SELECT value, context, conversation_id FROM extracted_entities
           WHERE kind='request' AND value IS NOT NULL AND value <> ''
           ORDER BY id DESC LIMIT %s""", (limit,))
    return [{"request": r["value"], "context": r["context"], "conversation_id": r["conversation_id"]} for r in rows]


def agent_quality() -> list[dict]:
    rows = _rows(
        """SELECT a.name,
                  AVG(e.solution_quality) avg_quality,
                  AVG(CASE WHEN e.resolution_status='resolved' THEN 1.0 ELSE 0.0 END) resolved_rate,
                  COUNT(*) n
           FROM conversation_enrichment e
           JOIN conversation_agents ca ON ca.conversation_id = e.conversation_id
           JOIN agents a ON a.id = ca.agent_id
           WHERE a.type='admin'
           GROUP BY a.id, a.name ORDER BY avg_quality DESC NULLS LAST""")
    return [{"name": r["name"], "conversations": r["n"],
             "avg_solution_quality": _f(r["avg_quality"]),
             "resolved_rate": _f(r["resolved_rate"], 3)} for r in rows]


def unhappy_customers(limit: int = 15) -> list[dict]:
    rows = _rows(
        """SELECT cu.name, cu.email, c.id conv_id, c.ai_title,
                  COALESCE(c.rating, e.inferred_csat) csat, e.sentiment, e.summary
           FROM conversation_enrichment e
           JOIN conversations c ON c.id = e.conversation_id
           LEFT JOIN customers cu ON cu.id = c.customer_id
           WHERE COALESCE(c.rating, e.inferred_csat) <= 2 OR e.sentiment='negative'
           ORDER BY csat ASC NULLS LAST LIMIT %s""", (limit,))
    return [{"name": r["name"] or "Unknown", "email": r["email"], "conversation_id": r["conv_id"],
             "topic": r["ai_title"], "csat": r["csat"], "sentiment": r["sentiment"],
             "summary": r["summary"]} for r in rows]


def overview() -> dict:
    return {
        "coverage": coverage(),
        "issues": issue_breakdown(),
        "products": top_entities("product"),
        "features": top_entities("feature"),
        "prices": top_entities("price"),
        "quantities": top_entities("quantity"),
        "sentiment": sentiment_breakdown(),
        "resolution": resolution_breakdown(),
        "satisfaction": satisfaction_blended(),
        "agent_quality": agent_quality(),
    }
