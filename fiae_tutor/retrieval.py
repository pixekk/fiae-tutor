"""Schritt 4 der Pipeline: zu einer Frage die passendsten Chunks finden."""

import json
from collections import defaultdict

from .bm25 import BM25
from .config import RetrievalMode, Settings
from .errors import TutorError
from .models import Chunk, Filters, Hit, SearchResult
from .ollama import Ollama
from .prompts import rerank_messages
from .state import IndexState
from .store import VectorStore

# Üblicher Wert aus der Literatur. Größer heißt: Spitzenplätze zählen weniger stark.
RRF_K = 60

EMPTY_INDEX = "Der Index ist leer. Lege Unterlagen in data/ ab und starte: fiae ingest"
RANKING_SCHEMA = {
    "type": "object",
    "properties": {"ranking": {"type": "array", "items": {"type": "integer"}}},
    "required": ["ranking"],
}


class Retriever:
    def __init__(self, settings: Settings, store: VectorStore, ollama: Ollama):
        self.settings = settings
        self.store = store
        self.ollama = ollama
        self.chunks: list[Chunk] = []
        self.bm25 = BM25([])
        self.loaded_version: int | None = None

    def refresh(self) -> None:
        """Lädt den BM25-Index neu, sobald ein Ingest den Hash-Index verändert hat.

        So bemerkt die laufende Web-App neue Unterlagen ohne Neustart.
        """
        state_file = self.settings.state_file
        if not state_file.exists():
            raise TutorError(EMPTY_INDEX)
        version = state_file.stat().st_mtime_ns
        if version == self.loaded_version:
            return
        state = IndexState.load(state_file)
        if state.config["embed_model"] != self.settings.embed_model:
            raise TutorError("Das Embedding-Modell wurde gewechselt. Bitte neu einlesen: fiae ingest")
        chunks = self.store.all_chunks()
        if not chunks:
            raise TutorError(EMPTY_INDEX)
        self.bm25 = BM25([chunk.embedding_text() for chunk in chunks])
        self.chunks = chunks
        self.loaded_version = version

    def search(
        self,
        query: str,
        filters: Filters | None = None,
        limit: int | None = None,
        mode: RetrievalMode | None = None,
        rerank: bool | None = None,
    ) -> SearchResult:
        self.refresh()
        filters = filters or Filters()
        limit = limit or self.settings.top_k
        mode = mode or self.settings.retrieval_mode
        rerank = self.settings.rerank if rerank is None else rerank
        candidates = max(limit, self.settings.candidates)

        # Jede Suche holt erst mehr Kandidaten als nötig. Fusion und Reranking wählen daraus aus.
        rankings = []
        best_similarity = None
        if mode in ("dense", "hybrid"):
            dense = self.store.search(self.ollama.embed([query])[0], candidates, filters)
            best_similarity = dense[0].score if dense else None
            rankings.append(dense)
        if mode in ("bm25", "hybrid"):
            rankings.append(self.search_keywords(query, candidates, filters))

        hits = fuse(rankings) if len(rankings) > 1 else rankings[0]
        if rerank and len(hits) > 1:
            hits = self.rerank(query, hits[:candidates])
        return SearchResult(hits[:limit], best_similarity)

    def search_keywords(self, query: str, limit: int, filters: Filters) -> list[Hit]:
        hits = [Hit(self.chunks[index], score) for index, score in self.bm25.search(query)]
        return [hit for hit in hits if filters.matches(hit.chunk)][:limit]

    def rerank(self, query: str, hits: list[Hit]) -> list[Hit]:
        """Lässt das Sprachmodell die Kandidaten neu sortieren.

        Die Suche vergleicht Frage und Text nur über fertige Vektoren. Beim Reranking liest das
        Modell beide zusammen. Das ist genauer, kostet aber einen weiteren LLM-Aufruf pro Frage.
        """
        reply = self.ollama.complete(rerank_messages(query, [hit.chunk for hit in hits]), RANKING_SCHEMA)
        try:
            ranking = json.loads(reply)["ranking"]
        except (json.JSONDecodeError, KeyError):
            return hits
        chosen = [number - 1 for number in dict.fromkeys(ranking) if 1 <= number <= len(hits)]
        rest = [index for index in range(len(hits)) if index not in chosen]
        return [hits[index] for index in chosen + rest]


def fuse(rankings: list[list[Hit]]) -> list[Hit]:
    """Reciprocal Rank Fusion: verbindet mehrere Ranglisten zu einer.

    Kosinus-Ähnlichkeit (bis 1) und BM25-Punkte (nach oben offen) lassen sich nicht direkt
    addieren. RRF nutzt deshalb nur die Plätze: Wer in beiden Listen weit oben steht, gewinnt.
    """
    scores: dict[str, float] = defaultdict(float)
    chunks = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.chunk.id] += 1 / (RRF_K + rank)
            chunks[hit.chunk.id] = hit.chunk
    return sorted((Hit(chunks[key], score) for key, score in scores.items()), key=lambda hit: -hit.score)
