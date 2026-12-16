"""Prüfungsmodus: zieht eine Aufgabe aus den Unterlagen und bewertet die Antwort darauf."""

import random
import re
from collections import defaultdict
from dataclasses import dataclass
from difflib import SequenceMatcher
from functools import lru_cache
from itertools import islice
from pathlib import PurePosixPath

from pydantic import BaseModel, Field, ValidationError

from .chunking import join_chunks
from .config import Settings
from .errors import TutorError
from .guard import guard_text
from .metadata import spell_out_umlauts
from .models import Chunk, Filters
from .ollama import Ollama
from .prompts import grade_messages
from .retrieval import Retriever

# Aus so vielen passenden Aufgaben wird bei einem Stichwort zufällig gezogen, damit nicht immer dieselbe kommt.
POOL_SIZE = 4
SEARCH_LIMIT = 100
# Eine Aufgabe passt nur, wenn sie fast so ähnlich zum Thema ist wie die beste. Sonst käme bei
# wenigen Treffern auch Themenfremdes in die Auswahl.
RELATIVE_SIMILARITY = 0.85
MIN_SOLUTION_LENGTH = 20
MAX_REMARKS = 6

NO_TASK = "Zu dieser Auswahl habe ich keine Aufgabe in den Unterlagen gefunden."
ONLY_UNSOLVED = "Zu dieser Auswahl gibt es nur Aufgaben ohne Lösung. Erlaube sie oder ändere die Auswahl."
ALL_SEEN = "Alle passenden Aufgaben waren schon dran. Beim nächsten Ziehen geht es von vorn los."

TASK_FOLDERS = {"aufgabe", "aufgaben", "loesung", "loesungen"}
TASK_WORDS = TASK_FOLDERS | {"musterloesung", "musterloesungen", "loesungshinweise", "loesungsvorschlag"}


class Grade(BaseModel):
    """Einschätzung des Modells. Das Schema geht auch an Ollama, das damit gültiges JSON erzwingt."""

    # Die Reihenfolge zählt: Das Modell sammelt erst, was stimmt und fehlt, und schätzt danach.
    correct: list[str] = Field(max_length=MAX_REMARKS)
    missing: list[str] = Field(max_length=MAX_REMARKS)
    percent: int = Field(ge=0, le=100)
    hint: str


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

    def draw(
        self,
        topic: str | None = None,
        filters: Filters | None = None,
        seen: list[str] | None = None,
        allow_without_solution: bool = True,
    ) -> QuizTask:
        """Zieht eine zufällige Aufgabe, mit topic nur aus den ähnlichsten. seen enthält schon gestellte IDs."""
        tasks = self.similar_tasks(topic, filters) if topic else self.all_tasks(filters)
        if not tasks:
            raise TutorError(NO_TASK, code="no_task")
        seen = seen or []
        unseen = [task for task in tasks if task.id not in seen]
        if not topic:
            random.shuffle(unseen)

        solutions = self.solutions_by_number()
        linked = ((task, self.find_solution(task, solutions)) for task in unseen)
        usable = (pair for pair in linked if allow_without_solution or pair[1])
        pool = list(islice(usable, POOL_SIZE if topic else 1))
        if not pool:
            was_seen = any(
                allow_without_solution or self.find_solution(task, solutions)
                for task in tasks
                if task.id in seen
            )
            raise (
                TutorError(ALL_SEEN, code="all_seen")
                if was_seen
                else TutorError(ONLY_UNSOLVED, code="no_task")
            )
        task, solution = random.choice(pool)
        return QuizTask(self.section_of(task), solution)

    def all_tasks(self, filters: Filters | None) -> list[Chunk]:
        """Der erste Chunk jeder Aufgabe, die zu den Filtern passt."""
        self.retriever.refresh()
        filters = filters or Filters()
        first_chunks: dict[tuple[str, int], Chunk] = {}
        for chunk in self.retriever.chunks:
            if is_task(chunk) and filters.matches(chunk):
                first_chunks.setdefault((chunk.file, chunk.section), chunk)
        return list(first_chunks.values())

    def similar_tasks(self, topic: str, filters: Filters | None) -> list[Chunk]:
        """Wie all_tasks, aber nur Aufgaben zum Stichwort und die ähnlichste zuerst."""
        # Reine Vektorsuche, weil nur die Kosinus-Ähnlichkeit sagt, WIE gut etwas passt.
        # Die RRF-Punkte der Hybridsuche verraten nur die Reihenfolge.
        hits = self.retriever.search(topic, filters, limit=SEARCH_LIMIT, mode="dense", rerank=False).hits
        hits = [hit for hit in hits if is_task(hit.chunk)]
        if not hits or hits[0].score < self.settings.min_score:
            return []
        # Mehrere Treffer können zur selben Aufgabe gehören. dict behält die Reihenfolge der Suche.
        tasks: dict[str, Chunk] = {}
        for hit in hits:
            if hit.score >= RELATIVE_SIMILARITY * hits[0].score:
                first = self.section_of(hit.chunk)[0]
                tasks[first.id] = first
        return list(tasks.values())

    def get(self, task_id: str) -> QuizTask:
        chunk = self.retriever.find_chunk(task_id)
        if chunk is None or not is_task(chunk):
            raise TutorError("Diese Aufgabe gibt es nicht mehr. Bitte ziehe eine neue.", code="not_found")
        return QuizTask(self.section_of(chunk), self.find_solution(chunk, self.solutions_by_number()))

    def grade(self, task: QuizTask, answer: str) -> Grade:
        solution = join_chunks(task.solution) if task.solution else None
        reply = self.ollama.complete(grade_messages(task.text, answer, solution), Grade.model_json_schema())
        try:
            grade = Grade.model_validate_json(reply)
        except ValidationError:
            # Ohne "from": Die Meldung von Pydantic enthält die Antwort des Modells.
            raise TutorError(
                "Die Bewertung hat nicht geklappt. Versuche es noch einmal.", code="model_error"
            ) from None
        return Grade(
            correct=[guard_text(remark) for remark in grade.correct],
            missing=[guard_text(remark) for remark in grade.missing],
            percent=grade.percent,
            hint=guard_text(grade.hint),
        )

    def section_of(self, chunk: Chunk) -> list[Chunk]:
        """Holt die vollständige Aufgabe, auch wenn sie auf mehrere Chunks verteilt ist."""
        return [
            other
            for other in self.retriever.chunks
            if other.file == chunk.file and other.section == chunk.section
        ]

    def solutions_by_number(self) -> dict[int, list[Chunk]]:
        solutions = defaultdict(list)
        for chunk in self.retriever.chunks:
            if chunk.meta.kind == "loesung" and chunk.task is not None:
                solutions[chunk.task].append(chunk)
        return solutions

    def find_solution(self, task: Chunk, solutions: dict[int, list[Chunk]]) -> list[Chunk]:
        """Sucht die Lösung: in derselben Datei, dann im selben Ordner, dann über die Angaben zur Prüfung."""
        candidates = solutions.get(task.task, [])
        same_file = [
            chunk for chunk in candidates if chunk.file == task.file and chunk.section > task.section
        ]
        if same_file:
            return self.usable(self.section_of(same_file[0]))

        others = [chunk for chunk in candidates if chunk.file != task.file]
        same_folder = [chunk for chunk in others if pair_key(chunk.file) == pair_key(task.file)]
        if same_folder:
            return self.usable(self.section_of(same_folder[0]))

        same_exam = [chunk for chunk in others if is_same_exam(task, chunk)]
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


def is_task(chunk: Chunk) -> bool:
    return chunk.task is not None and chunk.meta.kind != "loesung"


@lru_cache(maxsize=10_000)
def pair_key(file: str) -> tuple[str, ...]:
    """Gleich für Aufgaben- und Lösungsdatei einer Prüfung.

    ap1/2023/aufgaben.pdf und ap1/2023/loesungen.pdf ergeben dasselbe, ebenso uml-uebung.pdf und
    uml-uebung-loesung.pdf im selben Ordner oder ein Unterordner loesungen/.
    """
    path = PurePosixPath(spell_out_umlauts(file).lower())
    folders = [folder for folder in path.parent.parts if folder not in TASK_FOLDERS]
    words = [word for word in re.split(r"[-_. ]+", path.stem) if word and word not in TASK_WORDS]
    return (*folders, "/", *words)


def is_same_exam(task: Chunk, solution: Chunk) -> bool:
    """Teil und Jahr müssen bekannt sein, alle Angaben samt Beruf gleich. Lieber keine Lösung als die falsche."""
    a, b = task.meta, solution.meta
    if a.part is None or a.year is None:
        return False
    return (a.beruf, a.part, a.year, a.season, a.paper) == (b.beruf, b.part, b.year, b.season, b.paper)
