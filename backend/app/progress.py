"""Job progress in Redis — shared across the API and all Celery workers.

Each job ('enrich' | 'index') tracks total / done / failed. 'running' is derived
(done < total), so a worker crash can't leave a job stuck 'running' forever.
"""

from __future__ import annotations

import redis

from . import config

_r = redis.Redis.from_url(config.REDIS_URL, decode_responses=True)


def _k(job: str, field: str) -> str:
    return f"job:{job}:{field}"


def start(job: str, total: int) -> None:
    pipe = _r.pipeline()
    pipe.set(_k(job, "total"), total)
    pipe.set(_k(job, "done"), 0)
    pipe.set(_k(job, "failed"), 0)
    pipe.execute()


def incr(job: str, done: int = 1, failed: int = 0) -> None:
    pipe = _r.pipeline()
    if done:
        pipe.incrby(_k(job, "done"), done)
    if failed:
        pipe.incrby(_k(job, "failed"), failed)
    pipe.execute()


def clear(job: str) -> None:
    _r.delete(_k(job, "total"), _k(job, "done"), _k(job, "failed"))


def status(job: str) -> dict:
    total = int(_r.get(_k(job, "total")) or 0)
    done = int(_r.get(_k(job, "done")) or 0)
    failed = int(_r.get(_k(job, "failed")) or 0)
    return {"running": total > 0 and done < total, "total": total, "done": done, "failed": failed}
