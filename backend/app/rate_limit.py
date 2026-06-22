"""Thread-safe token-aware rate limiter.

Respects BOTH requests-per-minute (RPM) and tokens-per-minute (TPM) using a
60-second sliding window. The enrichment pool runs many threads; each acquires
a slot here before calling the LLM, so we stay under the provider's free-tier
limits and never get 429-throttled.

Set rpm <= 0 to disable (e.g. local Ollama, which has no limits).
"""

from __future__ import annotations

import threading
import time
from collections import deque


class RateLimiter:
    def __init__(self, rpm: int, tpm: int):
        self.rpm = rpm
        self.tpm = tpm
        self._events: deque[tuple[float, int]] = deque()  # (timestamp, tokens)
        self._lock = threading.Lock()

    def _purge(self, now: float) -> None:
        cutoff = now - 60.0
        while self._events and self._events[0][0] < cutoff:
            self._events.popleft()

    def acquire(self, est_tokens: int) -> None:
        if self.rpm <= 0:
            return  # disabled
        # cap a single call's estimate so it can never exceed the per-minute budget
        est_tokens = min(est_tokens, self.tpm)
        while True:
            with self._lock:
                now = time.time()
                self._purge(now)
                reqs = len(self._events)
                toks = sum(t for _, t in self._events)
                if reqs < self.rpm and toks + est_tokens <= self.tpm:
                    self._events.append((now, est_tokens))
                    return
                # not enough headroom — figure out when the oldest event expires
                wait = 60.0 - (now - self._events[0][0]) + 0.05 if self._events else 0.5
            time.sleep(max(wait, 0.05))
