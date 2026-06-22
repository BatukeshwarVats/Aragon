"""Celery application — durable, multi-worker background jobs backed by Redis.

Run a worker with (threads pool keeps one shared rate-limiter per process):
    celery -A app.celery_app worker --pool=threads --concurrency=6 --loglevel=info
"""

from celery import Celery

from . import config

celery = Celery(
    "aragon",
    broker=config.REDIS_URL,
    backend=config.REDIS_URL,
    include=["app.tasks"],
)

celery.conf.update(
    task_acks_late=True,            # a crashed worker's task is re-delivered (durable)
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,   # fair dispatch across workers
    task_default_retry_delay=10,
    result_expires=3600,
)
