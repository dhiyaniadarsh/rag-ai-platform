import asyncio
from collections import defaultdict, deque
from contextlib import asynccontextmanager
import time
from weakref import WeakKeyDictionary

from app.core.config import settings
from app.core.exceptions import QueueBusyError


class SlidingWindowRateLimiter:
    """In-memory per-client/user sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int | None = None,
        window_seconds: int | None = None,
    ):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> tuple[bool, int]:
        limit = self.max_requests if self.max_requests is not None else settings.RATE_LIMIT_REQUESTS
        window = (
            self.window_seconds
            if self.window_seconds is not None
            else settings.RATE_LIMIT_WINDOW_SECONDS
        )
        if limit <= 0 or window <= 0:
            return True, 0

        now = time.monotonic()
        cutoff = now - window
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

        if len(bucket) >= limit:
            retry_after = max(1, int(window - (now - bucket[0])) + 1)
            return False, retry_after

        bucket.append(now)
        return True, 0


class OllamaConcurrencyLimiter:
    """Per-event-loop semaphore limiting concurrent Ollama requests."""

    def __init__(self, max_concurrent: int | None = None):
        self.max_concurrent = max_concurrent
        self._semaphores: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Semaphore] = (
            WeakKeyDictionary()
        )

    def get_semaphore(self) -> asyncio.Semaphore:
        loop = asyncio.get_running_loop()
        limit = max(
            1,
            self.max_concurrent
            if self.max_concurrent is not None
            else settings.OLLAMA_MAX_CONCURRENT,
        )
        sem = self._semaphores.get(loop)
        if sem is None:
            sem = asyncio.Semaphore(limit)
            self._semaphores[loop] = sem
        return sem

    def is_saturated(self) -> bool:
        return self.get_semaphore().locked()

    @asynccontextmanager
    async def slot(self, wait_seconds: float | None = None):
        timeout = (
            wait_seconds if wait_seconds is not None else settings.OLLAMA_QUEUE_WAIT_SECONDS
        )
        sem = self.get_semaphore()
        try:
            await asyncio.wait_for(sem.acquire(), timeout=max(0.01, timeout))
        except (asyncio.TimeoutError, TimeoutError) as exc:
            raise QueueBusyError(
                "Queue busy, please try again shortly."
            ) from exc

        try:
            yield
        finally:
            sem.release()
