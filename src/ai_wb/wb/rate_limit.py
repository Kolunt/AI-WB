from __future__ import annotations

import time
import threading
from collections import deque


class RateLimiter:
    """Simple sliding-window rate limiter."""

    def __init__(self, max_calls: int, period_seconds: float, min_interval: float = 0.0) -> None:
        self.max_calls = max_calls
        self.period = period_seconds
        self.min_interval = min_interval
        self._times: deque[float] = deque()
        self._last_call = 0.0
        self._lock = threading.Lock()

    def wait(self) -> None:
        with self._lock:
            now = time.monotonic()
            if self.min_interval > 0:
                elapsed = now - self._last_call
                if elapsed < self.min_interval:
                    time.sleep(self.min_interval - elapsed)
                    now = time.monotonic()
            while self._times and now - self._times[0] > self.period:
                self._times.popleft()
            if len(self._times) >= self.max_calls:
                sleep_for = self.period - (now - self._times[0]) + 0.01
                if sleep_for > 0:
                    time.sleep(sleep_for)
                now = time.monotonic()
                while self._times and now - self._times[0] > self.period:
                    self._times.popleft()
            self._times.append(time.monotonic())
            self._last_call = self._times[-1]
