"""Schritt 5 der Pipeline: Retrieval und Sprachmodell zu einer belegten Antwort verbinden."""

import logging
import math
import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from itertools import chain
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .assignments import has_swapped_layers
from .bm25 import is_term_question, tokenize
from .checking import CITATION, FENCE, UNSUPPORTED, CheckResult, check_answer, split_parts
from .config import Settings
from .errors import TutorError
from .guard import drop_sentence, guard_stream, guard_text
from .intent import REFUSAL, detect_intent, fixed_reply
from .knowledge import StandardTopic, asks_for_layers, find_topics, format_layers, names_layers
from .models import Chunk, Filters, SearchResult
from .ollama import Message, Ollama, TokenStats
from .prompts import (
    GENERAL_KNOWLEDGE,
    MISSING_PART,
    NO_ANSWER,
    OWN_EXAMPLE,
    AnswerHints,
    answer_messages,
    repair_messages,
    rewrite_messages,
    split_messages,
)
from .retrieval import (
    EXAMPLE_SLOTS,
    SOLUTION_SLOTS,
    Retriever,
    code_examples,
    fuse,
    in_turn,
    make_room,
    topic_of,
    wants_example,
    wants_own_example,
    wants_solution,
)

logger = logging.getLogger(__name__)

# Verlauf kürzen, damit im Kontextfenster (LLM_NUM_CTX) genug Platz für die Quellen bleibt.
HISTORY_LIMIT = 6
HISTORY_CHARS = 1000
PREVIOUS_ANSWER_CHARS = 4000

TIP = "Formuliere die Frage konkreter."
TIP_WITH_FILTERS = "Formuliere die Frage konkreter oder entferne Filter."

DIAGRAM_BASICS_WORDS = re.compile(
    r"\b(?:zeig|zeichn|erklär|erstell|skizz|mal|grundlage|einfach|beispiel|bild|grafik|element|klasse)\w*"
    r"|\w*diagramm\w*|\b(?:aufbau|uml|er|geht|sieht|aus)\b",
    re.IGNORECASE,
)
DRAWING_WORD = re.compile(r"\b(?:bild|grafik|zeichn|skizz)|diagramm", re.IGNORECASE)

Step = Literal["subquestions", "sources", "check"]
MAX_SUBQUESTIONS = 3
LISTED_LAYERS = 3
MISSING_EXAMPLE = re.compile(
    r"\b(?:kein|nicht|fehl)\w*\b.*\bBeispiel|\bBeispiel\w*\b.*\b(?:kein|nicht|fehl)", re.IGNORECASE
)


class Subquestions(BaseModel):
    questions: list[str] = Field(min_length=1, max_length=MAX_SUBQUESTIONS)


class FollowUp(BaseModel):
    changes_answer: bool
    question: str
    example: bool


class RepairedDiagram(BaseModel):
    code: str


@dataclass
class Answer:
    query: str
    sources: list[Chunk]
    tokens: Iterator[str]
    # Erst vollständig, wenn tokens komplett gelesen ist.
    stats: TokenStats = field(default_factory=TokenStats)
    check: CheckResult | None = None


@dataclass(frozen=True)
class Task:
    """Was über eine Frage feststeht, bevor gesucht und geschrieben wird."""

    question: str
    query: str
    fallback_query: str
    filters: Filters | None
    history: list[Message]
    wants_example: bool
    # Nur gefüllt, wenn der Nutzer die letzte Antwort verändern will.
    previous_answer: str = ""

    @property
    def is_change(self) -> bool:
        return bool(self.previous_answer)

    @property
    def wants_diagram(self) -> bool:
        return bool(DRAWING_WORD.search(self.question)) or "```mermaid" in self.previous_answer

    @property
    def listed_topics(self) -> list[StandardTopic]:
        """Themen mit fester Liste. Sie steht unverändert unter der Antwort, das Modell könnte sie vertauschen."""
        texts = (self.question, self.query)
        if self.is_change:
            return []
        return [topic for topic in find_topics(*texts) if asks_for_layers(topic, *texts)]

    @property
    def tip(self) -> str:
        return TIP_WITH_FILTERS if self.filters and self.filters.active() else TIP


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
        history = history or []
        intent, is_example = detect_intent(question, self.ollama, is_follow_up=bool(history))
        reply = fixed_reply(intent, question, self.settings.about_text)
        if reply:
            yield Answer(question, [], iter([reply]))
            return

        previous_question, previous_answer = last_turn(history)
        history = [
            {"role": message["role"], "content": message["content"][:HISTORY_CHARS]}
            for message in history[-HISTORY_LIMIT:]
        ]
        # "Und wie ist das bei UDP?" findet allein nichts Brauchbares. Für die Suche muss die
        # Frage deshalb erst ohne den Verlauf verständlich werden.
        query, fallback = question, question
        is_change = False
        if history:
            follow_up = self.understand_follow_up(question, history)
            query, is_example = follow_up.question, follow_up.example
            is_change = follow_up.changes_answer and bool(previous_answer)
        if is_change:
            # Die Suche braucht das Fachthema. Im Satz "Füll es mit Demodaten" steht es nicht.
            fallback = previous_question
            history = history[:-2]
            is_example = is_example or OWN_EXAMPLE in previous_answer

        task = Task(
            question=question,
            query=query,
            fallback_query=fallback,
            filters=filters,
            history=history,
            wants_example=is_example or wants_own_example(question),
            previous_answer=previous_answer if is_change else "",
        )
        parts = [query]
        if thorough:
            if not is_change:
                yield "subquestions"
                parts = self.split_question(query)
            yield "sources"
        sources = self.find_sources(task, parts, rerank=False if thorough else None)
        if not sources and not thorough and not is_change:
            parts = self.split_question(query)
            sources = self.find_sources(task, parts, rerank=None) if len(parts) > 1 else []
        if not sources and not is_change:
            raise TutorError(f"{NO_ANSWER} {task.tip}", code="no_sources")

        answer = Answer(query, sources, iter(()))
        if thorough:
            yield "check"
            answer.tokens = self.draft_and_check(task, answer, parts)
        elif len(parts) > 1:
            answer.tokens = iter([self.answer_parts(task, answer, parts)])
        else:
            answer.tokens = self.stream_answer(task, answer)
        answer.tokens = chain(answer.tokens, self.known_lists(task, answer))
        yield answer

    def known_lists(self, task: Task, answer: Answer) -> Iterator[str]:
        if not task.listed_topics:
            return
        yield f"\n\n**{GENERAL_KNOWLEDGE}:**\n\n"
        if has_swapped_layers(answer.sources, task.listed_topics):
            yield "Die Quellen sind hier uneinheitlich und ordnen Schichten anders zu. Üblich ist:\n\n"
        yield "\n\n".join(format_layers(topic) for topic in task.listed_topics)

    def messages_for(self, task: Task, sources: list[Chunk], part: str = "") -> list[Message]:
        texts = (task.question, task.query)
        is_example = any(wants_example(text) or wants_own_example(text) for text in texts)
        topics = find_topics(part) or find_topics(*texts)
        solutions = [number for number, chunk in enumerate(sources, start=1) if chunk.meta.kind == "loesung"]
        hints = AnswerHints(
            part=part,
            code=code_examples(part or task.query, sources) if is_example and not task.is_change else [],
            solutions=solutions if any(wants_solution(text) for text in texts) else None,
            wants_example=task.wants_example,
            previous_answer=task.previous_answer,
            topics=[] if task.is_change or task.wants_diagram else [topic for topic in topics if topic.facts],
            listed_topics=task.listed_topics,
            wants_diagram=task.wants_diagram,
            is_diagram_basics=not tokenize(DIAGRAM_BASICS_WORDS.sub(" ", task.question)),
        )
        return answer_messages(task.question, sources, task.history, hints)

    def stream_answer(self, task: Task, answer: Answer) -> Iterator[str]:
        """Hält nur den Satz „Dazu steht nichts …“ zurück. Vor ihm kommt ein zweiter Versuch mit Teilfragen."""
        tokens = guard_stream(self.ollama.stream(self.messages_for(task, answer.sources), stats=answer.stats))
        if task.listed_topics:
            text = without_layers("".join(tokens), task.listed_topics)
            if not text:
                return
            tokens = iter([text])
        text = ""
        for token in tokens:
            text += token
            if not NO_ANSWER.startswith(text.strip()):
                yield from drop_sentence(chain([text], tokens), NO_ANSWER)
                return
        parts = [] if task.is_change else self.split_question(task.query)
        if len(parts) > 1:
            answer.sources = self.find_sources(task, parts, rerank=None) or answer.sources
            yield self.answer_parts(task, answer, parts)
        else:
            yield f"{NO_ANSWER} {task.tip}"

    def answer_parts(self, task: Task, answer: Answer, parts: list[str]) -> str:
        """Beantwortet jede Teilfrage einzeln. Fehlt eine in den Quellen, bleiben die anderen trotzdem stehen."""
        sections = []
        for part in parts:
            stats = TokenStats()
            tokens = self.ollama.stream(self.messages_for(task, answer.sources, part), stats=stats)
            text = guard_text("".join(tokens)).strip()
            answer.stats.add(stats)
            if text == REFUSAL:
                return REFUSAL
            sections.append("" if NO_ANSWER.startswith(text) else text.replace(NO_ANSWER, MISSING_PART))
        if not any(sections):
            return f"{NO_ANSWER} {task.tip}"
        return "\n\n".join(
            f"### {part}\n\n{text or MISSING_PART}" for part, text in zip(parts, sections, strict=True)
        )

    def understand_follow_up(self, question: str, history: list[Message]) -> FollowUp:
        reply = self.ollama.complete(rewrite_messages(question, history), FollowUp.model_json_schema())
        try:
            follow_up = FollowUp.model_validate_json(reply)
        except ValidationError:
            return FollowUp(changes_answer=False, question=question, example=False)
        follow_up.question = follow_up.question.strip() or question
        return follow_up

    def repair_diagram(self, code: str, error: str) -> str:
        reply = self.ollama.complete(repair_messages(code, error), RepairedDiagram.model_json_schema())
        try:
            return guard_text(RepairedDiagram.model_validate_json(reply).code).strip()
        except ValidationError:
            return code

    def split_question(self, query: str) -> list[str]:
        reply = self.ollama.complete(split_messages(query), Subquestions.model_json_schema())
        try:
            questions = Subquestions.model_validate_json(reply).questions
        except ValidationError:
            return [query]
        parts = list(dict.fromkeys(question.strip() for question in questions if question.strip()))
        return drop_repeated_topics(parts) or [query]

    def draft_and_check(self, task: Task, answer: Answer, parts: list[str]) -> Iterator[str]:
        draft = NO_ANSWER
        if len(parts) == 1 or task.wants_diagram or task.wants_example:
            tokens = self.ollama.stream(self.messages_for(task, answer.sources), stats=answer.stats)
            draft = guard_text("".join(tokens)).strip()
        if draft == NO_ANSWER and len(parts) > 1:
            draft = self.answer_parts(task, answer, parts)
        if task.listed_topics:
            draft = without_layers(draft, task.listed_topics)
        if draft == NO_ANSWER:
            yield f"{NO_ANSWER} {task.tip}"
        elif draft in (REFUSAL, f"{NO_ANSWER} {task.tip}"):
            yield draft
        else:
            draft = draft.replace(NO_ANSWER, "").strip()
            topics = [] if task.is_change else find_topics(task.question, *parts)
            text, answer.check = check_answer(draft, answer.sources, self.ollama, topics)
            yield text

    def find_sources(self, task: Task, queries: list[str], rerank: bool | None) -> list[Chunk]:
        filters, fallback_query = task.filters, task.fallback_query
        texts = (task.question, *queries)
        needs_code = not task.is_change and any(
            wants_example(text) or wants_own_example(text) for text in texts
        )
        needs_solutions = any(wants_solution(text) for text in texts)
        vectors = self.retriever.embed_queries([*queries, fallback_query])

        def search(query: str) -> SearchResult:
            return self.retriever.search(query, filters, rerank=rerank, vector=vectors.get(query))

        results = [search(query) for query in queries]
        if not any(self.is_similar(result) for result in results):
            fallback = search(fallback_query) if fallback_query not in queries else None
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
        searched = []
        if needs_solutions or (sources and (needs_code or any(is_term_question(query) for query in queries))):
            searched = in_turn(
                [self.retriever.search_solutions(query, filters, vectors.get(query)) for query in queries]
            )
        if needs_solutions:
            of_tasks = [self.retriever.solutions_of_matching_tasks(query, filters) for query in queries]
            found = in_turn([searched, *of_tasks, self.retriever.linked_solutions(sources)])
            solutions = [chunk for chunk in found if chunk.meta.kind == "loesung"]
            slots = max(SOLUTION_SLOTS, math.ceil(self.settings.top_k / 2))
            return make_room(sources, solutions[:slots], self.settings.top_k)
        examples = searched[:EXAMPLE_SLOTS] if needs_code else []
        solutions = in_turn([[*examples, *self.retriever.linked_solutions(sources), *searched]])
        return make_room(sources, solutions[:SOLUTION_SLOTS], self.settings.top_k)

    def is_similar(self, result: SearchResult) -> bool:
        similarity = result.best_similarity
        return bool(result.hits) and (similarity is None or similarity >= self.settings.min_score)


def without_layers(text: str, topics: list[StandardTopic]) -> str:
    """Entfernt eigene Aufzählungen der Schichten und „Beispiele fehlen“. Die geprüfte Liste folgt darunter."""
    from_sources = re.split(rf"\**{re.escape(GENERAL_KNOWLEDGE)}", text)[0]
    kept = [
        part.text
        for part in split_parts(from_sources)
        if not MISSING_EXAMPLE.search(part.text)
        and all(names_layers(topic, part.text) < LISTED_LAYERS for topic in topics)
    ]
    return "".join(kept).strip()


def drop_repeated_topics(parts: list[str]) -> list[str]:
    """„Was ist A?“ und „Beispiel für A“ sind eine Frage. „Wann A und wann B?“ bleibt neben A und B stehen."""
    words = [set(tokenize(topic_of(part))) for part in parts]
    kept = []
    for number, part in enumerate(parts):
        larger = [other for other, others in enumerate(words) if other != number and words[number] <= others]
        is_repeated = any(
            sum(topic <= words[other] for topic in words) == 2
            and (words[other] != words[number] or other < number)
            for other in larger
        )
        if not is_repeated:
            kept.append(part)
    return kept


def last_turn(history: list[Message]) -> tuple[str, str]:
    """Letzte Frage und Antwort. Die Quellennummern fliegen raus, denn die neue Suche nummeriert neu."""
    match history:
        case [*_, {"role": "user", "content": question}, {"role": "assistant", "content": answer}]:
            blocks = answer.replace(UNSUPPORTED, "").split(FENCE)
            blocks[::2] = [CITATION.sub("", text) for text in blocks[::2]]
            return question, FENCE.join(blocks)[:PREVIOUS_ANSWER_CHARS]
    return "", ""


def describe_scores(result: SearchResult) -> str:
    return f"Kosinus {result.best_similarity or 0:.3f}, BM25 {result.best_keyword_score or 0:.2f}"
