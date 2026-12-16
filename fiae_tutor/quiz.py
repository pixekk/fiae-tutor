"""Lernmodus: zieht eine Aufgabe aus den Unterlagen und bewertet die Antwort darauf."""

import random
from collections.abc import Iterator
from dataclasses import dataclass
from difflib import SequenceMatcher

from .chunking import join_chunks
from .config import Settings
from .errors import TutorError
from .guard import guard_stream
from .models import Chunk, Filters
from .ollama import Ollama
from .prompts import grade_messages
from .retrieval import Retriever

# Aus so vielen passenden Aufgaben wird zufällig gezogen, damit nicht immer dieselbe kommt.
POOL_SIZE = 4
SEARCH_LIMIT = 100
# Eine Aufgabe passt nur, wenn sie fast so ähnlich zum Thema ist wie die beste. Sonst käme bei
# wenigen Treffern auch Themenfremdes in die Auswahl.
RELATIVE_SIMILARITY = 0.85
MIN_SOLUTION_LENGTH = 20
NO_TASK = "Zu diesem Thema habe ich keine Aufgabe in den Unterlagen gefunden."


@dataclass
class QuizTask:
    chunks: list[Chunk]
    solution: list[Chunk]

    @property
    def id(self) -> str:
        return self.chunks[0].id

    @property
    def text(self) -> str:
        return join_chunks(self.chunks)


class Quiz:
    def __init__(self, settings: Settings, retriever: Retriever, ollama: Ollama):
        self.settings = settings
        self.retriever = retriever
        self.ollama = ollama

    def draw(self, topic: str, filters: Filters | None = None, seen: list[str] | None = None) -> QuizTask:
        """Sucht Aufgaben zum Thema. seen enthält die IDs schon gestellter Aufgaben."""
        # Reine Vektorsuche, weil nur die Kosinus-Ähnlichkeit sagt, WIE gut etwas passt.
        # Die RRF-Punkte der Hybridsuche verraten nur die Reihenfolge.
        hits = self.retriever.search(topic, filters, limit=SEARCH_LIMIT, mode="dense", rerank=False).hits
        hits = [hit for hit in hits if hit.chunk.task is not None and hit.chunk.meta.kind != "loesung"]
        if not hits or hits[0].score < self.settings.min_score:
            raise TutorError(NO_TASK, code="no_task")

        # Mehrere Treffer können zur selben Aufgabe gehören. dict behält die Reihenfolge der Suche.
        tasks: dict[str, list[Chunk]] = {}
        for hit in hits:
            if hit.score >= RELATIVE_SIMILARITY * hits[0].score:
                section = self.section_of(hit.chunk)
                tasks[section[0].id] = section

        unseen = [section for key, section in tasks.items() if key not in (seen or [])]
        if not unseen:
            raise TutorError("Alle passenden Aufgaben zu diesem Thema waren schon dran.", code="no_task")
        section = random.choice(unseen[:POOL_SIZE])
        return QuizTask(section, self.find_solution(section[0]))

    def get(self, task_id: str) -> QuizTask:
        chunk = self.retriever.find_chunk(task_id)
        if chunk is None:
            raise TutorError("Diese Aufgabe gibt es nicht mehr. Bitte ziehe eine neue.", code="not_found")
        return QuizTask(self.section_of(chunk), self.find_solution(chunk))

    def grade(self, task: QuizTask, answer: str) -> Iterator[str]:
        solution = join_chunks(task.solution) if task.solution else None
        return guard_stream(self.ollama.stream(grade_messages(task.text, answer, solution)))

    def section_of(self, chunk: Chunk) -> list[Chunk]:
        """Holt die vollständige Aufgabe, auch wenn sie auf mehrere Chunks verteilt ist."""
        return [
            other
            for other in self.retriever.chunks
            if other.file == chunk.file and other.section == chunk.section
        ]

    def find_solution(self, task: Chunk) -> list[Chunk]:
        """Sucht die Lösung: zuerst in derselben Datei, dann in der Lösungsdatei derselben Prüfung."""
        candidates = [
            chunk
            for chunk in self.retriever.chunks
            if chunk.meta.kind == "loesung" and chunk.task == task.task
        ]
        same_file = [
            chunk for chunk in candidates if chunk.file == task.file and chunk.section > task.section
        ]
        if same_file:
            return self.usable(self.section_of(same_file[0]))

        same_exam = [chunk for chunk in candidates if chunk.file != task.file and is_same_exam(task, chunk)]
        if not same_exam:
            return []
        # Zu einem Termin gibt es oft mehrere Hefte. Der ähnlichste Dateiname gehört am ehesten dazu.
        best = max(
            same_exam, key=lambda chunk: SequenceMatcher(None, chunk.file.lower(), task.file.lower()).ratio()
        )
        return self.usable(self.section_of(best))

    @staticmethod
    def usable(section: list[Chunk]) -> list[Chunk]:
        return section if len(join_chunks(section)) >= MIN_SOLUTION_LENGTH else []


def is_same_exam(task: Chunk, solution: Chunk) -> bool:
    """Teil und Jahr müssen bekannt sein, alle Angaben samt Beruf gleich. Lieber keine Lösung als die falsche."""
    a, b = task.meta, solution.meta
    if a.part is None or a.year is None:
        return False
    return (a.beruf, a.part, a.year, a.season, a.paper) == (b.beruf, b.part, b.year, b.season, b.paper)
