"""Concurrency lock and global sliding-window rate limiter for demo mode."""

import asyncio
import math
import time
from collections import deque


class DemoRateLimitError(RuntimeError):
    """Raised when demo mode rejects a request due to rate limit or busy AI."""

    def __init__(self, message: str, retry_after_seconds: int = 5) -> None:
        super().__init__(message)
        self.retry_after_seconds = max(1, retry_after_seconds)


class DemoAIGuard:
    """Enforces one AI request at a time and a global sliding-window rate limit."""

    def __init__(self, max_requests: int, window_seconds: int) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._timestamps: deque[float] = deque()
        self._lock = asyncio.Lock()

    def check_rate_limit(self) -> None:
        """Consume one slot from the global rate window or raise DemoRateLimitError."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        while self._timestamps and self._timestamps[0] <= cutoff:
            self._timestamps.popleft()
        if len(self._timestamps) >= self.max_requests:
            retry_after = math.ceil(self._timestamps[0] + self.window_seconds - now)
            raise DemoRateLimitError(
                f"Demo rate limit reached ({self.max_requests} requests per "
                f"{self.window_seconds}s). Please wait and try again.",
                retry_after_seconds=retry_after,
            )
        self._timestamps.append(now)

    def try_acquire_slot(self) -> asyncio.Lock:
        """Ensure only one AI call runs at a time; raise immediately if busy."""
        if self._lock.locked():
            raise DemoRateLimitError(
                "Another demo AI question is currently running. "
                "Please wait a few seconds and try again.",
                retry_after_seconds=5,
            )
        return self._lock
