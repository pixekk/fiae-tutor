"""Misst, ob das Retrieval die richtige Quelle findet. Das Sprachmodell wird dabei nicht bewertet."""

from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, ValidationError

from .config import Beruf, RetrievalMode
from .errors import TutorError
from .models import Chunk, Filters
from .retrieval import Retriever


class ExpectedSource(BaseModel):
    file: str
    page: int | None = None

    def matches(self, chunk: Chunk) -> bool:
        if not fnmatch(chunk.file.lower(), self.file.lower()):
            return False
        return self.page is None or (chunk.page is not None and chunk.page <= self.page <= chunk.page_end)


class EvalQuestion(BaseModel):
    question: str
    expected: list[ExpectedSource] = Field(min_length=1)
    part: str | None = None
    year: int | None = None
    beruf: Beruf | None = None


class EvalFile(BaseModel):
    questions: list[EvalQuestion] = Field(min_length=1)


@dataclass
class EvalResult:
    question: EvalQuestion
    rank: int | None
    found: list[Chunk]


def load_questions(path: Path) -> list[EvalQuestion]:
    if not path.exists():
        raise TutorError(
            f"{path} nicht gefunden. Kopiere eval.example.yaml dorthin und trage deine Fragen ein."
        )
    try:
        return EvalFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8"))).questions
    except (yaml.YAMLError, ValidationError) as error:
        raise TutorError(f"{path} ist ungültig: {error}") from error


def evaluate(
    retriever: Retriever, questions: list[EvalQuestion], limit: int, mode: RetrievalMode, rerank: bool
) -> list[EvalResult]:
    results = []
    for question in questions:
        filters = Filters(part=question.part, year=question.year, beruf=question.beruf)
        hits = retriever.search(question.question, filters, limit=limit, mode=mode, rerank=rerank).hits
        chunks = [hit.chunk for hit in hits]
        ranks = (
            rank
            for rank, chunk in enumerate(chunks, start=1)
            if any(expected.matches(chunk) for expected in question.expected)
        )
        results.append(EvalResult(question, next(ranks, None), chunks))
    return results


def hit_rate(results: list[EvalResult], k: int) -> float:
    """Anteil der Fragen, bei denen die richtige Quelle unter den ersten k Treffern ist."""
    return sum(result.rank is not None and result.rank <= k for result in results) / len(results)


def mean_reciprocal_rank(results: list[EvalResult]) -> float:
    """Platz 1 zählt 1, Platz 2 zählt 1/2, Platz 3 zählt 1/3 und nicht gefunden zählt 0."""
    return sum(1 / result.rank for result in results if result.rank) / len(results)
