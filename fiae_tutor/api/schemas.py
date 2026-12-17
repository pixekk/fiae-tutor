"""Pydantic-Modelle der API. Aus ihnen entstehen das OpenAPI-Schema und die TypeScript-Typen."""

from datetime import datetime
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..config import Beruf
from ..models import Chunk, Filters
from ..ollama import TokenStats
from ..quiz import Grade
from ..rag import Step
from .documents import find_document


class ApiModel(BaseModel):
    # Felder mit Standardwert sind in Antworten immer vorhanden und in TypeScript nicht optional.
    model_config = ConfigDict(json_schema_serialization_defaults_required=True)


class ApiError(ApiModel):
    code: str
    message: str
    retry_after: int | None = Field(default=None, description="Sekunden bis zum nächsten sinnvollen Versuch")


class SearchFilters(ApiModel):
    part: str | None = Field(default=None, max_length=20)
    year: int | None = None
    beruf: Beruf | None = None
    topic: str | None = Field(default=None, max_length=30, description="Themen-Tag aus dem Ingest")

    def to_filters(self) -> Filters:
        return Filters(part=self.part, year=self.year, beruf=self.beruf, topic=self.topic)


class ChatMessage(ApiModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=20000)


class ChatRequest(ApiModel):
    question: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default=[], max_length=20)
    filters: SearchFilters = SearchFilters()
    thorough: bool = Field(default=False, description="Teilfragen suchen und die Antwort prüfen lassen")


class DiagramRequest(ApiModel):
    code: str = Field(min_length=1, max_length=6000)
    error: str = Field(max_length=2000, description="Meldung von mermaid.parse")


class ExamRequest(ApiModel):
    keyword: str = Field(default="", max_length=300, description="Leer: zufällige Aufgabe")
    seen: list[Annotated[str, Field(max_length=64)]] = Field(default=[], max_length=500)
    filters: SearchFilters = SearchFilters()
    allow_without_solution: bool = False


class GradeRequest(ApiModel):
    task_id: str = Field(max_length=64)
    answer: str = Field(min_length=1, max_length=10000)


class IngestRequest(ApiModel):
    force: bool = False


class Source(ApiModel):
    id: str
    file: str
    page: int | None
    beruf: Beruf | None
    label: str
    kind: str
    part: str | None
    year: int | None
    season: str | None
    task: int | None
    has_original: bool = Field(description="Die Datei lässt sich über /api/documents öffnen")

    @classmethod
    def from_chunk(cls, chunk: Chunk, data_dir: Path) -> "Source":
        return cls(**source_fields(chunk, data_dir))


def source_fields(chunk: Chunk, data_dir: Path) -> dict:
    return {
        "id": chunk.id,
        "file": chunk.file,
        "page": chunk.page,
        "beruf": chunk.meta.beruf,
        "label": chunk.source_label(),
        "kind": chunk.meta.kind,
        "part": chunk.meta.part,
        "year": chunk.meta.year,
        "season": chunk.meta.season,
        "task": chunk.task,
        "has_original": find_document(data_dir, chunk.file) is not None,
    }


class SourceDetail(Source):
    title: str
    text: str

    @classmethod
    def from_chunk(cls, chunk: Chunk, data_dir: Path) -> "SourceDetail":
        return cls(title=chunk.title, text=chunk.text, **source_fields(chunk, data_dir))


class ExamTask(ApiModel):
    id: str
    text: str
    source: Source
    has_solution: bool
    topics: list[str] = Field(description="Themen-Tags aus dem Ingest")


class Solution(ApiModel):
    text: str
    source: Source


class ExamGrade(ApiModel, Grade):
    """Einschätzung des Modells, keine offizielle Bewertung. Ohne solution wurde nur grob geprüft."""

    solution: Solution | None


class QueueEvent(ApiModel):
    type: Literal["queue"] = "queue"
    position: int = Field(description="1: als Nächstes dran, 0: das Warten ist vorbei")


class StepEvent(ApiModel):
    type: Literal["step"] = "step"
    step: Step


class SourcesEvent(ApiModel):
    type: Literal["sources"] = "sources"
    sources: list[Source]


class TokenEvent(ApiModel):
    type: Literal["token"] = "token"
    text: str


class ErrorEvent(ApiModel):
    type: Literal["error"] = "error"
    code: str
    message: str
    retry_after: int | None = None


class ChatStats(ApiModel):
    eval_count: int
    eval_duration: int = Field(description="Nanosekunden")
    prompt_eval_count: int

    @classmethod
    def from_stats(cls, stats: TokenStats) -> "ChatStats | None":
        return cls(**vars(stats)) if stats.is_complete else None


class AnswerCheck(ApiModel):
    supported: int
    total: int
    is_uncertain: bool = Field(description="Nummern und Namen passen nicht sicher zusammen")


class DoneEvent(ApiModel):
    type: Literal["done"] = "done"
    stats: ChatStats | None = None
    check: AnswerCheck | None = None


class StreamEvent(ApiModel):
    """Ein Ereignis im SSE-Strom. type sagt, welche Felder folgen."""

    event: Annotated[
        QueueEvent | StepEvent | SourcesEvent | TokenEvent | ErrorEvent | DoneEvent,
        Field(discriminator="type"),
    ]


class Session(ApiModel):
    email: str | None
    is_admin: bool


class PresenceCount(ApiModel):
    online: int
    busy: int


class FilterOptions(ApiModel):
    parts: list[str]
    years: list[int]
    berufe: list[Beruf]
    topics: list[str]


class ServiceHealth(ApiModel):
    ok: bool
    message: str


class Health(ApiModel):
    ok: bool
    status: Literal["ready", "slow", "waiting", "offline"] = Field(
        description="slow: Ollama antwortet zäh, waiting: vor dem Modell warten Anfragen"
    )
    model: str
    ollama: ServiceHealth
    qdrant: ServiceHealth


class IndexedFile(ApiModel):
    name: str
    chunks: int
    pages: int
    ocr: bool


class IngestRun(ApiModel):
    running: bool = False
    started_at: datetime | None = None
    finished_at: datetime | None = None
    message: str = ""
    processed: int = 0
    unchanged: int = 0
    removed: int = 0
    failed: dict[str, str] = {}
    error: str | None = None


class IngestStatus(ApiModel):
    run: IngestRun
    files: list[IndexedFile]
