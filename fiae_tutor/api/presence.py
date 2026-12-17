"""Zählt, wie viele Nutzer online sind und wie viele Anfragen gerade laufen. Nur im Speicher, nur Zahlen."""

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

ONLINE_SECONDS = 60


class Presence:
    def __init__(self, clock: Callable[[], float] = time.monotonic):
        self.clock = clock
        self.last_seen: dict[str, float] = {}
        self.busy = 0
        self.lock = threading.Lock()

    def heartbeat(self, key: str) -> None:
        with self.lock:
            self.last_seen[key] = self.clock()

    def online(self) -> int:
        with self.lock:
            oldest = self.clock() - ONLINE_SECONDS
            self.last_seen = {key: seen for key, seen in self.last_seen.items() if seen > oldest}
            return len(self.last_seen)

    def start_work(self) -> None:
        with self.lock:
            self.busy += 1

    def finish_work(self) -> None:
        with self.lock:
            self.busy -= 1

    @contextmanager
    def working(self) -> Iterator[None]:
        self.start_work()
        try:
            yield
        finally:
            self.finish_work()
