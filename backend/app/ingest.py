"""Parse Intercom conversation exports into Postgres.

STREAMING PARSE: instead of json.loads() reading the whole file into RAM, we use
ijson to walk the top-level array one conversation at a time. Memory stays flat
regardless of file size (a 2 GB export uses the same memory as a 2 MB one), which
is what makes ingestion scale.
"""

from __future__ import annotations

import hashlib
import re
from pathlib import Path

import ijson

from . import db

_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"[ \t]+")


def strip_html(body: str | None) -> str | None:
    if not body:
        return body
    text = _TAG_RE.sub(" ", body)
    text = (
        text.replace("&nbsp;", " ").replace("&amp;", "&").replace("&lt;", "<")
        .replace("&gt;", ">").replace("&#39;", "'").replace("&quot;", '"')
    )
    text = _WS_RE.sub(" ", text)
    return "\n".join(line.strip() for line in text.splitlines()).strip()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def init_db() -> None:
    db.init_db()


def ingest_file(path: str | Path) -> dict:
    """Ingest one export file via streaming parse. Idempotent (upsert by id)."""
    path = Path(path)
    sha = _sha256_file(path)

    with db.connection() as conn, conn.cursor() as cur:
        row = cur.execute("SELECT id, conversations FROM uploads WHERE sha256=%s", (sha,)).fetchone()
        if row:
            return {"filename": path.name, "status": "already_ingested",
                    "upload_id": row[0], "conversations": row[1]}

        cur.execute(
            "INSERT INTO uploads (filename, sha256, conversations) VALUES (%s,%s,0) RETURNING id",
            (path.name, sha),
        )
        upload_id = cur.fetchone()[0]

        count = 0
        with path.open("rb") as fh:
            for conv in ijson.items(fh, "item"):   # ← streams one conversation at a time
                _ingest_conversation(cur, conv, upload_id)
                count += 1
        cur.execute("UPDATE uploads SET conversations=%s WHERE id=%s", (count, upload_id))
        conn.commit()

    return {"filename": path.name, "status": "ingested", "upload_id": upload_id, "conversations": count}


def _ingest_conversation(cur, conv: dict, upload_id: int) -> None:
    cid = str(conv.get("id"))
    stats = conv.get("statistics") or {}
    attrs = conv.get("custom_attributes") or {}
    src = conv.get("source") or {}

    author = src.get("author") or {}
    customer_id = None
    if author and author.get("type") in ("lead", "user", "contact"):
        customer_id = str(author.get("id"))
        cur.execute(
            "INSERT INTO customers (id, name, email) VALUES (%s,%s,%s) "
            "ON CONFLICT (id) DO UPDATE SET name=COALESCE(EXCLUDED.name, customers.name), "
            "email=COALESCE(EXCLUDED.email, customers.email)",
            (customer_id, author.get("name"), author.get("email")),
        )

    rating = conv.get("conversation_rating") or {}
    g = lambda k: stats.get(k) if isinstance(stats, dict) else None
    cur.execute(
        """INSERT INTO conversations (
            id, upload_id, created_at, updated_at, state, priority, title, ai_title,
            language, customer_id, time_to_admin_reply, median_time_to_reply,
            time_to_first_close, time_to_assignment, handling_time, count_reopens,
            count_assignments, count_conversation_parts, first_contact_reply_at,
            first_admin_reply_at, last_close_at, rating, rating_remark, rated_by_agent_id
        ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
        ON CONFLICT (id) DO UPDATE SET
            state=EXCLUDED.state, updated_at=EXCLUDED.updated_at,
            rating=EXCLUDED.rating, rating_remark=EXCLUDED.rating_remark""",
        (
            cid, upload_id, conv.get("created_at"), conv.get("updated_at"),
            conv.get("state"), conv.get("priority"), conv.get("title"),
            attrs.get("AI Title"), attrs.get("Language"), customer_id,
            g("time_to_admin_reply"), g("median_time_to_reply"), g("time_to_first_close"),
            g("time_to_assignment"), g("handling_time"), g("count_reopens"),
            g("count_assignments"), g("count_conversation_parts"), g("first_contact_reply_at"),
            g("first_admin_reply_at"), g("last_close_at"),
            rating.get("rating"), rating.get("remark"),
            str((rating.get("teammate") or {}).get("id")) if rating.get("teammate") else None,
        ),
    )

    parts = (conv.get("conversation_parts") or {}).get("conversation_parts") or []
    agent_counts: dict[str, int] = {}
    seq = 0
    for part in parts:
        if part.get("part_type") not in ("comment", "note"):
            continue
        pa = part.get("author") or {}
        atype = pa.get("type")
        aid = str(pa.get("id")) if pa.get("id") is not None else None
        body = strip_html(part.get("body"))
        if atype in ("admin", "bot") and aid:
            cur.execute(
                "INSERT INTO agents (id, name, type) VALUES (%s,%s,%s) "
                "ON CONFLICT (id) DO UPDATE SET name=COALESCE(EXCLUDED.name, agents.name)",
                (aid, pa.get("name"), atype),
            )
            if atype == "admin":
                agent_counts[aid] = agent_counts.get(aid, 0) + 1
        cur.execute(
            """INSERT INTO messages (id, conversation_id, part_type, author_type, author_id,
                author_name, body, created_at, seq)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (id) DO NOTHING""",
            (str(part.get("id")), cid, part.get("part_type"), atype, aid,
             pa.get("name"), body, part.get("created_at"), seq),
        )
        seq += 1

    for aid, n in agent_counts.items():
        cur.execute(
            "INSERT INTO conversation_agents (conversation_id, agent_id, msg_count) "
            "VALUES (%s,%s,%s) ON CONFLICT (conversation_id, agent_id) "
            "DO UPDATE SET msg_count=EXCLUDED.msg_count",
            (cid, aid, n),
        )


_RESET_TABLES = [
    "conversation_vectors", "extracted_entities", "conversation_enrichment",
    "conversation_agents", "messages", "conversations", "customers", "agents", "uploads",
]


def clear_all() -> dict:
    db.init_db()
    removed = {}
    with db.connection() as conn, conn.cursor() as cur:
        for t in _RESET_TABLES:
            removed[t] = cur.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        # TRUNCATE ... CASCADE is fast and resets identity sequences.
        cur.execute(f"TRUNCATE {', '.join(_RESET_TABLES)} RESTART IDENTITY CASCADE")
        conn.commit()
    return removed


if __name__ == "__main__":
    import sys
    init_db()
    for t in sys.argv[1:] or [str(p) for p in Path(".").glob("*.json")]:
        print(ingest_file(t))
