"""Schritt 4 der Pipeline: zu einer Frage die passendsten Chunks finden."""

import json
import threading
from collections import defaultdict
from dataclasses import dataclass, replace

from .bm25 import BM25
from .config import RetrievalMode, Settings
from .errors import TutorError
from .metadata import pair_key
from .models import Chunk, Filters, Hit, SearchResult
from .ollama import Ollama
from .prompts import rerank_messages
from .state import PIPELINE_VERSION, IndexState
from .store import VectorStore

# Üblicher Wert aus der Literatur. Größer heißt: Spitzenplätze zählen weniger stark.
RRF_K = 60
SOLUTION_SLOTS = 2

EMPTY_INDEX = "Der Index ist leer. Lege Unterlagen in data/ ab und starte: fiae ingest"
RANKING_SCHEMA = {
    "type": "object",
    "properties": {"ranking": {"type": "array", "items": {"type": "integer"}}},
    "required": ["ranking"],
}


@dataclass(frozen=True)
class KeywordIndex:
    """Chunks und BM25-Index gehören zusammen, denn BM25 liefert Positionen in der Chunk-Liste."""

    chunks: list[Chunk]
    bm25: BM25


class Retriever:
    def __init__(self, settings: Settings, store: VectorStore, ollama: Ollama):
        self.settings = settings
        self.store = store
        self.ollama = ollama
        self.index = KeywordIndex([], BM25([]))
        self.loaded_version: int | None = None
        self.refresh_lock = threading.Lock()

    @property
    def chunks(self) -> list[Chunk]:
        return self.index.chunks

    def refresh(self) -> None:
        """Lädt den BM25-Index neu, sobald ein Ingest den Hash-Index verändert hat.

        So bemerkt die laufende Web-App neue Unterlagen ohne Neustart. Die Sperre ist nötig, weil
        die API mehrere Anfragen gleichzeitig in verschiedenen Threads bearbeitet.
        """
        with self.refresh_lock:
            self.load_index()

    def load_index(self) -> None:
        state_file = self.settings.state_file
        if not state_file.exists():
            raise TutorError(EMPTY_INDEX, code="index_empty")
        version = state_file.stat().st_mtime_ns
        if version == self.loaded_version:
            return
        state = IndexState.load(state_file)
        if state.config["embed_model"] != self.settings.embed_model:
            raise TutorError(
                "Das Embedding-Modell wurde gewechselt. Bitte neu einlesen: fiae ingest",
                code="index_outdated",
            )
        if state.config["pipeline"] != PIPELINE_VERSION:
            raise TutorError(
                "Der Index stammt von einer älteren Version. Bitte neu einlesen: fiae ingest",
                code="index_outdated",
            )
        chunks = self.store.all_chunks()
        if not chunks:
            raise TutorError(EMPTY_INDEX, code="index_empty")
        self.index = KeywordIndex(chunks, BM25([chunk.embedding_text() for chunk in chunks]))
        self.loaded_version = version

    def search(
        self,
        query: str,
        filters: Filters | None = None,
        limit: int | None = None,
        mode: RetrievalMode | None = None,
        rerank: bool | None = None,
        vector: list[float] | None = None,
        with_solutions: bool = False,
    ) -> SearchResult:
        self.refresh()
        filters = filters or Filters()
        limit = limit or self.settings.top_k
        mode = mode or self.settings.retrieval_mode
        rerank = self.settings.rerank if rerank is None else rerank
        candidates = max(limit, self.settings.candidates)

        if vector is None and mode != "bm25":
            vector = self.ollama.embed([query])[0]

        # Jede Suche holt erst mehr Kandidaten als nötig. Fusion und Reranking wählen daraus aus.
        dense = self.store.search(vector, candidates, filters) if mode != "bm25" else []
        keywords = self.search_keywords(query, candidates, filters) if mode != "dense" else []
        hits = combine(dense, keywords, mode)
        if rerank and len(hits) > 1:
            hits = self.rerank(query, hits[:candidates])
        hits = hits[:limit]

        if with_solutions and filters.kind is None:
            solutions_only = replace(filters, kind="loesung")
            dense_solutions = self.store.search(vector, candidates, solutions_only) if mode != "bm25" else []
            matching = self.search_keywords(query, candidates, solutions_only) if mode != "dense" else []
            hits = reserve_slots(hits, combine(dense_solutions, matching, mode), limit)
        return SearchResult(
            hits,
            best_similarity=dense[0].score if dense else None,
            best_keyword_score=keywords[0].score if keywords else None,
        )

    def embed_queries(self, queries: list[str]) -> dict[str, list[float]]:
        self.refresh()
        if self.settings.retrieval_mode == "bm25":
            return {}
        unique = list(dict.fromkeys(queries))
        return dict(zip(unique, self.ollama.embed(unique), strict=True))

    def search_keywords(self, query: str, limit: int, filters: Filters) -> list[Hit]:
        index = self.index
        hits = [Hit(index.chunks[position], score) for position, score in index.bm25.search(query)]
        return [hit for hit in hits if filters.matches(hit.chunk)][:limit]

    def find_chunk(self, chunk_id: str) -> Chunk | None:
        self.refresh()
        return next((chunk for chunk in self.chunks if chunk.id == chunk_id), None)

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


def combine(dense: list[Hit], keywords: list[Hit], mode: RetrievalMode) -> list[Hit]:
    if mode == "hybrid":
        return fuse([dense, keywords])
    return dense or keywords


def reserve_slots(hits: list[Hit], solutions: list[Hit], limit: int) -> list[Hit]:
    found = {hit.chunk.id for hit in hits}
    free_slots = SOLUTION_SLOTS - sum(hit.chunk.meta.kind == "loesung" for hit in hits)
    tasks = {(pair_key(hit.chunk.file), hit.chunk.task) for hit in hits if hit.chunk.task}
    missing = [hit for hit in solutions if hit.chunk.id not in found]
    missing.sort(key=lambda hit: (pair_key(hit.chunk.file), hit.chunk.task) not in tasks)
    extra = missing[: max(0, free_slots)]
    return hits[: limit - len(extra)] + extra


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
