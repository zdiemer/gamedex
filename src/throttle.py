"""Per-key attempt limits for the endpoints a stranger can hammer.

Once sign-ups are open, login, sign-up, password reset and IGDB search face the
internet with a real cost behind each call. Login and sign-up cost a bcrypt
hash, reset costs an email, and IGDB search spends a rate limit the enrichment
workers share. This is a sliding window in memory: one process, one replica,
and a restart forgetting the counts is fine at this scale.

``ratelimiter.py`` is the other kind of limiter. It paces OUR calls to someone
else's API; this one refuses THEIR calls to ours.
"""

from __future__ import annotations

import threading
import time
from collections import deque


class Throttle:
    def __init__(self, limit: int, window: float):
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque] = {}
        self._lock = threading.Lock()
        self._sweep_at = 0.0

    def hit(self, key: str) -> float:
        """Record an attempt. Returns 0 when it is allowed, otherwise the seconds until
        the oldest attempt in the window ages out (a Retry-After)."""
        now = time.monotonic()
        with self._lock:
            if now >= self._sweep_at:                 # keep idle keys from piling up
                self._sweep_at = now + self.window
                for k in [k for k, q in self._hits.items() if not q or q[-1] <= now - self.window]:
                    del self._hits[k]
            q = self._hits.setdefault(key, deque())
            while q and q[0] <= now - self.window:
                q.popleft()
            if len(q) >= self.limit:
                return max(0.0, q[0] + self.window - now)
            q.append(now)
            return 0.0

    def reset(self, key: str) -> None:
        with self._lock:
            self._hits.pop(key, None)
