"""RAG vector store on pgvector.

One embedded document per conversation, stored in a native `vector` column.
Search uses Postgres' cosine-distance operator `<=>` against the HNSW index, so
nearest-neighbour lookup stays fast as the corpus grows (no loading every vector
into Python, unlike the old numpy scan).
"""

from __future__ import annotations

import hashlib

import numpy as np
from psycopg.rows import dict_row

from . import db
from .llm import embed


def _doc(cur, cid: str) -> str:
    cur.execute(
        """SELECT c.ai_title, c.state, cu.name, e.summary, e.issue_category, e.sentiment
           FROM conversations c
           LEFT JOIN customers cu ON cu.id=c.customer_id
           LEFT JOIN conversation_enrichment e ON e.conversation_id=c.id
           WHERE c.id=%s""", (cid,))
    row = cur.fetchone()
    title, state, cust, summary, cat, sent = row or (None,) * 6
    cur.execute(
        """SELECT author_type, body FROM messages
           WHERE conversation_id=%s AND part_type='comment'
             AND author_type IN ('user','admin') AND body IS NOT NULL
           ORDER BY seq LIMIT 12""", (cid,))
    convo = "\n".join(f"{'Customer' if a=='user' else 'Agent'}: {b}" for a, b in cur.fetchall())
    parts = [f"Topic: {title}" if title else "", f"Customer: {cust}" if cust else "",
             f"Category: {cat}" if cat else "", f"Sentiment: {sent}" if sent else "",
             f"Summary: {summary}" if summary else "", f"State: {state}" if state else "",
             f"Transcript:\n{convo}" if convo else ""]
    return "\n".join(p for p in parts if p)[:4000]


def pending_ids() -> list[str]:
    """Conversations with dialogue whose document changed (or was never indexed)."""
    with db.connection() as conn, conn.cursor() as cur:
        cur.execute(
            """SELECT DISTINCT conversation_id FROM messages
               WHERE part_type='comment' AND author_type='user'""")
        cids = [r[0] for r in cur.fetchall()]
        out = []
        for cid in cids:
            doc = _doc(cur, cid)
            if not doc.strip():
                continue
            h = hashlib.sha256(doc.encode()).hexdigest()
            cur.execute("SELECT text_hash FROM conversation_vectors WHERE conversation_id=%s", (cid,))
            ex = cur.fetchone()
            if not ex or ex[0] != h:
                out.append(cid)
        return out


def index_batch(cids: list[str]) -> int:
    """Embed + upsert a batch of conversations. Returns how many were stored."""
    with db.connection() as conn, conn.cursor() as cur:
        docs, hashes = [], []
        for cid in cids:
            doc = _doc(cur, cid)
            docs.append(doc)
            hashes.append(hashlib.sha256(doc.encode()).hexdigest())
        vectors = embed(docs)
        for cid, doc, h, vec in zip(cids, docs, hashes, vectors):
            cur.execute(
                """INSERT INTO conversation_vectors (conversation_id, text_hash, document, embedding)
                   VALUES (%s,%s,%s,%s)
                   ON CONFLICT (conversation_id) DO UPDATE SET
                     text_hash=EXCLUDED.text_hash, document=EXCLUDED.document,
                     embedding=EXCLUDED.embedding, indexed_at=now()""",
                (cid, h, doc, np.asarray(vec, dtype=np.float32)))
        conn.commit()
        return len(cids)


def search(query: str, k: int = 6) -> list[dict]:
    qvec = np.asarray(embed([query])[0], dtype=np.float32)
    with db.connection() as conn, conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            """SELECT conversation_id, document, 1 - (embedding <=> %s) AS score
               FROM conversation_vectors
               ORDER BY embedding <=> %s LIMIT %s""", (qvec, qvec, k))
        return [{"conversation_id": r["conversation_id"], "document": r["document"],
                 "score": float(r["score"])} for r in cur.fetchall()]


def count() -> int:
    with db.connection() as conn, conn.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM conversation_vectors")
        return cur.fetchone()[0]
