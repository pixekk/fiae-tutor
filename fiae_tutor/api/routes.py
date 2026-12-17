"""Alle Endpunkte. Sie prüfen Nutzer und Eingaben, die eigentliche Arbeit macht die Pipeline."""

import time
from collections.abc import Callable, Iterator
from contextlib import nullcontext
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse

from ..app import Tutor
from ..chunking import join_chunks
from ..errors import TutorError
from ..models import WISO_PART, Chunk
from ..rag import Answer
from ..state import IndexState
from ..turns import FairQueue, Turn
from .auth import User
from .documents import HEADERS, MEDIA_TYPES, find_document
from .presence import Presence
from .schemas import (
    AnswerCheck,
    ApiError,
    ChatRequest,
    ChatStats,
    DiagramRequest,
    DoneEvent,
    ExamGrade,
    ExamRequest,
    ExamTask,
    FilterOptions,
    GradeRequest,
    Health,
    IndexedFile,
    IngestRequest,
    IngestStatus,
    PresenceCount,
    QueueEvent,
    ServiceHealth,
    Session,
    Solution,
    Source,
    SourceDetail,
    SourcesEvent,
    StepEvent,
    StreamEvent,
    TokenEvent,
)
from .stream import Event, EventStream, stream_events

QUEUE_UPDATE_SECONDS = 1
SLOW_SECONDS = 1

router = APIRouter(prefix="/api", responses={"4XX": {"model": ApiError}, "5XX": {"model": ApiError}})
STREAM_RESPONSE = {200: {"model": StreamEvent, "description": "Server-Sent Events, je Zeile ein StreamEvent"}}


def get_tutor(request: Request) -> Tutor:
    return request.app.state.tutor


def get_user(request: Request) -> User:
    return request.app.state.authenticator.identify(request.headers)


def get_presence(request: Request) -> Presence:
    return request.app.state.presence


def get_queue(request: Request) -> FairQueue:
    return request.app.state.queue


CurrentQueue = Annotated[FairQueue, Depends(get_queue)]
CurrentPresence = Annotated[Presence, Depends(get_presence)]
CurrentTutor = Annotated[Tutor, Depends(get_tutor)]
CurrentUser = Annotated[User, Depends(get_user)]


def limit_rate(request: Request, user: CurrentUser) -> None:
    request.app.state.rate_limiter.check(user.key)


def require_admin(user: CurrentUser) -> None:
    if not user.is_admin:
        raise TutorError("Dieser Bereich ist nur für den Admin.", code="forbidden")


@router.get("/health")
def health(tutor: CurrentTutor, queue: CurrentQueue) -> Health:
    """Antwortet auch bei Störungen mit 200, damit ein ausgeschalteter GPU-PC den Container nicht stoppt."""
    started = time.monotonic()
    ollama = check_service(lambda: describe_models(tutor.ollama.missing_models()))
    is_slow = time.monotonic() - started > SLOW_SECONDS
    qdrant = check_service(lambda: f"{tutor.store.count()} Chunks")
    is_ok = ollama.ok and qdrant.ok
    if not is_ok:
        status = "offline"
    elif queue.is_waiting():
        status = "waiting"
    else:
        status = "slow" if is_slow else "ready"
    return Health(ok=is_ok, status=status, model=tutor.settings.llm_model, ollama=ollama, qdrant=qdrant)


def check_service(check: Callable[[], str]) -> ServiceHealth:
    try:
        return ServiceHealth(ok=True, message=check())
    except TutorError as error:
        return ServiceHealth(ok=False, message=error.message)


def describe_models(missing: list[str]) -> str:
    if missing:
        raise TutorError(f"In Ollama fehlt: {', '.join(missing)}", code="model_missing")
    return "bereit"


@router.get("/session")
def session(user: CurrentUser) -> Session:
    return Session(email=user.email, is_admin=user.is_admin)


@router.get("/presence")
def presence_count(user: CurrentUser, presence: CurrentPresence) -> PresenceCount:
    presence.heartbeat(user.key)
    return PresenceCount(online=presence.online(), busy=presence.busy)


@router.get("/filters", dependencies=[Depends(get_user)])
def filter_options(tutor: CurrentTutor) -> FilterOptions:
    """Getrennt von /session, weil das Laden des Index nach Neustart oder Ingest dauern kann."""
    try:
        tutor.retriever.refresh()
    except TutorError:
        return FilterOptions(parts=[], years=[], berufe=[], topics=[])
    metas = [chunk.meta for chunk in tutor.retriever.chunks]
    has_wiso = any(meta.paper == "wiso" for meta in metas)
    return FilterOptions(
        parts=sorted({meta.part for meta in metas if meta.part}) + [WISO_PART] * has_wiso,
        years=sorted({meta.year for meta in metas if meta.year}, reverse=True),
        berufe=sorted({meta.beruf for meta in metas if meta.beruf}),
        topics=sorted({topic for meta in metas for topic in meta.topics}),
    )


@router.post(
    "/chat", response_class=EventStream, responses=STREAM_RESPONSE, dependencies=[Depends(limit_rate)]
)
def chat(
    body: ChatRequest,
    user: CurrentUser,
    tutor: CurrentTutor,
    presence: CurrentPresence,
    queue: CurrentQueue,
) -> EventStream:
    def events() -> Iterator[Event]:
        history = [message.model_dump() for message in body.history]
        for item in tutor.rag.run(body.question, history, body.filters.to_filters(), body.thorough):
            if isinstance(item, Answer):
                yield from answer_events(item, tutor.settings.data_dir)
            else:
                yield StepEvent(step=item)

    return stream_queued(events(), user, presence, queue)


@router.post(
    "/diagram/repair",
    response_class=EventStream,
    responses=STREAM_RESPONSE,
    dependencies=[Depends(limit_rate)],
)
def repair_diagram(
    body: DiagramRequest,
    user: CurrentUser,
    tutor: CurrentTutor,
    presence: CurrentPresence,
    queue: CurrentQueue,
) -> EventStream:
    """Ob ein Diagramm gültig ist, weiß nur der Browser. Er schickt die Fehlermeldung von Mermaid mit."""

    def events() -> Iterator[Event]:
        yield TokenEvent(text=tutor.rag.repair_diagram(body.code, body.error))
        yield DoneEvent()

    return stream_queued(events(), user, presence, queue)


def stream_queued(events: Iterator[Event], user: User, presence: Presence, queue: FairQueue) -> EventStream:
    def queued_events() -> Iterator[Event]:
        yield from waiting_events(queue, turn)
        yield from events

    def finish() -> None:
        queue.leave(turn)
        presence.finish_work()

    turn = queue.admit(user.key)
    presence.start_work()
    return stream_events(queued_events(), on_disconnect=lambda: queue.abandon(turn), on_close=finish)


def waiting_events(queue: FairQueue, turn: Turn) -> Iterator[Event]:
    if turn.ready.is_set():
        return
    while not turn.ready.is_set():
        yield QueueEvent(position=queue.position(turn) if queue.waits_for_others(turn) else 0)
        turn.ready.wait(QUEUE_UPDATE_SECONDS)
    yield QueueEvent(position=0)


def sources_event(chunks: list[Chunk], data_dir: Path) -> SourcesEvent:
    return SourcesEvent(sources=[Source.from_chunk(chunk, data_dir) for chunk in chunks])


def answer_events(answer: Answer, data_dir: Path) -> Iterator[Event]:
    shown = answer.sources
    yield sources_event(shown, data_dir)
    for token in answer.tokens:
        if answer.sources is not shown:
            shown = answer.sources
            yield sources_event(shown, data_dir)
        yield TokenEvent(text=token)
    check = AnswerCheck(**vars(answer.check)) if answer.check else None
    yield DoneEvent(stats=ChatStats.from_stats(answer.stats), check=check)


@router.get("/sources/{source_id}", dependencies=[Depends(get_user)])
def source(source_id: str, tutor: CurrentTutor) -> SourceDetail:
    chunk = tutor.retriever.find_chunk(source_id)
    if chunk is None:
        raise TutorError("Diese Quelle gibt es nach dem letzten Ingest nicht mehr.", code="not_found")
    return SourceDetail.from_chunk(chunk, tutor.settings.data_dir)


@router.get("/documents/{name:path}", response_class=FileResponse, dependencies=[Depends(limit_rate)])
def document(name: str, tutor: CurrentTutor) -> FileResponse:
    path = find_document(tutor.settings.data_dir, name)
    if path is None:
        raise TutorError("Original nicht verfügbar.", code="not_found")
    return FileResponse(
        path,
        media_type=MEDIA_TYPES[path.suffix.lower()],
        filename=path.name,
        content_disposition_type="inline",
        headers=HEADERS,
    )


@router.post("/exam/next", dependencies=[Depends(limit_rate)])
def next_exam_task(
    body: ExamRequest,
    user: CurrentUser,
    tutor: CurrentTutor,
    presence: CurrentPresence,
    queue: CurrentQueue,
) -> ExamTask:
    needs_model = bool(body.keyword.strip())
    with presence.working(), queue.wait_for(queue.admit(user.key)) if needs_model else nullcontext():
        task = tutor.quiz.draw(
            body.keyword.strip(), body.filters.to_filters(), body.seen, body.allow_without_solution
        )
    return ExamTask(
        id=task.id,
        text=task.text,
        source=Source.from_chunk(task.chunks[0], tutor.settings.data_dir),
        has_solution=bool(task.solution),
        topics=task.chunks[0].meta.topics,
    )


@router.post("/exam/grade", dependencies=[Depends(limit_rate)])
def grade_exam_answer(
    body: GradeRequest,
    user: CurrentUser,
    tutor: CurrentTutor,
    presence: CurrentPresence,
    queue: CurrentQueue,
) -> ExamGrade:
    task = tutor.quiz.get(body.task_id)
    with presence.working(), queue.wait_for(queue.admit(user.key)):
        grade = tutor.quiz.grade(task, body.answer)
    solution = None
    if task.solution:
        solution = Solution(
            text=join_chunks(task.solution),
            source=Source.from_chunk(task.solution[0], tutor.settings.data_dir),
        )
    return ExamGrade(**grade.model_dump(), solution=solution)


@router.get("/ingest", dependencies=[Depends(require_admin)])
def ingest_status(request: Request, tutor: CurrentTutor) -> IngestStatus:
    files = IndexState.load(tutor.settings.state_file).files
    return IngestStatus(
        run=request.app.state.ingest_job.run,
        files=[
            IndexedFile(name=name, chunks=entry.chunks, pages=entry.pages, ocr=entry.ocr)
            for name, entry in sorted(files.items())
        ],
    )


@router.post("/ingest", status_code=202, dependencies=[Depends(require_admin)])
def start_ingest(body: IngestRequest, request: Request, tutor: CurrentTutor) -> IngestStatus:
    request.app.state.ingest_job.start(body.force)
    return ingest_status(request, tutor)
