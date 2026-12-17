"""Faire Warteschlange vor dem Modell. Es arbeitet immer nur eine Anfrage, die Nutzer kommen reihum dran."""

import threading
from collections import OrderedDict, deque
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from itertools import chain, zip_longest

from .errors import TutorError
from .ollama import Message, Ollama, TokenStats

REQUEST_RUNNING = "Bitte warte, bis deine letzte Antwort fertig ist."
QUEUE_FULL = "Gerade warten zu viele Anfragen. Bitte versuche es in einer Minute noch einmal."

QUEUE_FULL_SECONDS = 60


@dataclass(eq=False)
class Turn:
    user: str
    ready: threading.Event = field(default_factory=threading.Event)


class FairQueue:
    def __init__(self, max_waiting: int, patience: float = 0):
        self.max_waiting = max_waiting
        self.patience = patience
        self.active: Turn | None = None
        self.waiting: OrderedDict[str, deque[Turn]] = OrderedDict()
        self.admitted: dict[str, Turn] = {}
        self.lock = threading.RLock()
        self.released = threading.Condition(self.lock)

    def admit(self, user: str) -> Turn:
        """Für Anfragen von Nutzern: höchstens eine pro Nutzer und höchstens max_waiting in der Schlange.

        Bricht jemand ab und fragt sofort neu, kann die neue Frage vor dem Abbruch ankommen.
        patience ist die Zeit in Sekunden, die sie darauf wartet.
        """
        with self.lock:
            if not self.released.wait_for(lambda: user not in self.admitted, self.patience):
                raise TutorError(REQUEST_RUNNING, code="request_running")
            waiting = sum(not turn.ready.is_set() for turn in self.admitted.values())
            if self.active and waiting >= self.max_waiting:
                raise TutorError(QUEUE_FULL, code="queue_full", retry_after=QUEUE_FULL_SECONDS)
            self.admitted[user] = self.enter(user)
            return self.admitted[user]

    def enter(self, user: str) -> Turn:
        turn = Turn(user)
        with self.lock:
            self.waiting.setdefault(user, deque()).append(turn)
            if self.active is None:
                self.start_next()
            elif self.active.user in self.waiting:
                self.waiting.move_to_end(self.active.user)
        return turn

    def abandon(self, turn: Turn) -> None:
        """Der Nutzer darf sofort neu fragen. Das Modell bleibt belegt, bis die Arbeit wirklich endet."""
        with self.lock:
            if self.admitted.get(turn.user) is turn:
                del self.admitted[turn.user]
                self.released.notify_all()

    def leave(self, turn: Turn) -> None:
        with self.lock:
            self.abandon(turn)
            if turn is self.active:
                self.start_next()
            elif turn in self.waiting.get(turn.user, ()):
                self.waiting[turn.user].remove(turn)
                if not self.waiting[turn.user]:
                    del self.waiting[turn.user]

    def start_next(self) -> None:
        self.active = None
        if not self.waiting:
            return
        user, turns = self.waiting.popitem(last=False)
        self.active = turns.popleft()
        if turns:
            self.waiting[user] = turns
        self.active.ready.set()

    def position(self, turn: Turn) -> int:
        """1 heißt: als Nächstes dran. 0 heißt: wartet nicht mehr."""
        with self.lock:
            rounds = chain.from_iterable(zip_longest(*self.waiting.values()))
            order = [waiting for waiting in rounds if waiting]
            return order.index(turn) + 1 if turn in order else 0

    def waits_for_others(self, turn: Turn) -> bool:
        with self.lock:
            is_behind_own = self.active is not None and self.active.user == turn.user
            return self.position(turn) > (1 if is_behind_own else 0)

    def is_waiting(self) -> bool:
        with self.lock:
            return bool(self.waiting)

    @contextmanager
    def wait_for(self, turn: Turn) -> Iterator[None]:
        try:
            turn.ready.wait()
            yield
        finally:
            self.leave(turn)


class QueuedOllama(Ollama):
    """Für Hintergrundarbeit wie den Ingest: Jeder einzelne Modellaufruf stellt sich neu an."""

    def __init__(self, ollama: Ollama, queue: FairQueue, user: str):
        self.settings = ollama.settings
        self.http = ollama.http
        self.queue = queue
        self.user = user

    def embed(self, texts: list[str]) -> list[list[float]]:
        with self.queue.wait_for(self.queue.enter(self.user)):
            return super().embed(texts)

    def stream(
        self, messages: list[Message], schema: dict | None = None, stats: TokenStats | None = None
    ) -> Iterator[str]:
        with self.queue.wait_for(self.queue.enter(self.user)):
            yield from super().stream(messages, schema, stats)
