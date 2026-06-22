"""Deterministic analytics (Module 1) — Postgres edition.

Exact metrics from the Intercom `statistics` block + real ratings, no LLM.
Medians/percentiles use Postgres `percentile_cont`, which scales far better than
pulling columns into Python. AVG() returns Decimal in psycopg, so numeric results
are cast to float for clean JSON.
"""

from __future__ import annotations

from psycopg.rows import dict_row

from . import db


def _rows(sql: str, params: tuple = ()):
    with db.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        return cur.execute(sql, params).fetchall()


def _f(x, nd=None):
    if x is None:
        return None
    return round(float(x), nd) if nd is not None else round(float(x))


def overview() -> dict:
    r = _rows(
        """SELECT COUNT(*) total,
                  COUNT(*) FILTER (WHERE state='open')    AS open,
                  COUNT(*) FILTER (WHERE state='closed')  AS closed,
                  COUNT(*) FILTER (WHERE state='snoozed') AS snoozed,
                  AVG(time_to_admin_reply)  avg_first_reply,
                  AVG(median_time_to_reply) avg_median_reply,
                  AVG(time_to_first_close)  avg_resolution,
                  AVG(count_reopens)        avg_reopens,
                  MIN(created_at) first_ts, MAX(created_at) last_ts
           FROM conversations""")[0]
    rated = _rows("SELECT COUNT(*) n, AVG(rating) avg_rating FROM conversations WHERE rating IS NOT NULL")[0]
    cust = _rows("SELECT COUNT(*) n FROM customers")[0]
    return {
        "total_conversations": r["total"],
        "open": r["open"], "closed": r["closed"], "snoozed": r["snoozed"],
        "avg_first_reply_sec": _f(r["avg_first_reply"]),
        "avg_median_reply_sec": _f(r["avg_median_reply"]),
        "avg_resolution_sec": _f(r["avg_resolution"]),
        "avg_reopens": _f(r["avg_reopens"], 2),
        "rated_count": rated["n"],
        "avg_csat": _f(rated["avg_rating"], 2),
        "customers": cust["n"],
        "date_range": [r["first_ts"], r["last_ts"]],
    }


def agent_leaderboard() -> list[dict]:
    rows = _rows(
        """SELECT a.id, a.name, COUNT(*) conversations,
                  percentile_cont(0.5) WITHIN GROUP (ORDER BY c.time_to_admin_reply) median_first_reply,
                  percentile_cont(0.9) WITHIN GROUP (ORDER BY c.time_to_admin_reply) p90_first_reply,
                  percentile_cont(0.5) WITHIN GROUP (ORDER BY c.time_to_first_close) median_resolution,
                  AVG(CASE WHEN c.count_reopens > 0 THEN 1.0 ELSE 0.0 END) reopen_rate,
                  COUNT(c.rating) rated_count, AVG(c.rating) avg_csat
           FROM agents a
           JOIN conversation_agents ca ON ca.agent_id = a.id
           JOIN conversations c ON c.id = ca.conversation_id
           WHERE a.type='admin'
           GROUP BY a.id, a.name ORDER BY conversations DESC""")
    return [{
        "agent_id": r["id"], "name": r["name"], "conversations": r["conversations"],
        "median_first_reply_sec": _f(r["median_first_reply"]),
        "p90_first_reply_sec": _f(r["p90_first_reply"]),
        "median_resolution_sec": _f(r["median_resolution"]),
        "reopen_rate": _f(r["reopen_rate"], 3),
        "rated_count": r["rated_count"], "avg_csat": _f(r["avg_csat"], 2),
    } for r in rows]


def reply_time_distribution() -> dict:
    r = _rows(
        """SELECT
            COUNT(*) FILTER (WHERE time_to_admin_reply < 300)                                 b1,
            COUNT(*) FILTER (WHERE time_to_admin_reply >= 300  AND time_to_admin_reply < 900)  b2,
            COUNT(*) FILTER (WHERE time_to_admin_reply >= 900  AND time_to_admin_reply < 3600) b3,
            COUNT(*) FILTER (WHERE time_to_admin_reply >= 3600 AND time_to_admin_reply < 14400) b4,
            COUNT(*) FILTER (WHERE time_to_admin_reply >= 14400)                               b5,
            percentile_cont(0.5) WITHIN GROUP (ORDER BY time_to_admin_reply) p50,
            percentile_cont(0.9) WITHIN GROUP (ORDER BY time_to_admin_reply) p90
           FROM conversations WHERE time_to_admin_reply IS NOT NULL""")[0]
    return {
        "buckets": {"<5m": r["b1"], "5-15m": r["b2"], "15-60m": r["b3"], "1-4h": r["b4"], ">4h": r["b5"]},
        "p50_sec": _f(r["p50"]), "p90_sec": _f(r["p90"]),
    }


def volume_by_day() -> list[dict]:
    rows = _rows(
        """SELECT to_char(to_timestamp(created_at), 'YYYY-MM-DD') d, COUNT(*) n
           FROM conversations WHERE created_at IS NOT NULL GROUP BY d ORDER BY d""")
    return [{"date": r["d"], "count": r["n"]} for r in rows]


def csat_distribution() -> dict:
    rows = _rows("SELECT rating, COUNT(*) n FROM conversations WHERE rating IS NOT NULL GROUP BY rating")
    return {str(r["rating"]): r["n"] for r in rows}
