"""Schritt 5 der Pipeline: Retrieval und Sprachmodell zu einer belegten Antwort verbinden."""

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field

from .bm25 import is_term_question
from .config import Settings
from .guard import guard_stream
from .intent import detect_intent, fixed_reply
from .models import Chunk, Filters, SearchResult
from .ollama import Message, Ollama, TokenStats
from .prompts import NO_ANSWER, answer_messages, rewrite_messages
from .retrieval import Retriever, fuse

logger = logging.getLogger(__name__)

# Verlauf kürzen, damit im Kontextfenster (LLM_NUM_CTX) genug Platz für die Quellen bleibt.
HISTORY_LIMIT = 6
HISTORY_CHARS = 1000

TIP = "Formuliere die Frage konkreter."
TIP_WITH_FILTERS = "Formuliere die Frage konkreter oder entferne Filter."


@dataclass
class Answer:
    query: str
    sources: list[Chunk]
    tokens: Iterator[str]
    # Erst vollständig, wenn tokens komplett gelesen ist.
    stats: TokenStats = field(default_factory=TokenStats)


class RagPipeline:
    def __init__(self, settings: Settings, retriever: Retriever, ollama: Ollama):
        self.settings = settings
        self.retriever = retriever
        self.ollama = ollama

    def ask(
        self, question: str, history: list[Message] | None = None, filters: Filters | None = None
    ) -> Answer:
        intent = detect_intent(question, self.ollama, is_follow_up=bool(history))
        reply = fixed_reply(intent, question, self.settings.about_text)
        if reply:
            return Answer(question, [], iter([reply]))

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

        sources = self.find_sources([query], question, filters)
        if not sources:
            return Answer(query, [], iter([f"{NO_ANSWER} {tip}"]))

        stats = TokenStats()
        tokens = self.ollama.stream(answer_messages(question, sources, history), stats=stats)
        return Answer(query, sources, add_tip(guard_stream(tokens), tip), stats)

    def find_sources(self, queries: list[str], question: str, filters: Filters | None) -> list[Chunk]:
        vectors = self.retriever.embed_queries([*queries, question])

        def search(query: str) -> SearchResult:
            return self.retriever.search(
                query, filters, vector=vectors.get(query), with_solutions=is_term_question(query)
            )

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
        return [hit.chunk for hit in fuse([result.hits for result in usable])[: self.settings.top_k]]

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
