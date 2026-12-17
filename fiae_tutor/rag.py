"""Schritt 5 der Pipeline: Retrieval und Sprachmodell zu einer belegten Antwort verbinden."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .bm25 import is_term_question
from .checking import CheckResult, check_answer
from .config import Settings
from .errors import TutorError
from .guard import guard_stream, guard_text
from .intent import REFUSAL, detect_intent, fixed_reply
from .models import Chunk, Filters, SearchResult
from .ollama import Message, Ollama, TokenStats
from .prompts import NO_ANSWER, answer_messages, rewrite_messages, split_messages
from .retrieval import (
    EXAMPLE_SLOTS,
    SOLUTION_SLOTS,
    Retriever,
    code_examples,
    fuse,
    in_turn,
    make_room,
    wants_example,
)

logger = logging.getLogger(__name__)

# Verlauf kürzen, damit im Kontextfenster (LLM_NUM_CTX) genug Platz für die Quellen bleibt.
HISTORY_LIMIT = 6
HISTORY_CHARS = 1000

TIP = "Formuliere die Frage konkreter."
TIP_WITH_FILTERS = "Formuliere die Frage konkreter oder entferne Filter."

Step = Literal["subquestions", "sources", "check"]
MAX_SUBQUESTIONS = 3


class Subquestions(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=MAX_SUBQUESTIONS)


@dataclass
class Answer:
    query: str
    sources: list[Chunk]
    tokens: Iterator[str]
    # Erst vollständig, wenn tokens komplett gelesen ist.
    stats: TokenStats = field(default_factory=TokenStats)
    check: CheckResult | None = None


class RagPipeline:
    def __init__(self, settings: Settings, retriever: Retriever, ollama: Ollama):
        self.settings = settings
        self.retriever = retriever
        self.ollama = ollama

    def ask(
        self,
        question: str,
        history: list[Message] | None = None,
        filters: Filters | None = None,
        thorough: bool = False,
    ) -> Answer:
        *_, answer = self.run(question, history, filters, thorough)
        return answer

    def run(
        self,
        question: str,
        history: list[Message] | None = None,
        filters: Filters | None = None,
        thorough: bool = False,
    ) -> Iterator[Step | Answer]:
        """Liefert zuletzt die Antwort, im Modus „Gründlich“ davor die Arbeitsschritte."""
        intent = detect_intent(question, self.ollama, is_follow_up=bool(history))
        reply = fixed_reply(intent, question, self.settings.about_text)
        if reply:
            yield Answer(question, [], iter([reply]))
            return

        tip = TIP_WITH_FILTERS if filters and filters.active() else TIP
        history = [
            {"role": message["role"], "content": message["content"][:HISTORY_CHARS]}
            for message in (history or [])[-HISTORY_LIMIT:]
        ]
        # "Und wie ist das bei UDP?" findet allein nichts Brauchbares. Für die Suche muss die
        # Frage deshalb erst ohne den Verlauf verständlich werden.
        query = question
        if history:
            query = self.ollama.complete(rewrite_messages(question, history)).strip() or question

        queries = [query]
        if thorough:
            yield "subquestions"
            queries = self.split_question(query)
            yield "sources"
        sources = self.find_sources(queries, question, filters, rerank=False if thorough else None)
        if not sources:
            raise TutorError(f"{NO_ANSWER} {tip}", code="no_sources")

        stats = TokenStats()
        tokens = self.ollama.stream(
            answer_messages(question, sources, history, code_examples(question, sources)), stats=stats
        )
        if not thorough:
            yield Answer(query, sources, add_tip(guard_stream(tokens), tip), stats)
            return
        yield "check"
        answer = Answer(query, sources, iter(()), stats)
        answer.tokens = self.draft_and_check(answer, tokens, tip)
        yield answer

    def split_question(self, query: str) -> list[str]:
        reply = self.ollama.complete(split_messages(query), Subquestions.model_json_schema())
        try:
            questions = Subquestions.model_validate_json(reply).questions
        except ValidationError:
            return [query]
        return list(dict.fromkeys(question.strip() for question in questions if question.strip())) or [query]

    def draft_and_check(self, answer: Answer, tokens: Iterator[str], tip: str) -> Iterator[str]:
        draft = guard_text("".join(tokens)).strip()
        if draft == NO_ANSWER:
            yield f"{NO_ANSWER} {tip}"
        elif draft == REFUSAL:
            yield draft
        else:
            text, answer.check = check_answer(draft, answer.sources, self.ollama)
            yield text

    def find_sources(
        self, queries: list[str], question: str, filters: Filters | None, rerank: bool | None
    ) -> list[Chunk]:
        vectors = self.retriever.embed_queries([*queries, question])

        def search(query: str) -> SearchResult:
            return self.retriever.search(query, filters, rerank=rerank, vector=vectors.get(query))

        results = [search(query) for query in queries]
        if not any(self.is_similar(result) for result in results):
            fallback = search(question) if question not in queries else None
            logger.warning(
                "Schwache Treffer. Suchfrage: %s. Originalfrage: %s. MIN_SCORE: %s",
                ", ".join(describe_scores(result) for result in results),
                describe_scores(fallback) if fallback else "identisch",
                self.settings.min_score,
            )
            if fallback:
                results.append(fallback)

        usable = [result for result in results if self.is_similar(result) or result.best_keyword_score]
        sources = [hit.chunk for hit in fuse([result.hits for result in usable])[: self.settings.top_k]]
        is_example = any(wants_example(text) for text in (question, *queries))
        searched = []
        if sources and (is_example or any(is_term_question(query) for query in queries)):
            searched = in_turn(
                [self.retriever.search_solutions(query, filters, vectors.get(query)) for query in queries]
            )
        examples = searched[:EXAMPLE_SLOTS] if is_example else []
        solutions = in_turn([[*examples, *self.retriever.linked_solutions(sources), *searched]])
        return make_room(sources, solutions[:SOLUTION_SLOTS], self.settings.top_k)

    def is_similar(self, result: SearchResult) -> bool:
        similarity = result.best_similarity
        return bool(result.hits) and (similarity is None or similarity >= self.settings.min_score)


def describe_scores(result: SearchResult) -> str:
    return f"Kosinus {result.best_similarity or 0:.3f}, BM25 {result.best_keyword_score or 0:.2f}"


def add_tip(tokens: Iterator[str], tip: str) -> Iterator[str]:
    """Hängt den Tipp an, wenn das Modell trotz Treffern nichts Passendes in den Quellen findet."""
    text = ""
    for token in tokens:
        text += token
        yield token
    if text.strip() == NO_ANSWER:
        yield f" {tip}"
