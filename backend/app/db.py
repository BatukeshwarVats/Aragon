"""Postgres access layer — schema bootstrap + a shared connection pool.

A pool is essential at scale: many concurrent API requests and Celery workers
reuse a bounded set of connections. pgvector's `vector` type is registered on
every pooled connection so we can read/write embeddings natively.

Bootstrap order matters: `register_vector` needs the `vector` type to already
exist, but the type only exists after `CREATE EXTENSION vector`. So init_db runs
the schema on a plain (un-pooled) connection FIRST; the pool is created lazily
afterwards, by which point the type exists.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg_pool import ConnectionPool
from pgvector.psycopg import register_vector

from . import config

_pool: ConnectionPool | None = None


def _configure(conn) -> None:
    # Tolerant: if the extension isn't created yet, don't break pool startup.
    try:
        register_vector(conn)
    except Exception:  # noqa: BLE001
        pass


def pool() -> ConnectionPool:
    global _pool
    if _pool is None:
        _pool = ConnectionPool(
            config.DATABASE_URL,
            min_size=1,
            max_size=int(os.getenv("DB_POOL_SIZE", "10")),
            configure=_configure,
            open=True,
        )
    return _pool


@contextmanager
def connection():
    with pool().connection() as conn:
        yield conn


def init_db() -> None:
    """Create the pgvector extension + all tables on a direct connection."""
    schema = (Path(__file__).parent / "schema.sql").read_text()
    schema = schema.replace("{{EMBED_DIM}}", str(config.EMBED_DIM))
    with psycopg.connect(config.DATABASE_URL, autocommit=True) as conn:
        conn.execute(schema)
