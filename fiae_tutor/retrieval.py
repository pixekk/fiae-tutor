"""Schritt 4 der Pipeline: zu einer Frage die passendsten Chunks finden."""

import json
import re
import threading
from collections import defaultdict
from dataclasses import dataclass, replace
from itertools import chain, zip_longest

from .bm25 import BM25, tokenize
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
SOLUTION_SLOTS = 3
EXAMPLE_SLOTS = 2
EXAMPLE_WORD = re.compile(r"-?beispiel\w*|\bzeig(?:e|st|t)?\b", re.IGNORECASE)
CODE_WISH = re.compile(
    r"\b(?:zeig|gib|gebe|schreib|erstell|brauch|möchte|will)\w*\b.*"
    r"(?:code|programm|\bklasse|funktion|methode|abfrage|skript|algorithmus)\b",
    re.IGNORECASE | re.DOTALL,
)
OWN_EXAMPLE_WORD = re.compile(r"beispiel|\bdemo|\b(?:aus|be)?füll|\bkonkret", re.IGNORECASE)
SOLUTION_WORD = re.compile(
    r"\b(?:mu\w{1,3}er-?|beispiel-?|prüfungs-?|aufgaben-?)?l(?:ö|oe|o)s{1,2}(?:unn?g|ugn?|nu?g)\w*",
    re.IGNORECASE,
)
CODE = re.compile(
    r"(?i:\bselect\b[\s\S]+?\bfrom\b|\bjoin\s+\w+(?:\s+(?:as\s+)?\w+)?\s+on\b|\bcreate\s+table\b|\binsert\s+into\b)"
    r"|\bENDE (?:WENN|FÜR|SOLANGE)\b|\b(?:public|private|protected|class|def|function) \w+\s*[({<]|```"
)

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

    def search_solutions(
        self, query: str, filters: Filters | None = None, vector: list[float] | None = None
    ) -> list[Chunk]:
        """Sucht getrennt in den Lösungen. Code mit einem Stichwort der Frage kommt zuerst."""
        self.refresh()
        filters = filters or Filters()
        solutions = replace(filters, kind="loesung")
        mode = self.settings.retrieval_mode
        term = topic_of(query)
        dense = self.store.search(vector, self.settings.candidates, solutions) if vector else []
        dense = [hit for hit in dense if hit.score >= self.settings.min_score]
        keywords = self.search_keywords(term, self.settings.candidates, solutions) if mode != "dense" else []
        code = [hit for hit in self.search_keywords(term, len(self.chunks), filters) if is_code(hit.chunk)]
        chunks = [hit.chunk for hit in code + combine(dense, keywords, mode)]
        return sorted(chunks, key=lambda chunk: chunk.meta.kind != "loesung")

    def solutions_of_matching_tasks(self, query: str, filters: Filters | None = None) -> list[Chunk]:
        """Lösungen nennen das Thema oft nicht selbst. Es steht dann nur in der Aufgabe dazu."""
        tasks = self.search_keywords(topic_of(query), len(self.chunks), filters or Filters())
        return self.linked_solutions([hit.chunk for hit in tasks])

    def linked_solutions(self, chunks: list[Chunk]) -> list[Chunk]:
        """Die Lösungen zu den Aufgaben unter den Treffern: gleiche Prüfung, gleiche Aufgabennummer."""
        solutions = defaultdict(list)
        for chunk in self.chunks:
            if chunk.meta.kind == "loesung" and chunk.task is not None:
                solutions[task_key(chunk)].append(chunk)
        tasks = dict.fromkeys(
            task_key(chunk) for chunk in chunks if chunk.meta.kind != "loesung" and chunk.task is not None
        )
        return in_turn([solutions[key] for key in tasks if key in solutions])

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


def wants_example(question: str) -> bool:
    return bool(EXAMPLE_WORD.search(question))


def wants_own_example(question: str) -> bool:
    return bool(OWN_EXAMPLE_WORD.search(question) or CODE_WISH.search(question))


def wants_solution(question: str) -> bool:
    return bool(SOLUTION_WORD.search(question))


def topic_of(question: str) -> str:
    return EXAMPLE_WORD.sub(" ", SOLUTION_WORD.sub(" ", question))


def code_examples(question: str, sources: list[Chunk]) -> list[int]:
    """Nummern der Quellen mit Code, der ein Wort der Frage enthält."""
    words = set(tokenize(topic_of(question)))
    return [
        number
        for number, chunk in enumerate(sources, start=1)
        if is_code(chunk) and words & set(tokenize(chunk.text))
    ]


def is_code(chunk: Chunk) -> bool:
    return bool(CODE.search(chunk.text))


def combine(dense: list[Hit], keywords: list[Hit], mode: RetrievalMode) -> list[Hit]:
    if mode == "hybrid":
        return fuse([dense, keywords])
    return dense or keywords


def task_key(chunk: Chunk) -> tuple:
    return pair_key(chunk.file), chunk.task


def in_turn(groups: list[list[Chunk]]) -> list[Chunk]:
    """Reihum aus jeder Gruppe, jede Textstelle höchstens einmal."""
    chunks = chain.from_iterable(zip_longest(*groups))
    return list({chunk.id: chunk for chunk in chunks if chunk}.values())


def make_room(sources: list[Chunk], solutions: list[Chunk], limit: int) -> list[Chunk]:
    """Ersetzt die schwächsten Treffer durch Lösungen. Aufgaben, deren Lösung dabei ist, bleiben stehen."""
    found = {chunk.id for chunk in sources}
    extra = [chunk for chunk in solutions if chunk.id not in found]
    solved = {task_key(chunk) for chunk in solutions}
    chosen = {chunk.id for chunk in solutions}
    ranks = range(len(sources))
    by_need = sorted(
        ranks,
        key=lambda rank: (sources[rank].id not in chosen and task_key(sources[rank]) not in solved, rank),
    )
    kept = sorted(by_need[: max(0, limit - len(extra))])
    return [sources[rank] for rank in kept] + extra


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
