"""Begrenzt Anfragen pro Nutzer. Es gibt nur eine GPU, und jede Antwort belegt sie mehrere Sekunden."""

import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable

from ..errors import TutorError

WINDOW_SECONDS = 60


class RateLimiter:
    """Gleitendes Fenster: Es zählen immer die Anfragen der letzten 60 Sekunden."""

    def __init__(self, limit: int, clock: Callable[[], float] = time.monotonic):
        self.limit = limit
        self.clock = clock
        self.requests: dict[str, deque[float]] = defaultdict(deque)
        self.lock = threading.Lock()

    def check(self, key: str) -> None:
        with self.lock:
            now = self.clock()
            recent = self.requests[key]
            while recent and recent[0] <= now - WINDOW_SECONDS:
                recent.popleft()
            if len(recent) >= self.limit:
                wait = int(recent[0] + WINDOW_SECONDS - now) + 1
                raise TutorError(
                    f"Zu viele Anfragen. Bitte warte {wait} Sekunden.", code="rate_limited", retry_after=wait
                )
            recent.append(now)
