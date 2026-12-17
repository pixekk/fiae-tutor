"""Server-Sent Events: ein einfaches Textformat, in dem der Server laufend Ereignisse nachschiebt."""

import logging
from collections.abc import Callable, Generator, Iterator
from contextlib import closing

from fastapi.responses import StreamingResponse
from starlette.types import Receive, Scope, Send

from ..errors import TutorError, describe_safely
from .schemas import DoneEvent, ErrorEvent, QueueEvent, SourcesEvent, StepEvent, StreamEvent, TokenEvent

logger = logging.getLogger(__name__)
Event = QueueEvent | StepEvent | SourcesEvent | TokenEvent | ErrorEvent | DoneEvent


class EventStream(StreamingResponse):
    media_type = "text/event-stream"

    def __init__(self, chunks: Generator[str], on_close: Callable[[], None], status_code: int = 200):
        # X-Accel-Buffering und no-cache verhindern, dass ein Proxy die Antwort sammelt statt durchzureichen.
        super().__init__(
            chunks, status_code, headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"}
        )
        self.chunks = chunks
        self.on_close = on_close

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        try:
            await super().__call__(scope, receive, send)
        finally:
            self.chunks.close()
            self.on_close()


def stream_events(events: Generator[Event], on_close: Callable[[], None]) -> EventStream:
    return EventStream(encode(events), on_close)


def encode(events: Generator[Event]) -> Iterator[str]:
    """Wandelt Ereignisse in SSE um. Das letzte Ereignis ist immer DoneEvent oder ErrorEvent.

    Der Kommentar am Anfang geht sofort raus. Lädt Ollama erst das Modell, würde Cloudflare die
    Verbindung sonst nach 100 Sekunden ohne Antwort kappen. Der Statuscode ist dann schon gesendet,
    deshalb kommen Fehler als eigenes Ereignis.
    """
    yield ": verbunden\n\n"
    try:
        with closing(events):
            for event in events:
                yield to_sse(event)
    except TutorError as error:
        yield to_sse(ErrorEvent(code=error.code, message=error.message, retry_after=error.retry_after))
    except Exception as error:  # noqa: BLE001
        logger.error("Antwort abgebrochen: %s", describe_safely(error))
        yield to_sse(ErrorEvent(code="error", message="Unerwarteter Fehler. Bitte versuche es noch einmal."))


def to_sse(event: Event) -> str:
    return f"data: {StreamEvent(event=event).model_dump_json()}\n\n"
