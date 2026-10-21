"""per-caller token bucket rate limiting"""

from __future__ import annotations

import os
import time


class RateLimiter:
    def __init__(self, rate: float, burst: int) -> None:
        self.rate = rate
        self.burst = burst
        self._buckets: dict[str, tuple[float, float]] = {}

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        tokens, last = self._buckets.get(key, (float(self.burst), now))
        tokens = min(self.burst, tokens + (now - last) * self.rate)
        if tokens < 1:
            self._buckets[key] = (tokens, now)
            return False
        self._buckets[key] = (tokens - 1, now)
        return True


def load_rate_limiter(env_var: str = "GATEWAY_RATE_LIMIT") -> RateLimiter:
    per_minute = int(os.environ.get(env_var, "60"))
    if per_minute <= 0:
        raise ValueError(f"{env_var} must be positive")
    return RateLimiter(per_minute / 60, per_minute)
