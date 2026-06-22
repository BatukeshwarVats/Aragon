"""Celery tasks: one durable unit of work per conversation (enrichment) or per
small batch (indexing). Workers pull from the Redis queue, so adding workers
scales throughput linearly; a failed task retries with backoff and, if it still
fails, is counted (not lost). Progress is tracked in Redis (see progress.py)."""

from __future__ import annotations

from .celery_app import celery
from . import enrich, vectorstore, progress


@celery.task(bind=True, max_retries=3, default_retry_delay=10)
def enrich_conversation(self, cid: str):
    try:
        enrich.enrich_one(cid)
        progress.incr("enrich", done=1)
    except Exception as exc:  # noqa: BLE001
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            progress.incr("enrich", done=1, failed=1)


@celery.task(bind=True, max_retries=3, default_retry_delay=5)
def index_batch(self, cids: list[str]):
    try:
        vectorstore.index_batch(cids)
        progress.incr("index", done=len(cids))
    except Exception as exc:  # noqa: BLE001
        try:
            raise self.retry(exc=exc)
        except self.MaxRetriesExceededError:
            progress.incr("index", done=len(cids), failed=len(cids))


# ── dispatchers (called by the API) ─────────────────────────────────

def start_enrichment() -> int:
    ids = enrich.pending_ids()
    progress.start("enrich", len(ids))
    for cid in ids:
        enrich_conversation.delay(cid)
    return len(ids)


def start_indexing(batch: int = 16) -> int:
    ids = vectorstore.pending_ids()
    progress.start("index", len(ids))
    for i in range(0, len(ids), batch):
        index_batch.delay(ids[i:i + batch])
    return len(ids)
