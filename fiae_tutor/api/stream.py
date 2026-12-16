"""Server-Sent Events: ein einfaches Textformat, in dem der Server laufend Ereignisse nachschiebt."""

import logging
from collections.abc import Iterator

from fastapi.responses import StreamingResponse

from ..errors import TutorError, describe_safely
from .schemas import DoneEvent, ErrorEvent, SolutionEvent, SourcesEvent, StreamEvent, TokenEvent

logger = logging.getLogger(__name__)
Event = SourcesEvent | SolutionEvent | TokenEvent | ErrorEvent | DoneEvent


class EventStream(StreamingResponse):
    media_type = "text/event-stream"


def stream_events(events: Iterator[Event]) -> EventStream:
    # X-Accel-Buffering und no-cache verhindern, dass ein Proxy die Antwort sammelt statt durchzureichen.
    return EventStream(encode(events), headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


def encode(events: Iterator[Event]) -> Iterator[str]:
    """Wandelt Ereignisse in SSE um. Das letzte Ereignis ist immer DoneEvent oder ErrorEvent.

    Der Kommentar am Anfang geht sofort raus. Lädt Ollama erst das Modell, würde Cloudflare die
    Verbindung sonst nach 100 Sekunden ohne Antwort kappen. Der Statuscode ist dann schon gesendet,
    deshalb kommen Fehler als eigenes Ereignis.
    """
    yield ": verbunden\n\n"
    try:
        for event in events:
            yield to_sse(event)
    except TutorError as error:
        yield to_sse(ErrorEvent(code=error.code, message=error.message))
    except Exception as error:  # noqa: BLE001
        logger.error("Antwort abgebrochen: %s", describe_safely(error))
        yield to_sse(ErrorEvent(code="error", message="Unerwarteter Fehler. Bitte versuche es noch einmal."))


def to_sse(event: Event) -> str:
    return f"data: {StreamEvent(event=event).model_dump_json()}\n\n"
