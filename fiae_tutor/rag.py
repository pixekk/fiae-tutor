"""Schritt 5 der Pipeline: Retrieval und Sprachmodell zu einer belegten Antwort verbinden."""

from collections.abc import Iterator
from dataclasses import dataclass, field

from .config import Settings
from .models import Chunk, Filters
from .ollama import Message, Ollama, TokenStats
from .prompts import NO_ANSWER, answer_messages, rewrite_messages
from .retrieval import Retriever

# Verlauf kürzen, damit im Kontextfenster (LLM_NUM_CTX) genug Platz für die Quellen bleibt.
HISTORY_LIMIT = 6
HISTORY_CHARS = 1000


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
        history = [
            {"role": message["role"], "content": message["content"][:HISTORY_CHARS]}
            for message in (history or [])[-HISTORY_LIMIT:]
        ]
        # "Und wie ist das bei UDP?" findet allein nichts Brauchbares. Für die Suche muss die
        # Frage deshalb erst ohne den Verlauf verständlich werden.
        query = question
        if history:
            query = self.ollama.complete(rewrite_messages(question, history)).strip() or question

        result = self.retriever.search(query, filters)
        similarity = result.best_similarity
        # Ist schon der beste Treffer zu unähnlich, wird das Modell gar nicht erst gefragt.
        # Ohne passenden Kontext könnte es nur raten.
        if not result.hits or (similarity is not None and similarity < self.settings.min_score):
            return Answer(query, [], iter([NO_ANSWER]))

        sources = [hit.chunk for hit in result.hits]
        stats = TokenStats()
        tokens = self.ollama.stream(answer_messages(question, sources, history), stats=stats)
        return Answer(query, sources, tokens, stats)
