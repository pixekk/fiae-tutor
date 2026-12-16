"""Schritt 3 der Pipeline: Vektoren und Metadaten in Qdrant speichern und durchsuchen."""

from collections.abc import Callable
from functools import wraps

from qdrant_client import QdrantClient
from qdrant_client.http.exceptions import ResponseHandlingException
from qdrant_client.models import (
    Distance,
    FieldCondition,
    Filter,
    FilterSelector,
    MatchValue,
    PointStruct,
    VectorParams,
)

from .config import Settings
from .errors import TutorError
from .models import Chunk, Filters, Hit

UPSERT_BATCH = 64


def explain_connection_errors(method: Callable) -> Callable:
    @wraps(method)
    def wrapper(self, *args, **kwargs):
        try:
            return method(self, *args, **kwargs)
        except ResponseHandlingException as error:
            raise TutorError(
                "Die Vektordatenbank Qdrant ist nicht erreichbar.",
                code="store_offline",
                detail=f"{self.url}: {error}",
            ) from error

    return wrapper


class VectorStore:
    def __init__(self, settings: Settings):
        self.url = settings.qdrant_url
        self.collection = settings.qdrant_collection
        # Ohne "http" läuft Qdrant eingebettet: ":memory:" oder ein Ordnerpfad. Praktisch für Tests.
        if self.url.startswith("http"):
            self.client = QdrantClient(url=self.url, timeout=30, check_compatibility=False)
        elif self.url == ":memory:":
            self.client = QdrantClient(":memory:")
        else:
            self.client = QdrantClient(path=self.url)

    @explain_connection_errors
    def count(self) -> int:
        if not self.client.collection_exists(self.collection):
            return 0
        return self.client.count(self.collection).count

    @explain_connection_errors
    def reset(self) -> None:
        self.client.delete_collection(self.collection)

    @explain_connection_errors
    def add(self, chunks: list[Chunk], vectors: list[list[float]]) -> None:
        if not self.client.collection_exists(self.collection):
            # Kosinus vergleicht nur die Richtung der Vektoren, nicht ihre Länge.
            params = VectorParams(size=len(vectors[0]), distance=Distance.COSINE)
            self.client.create_collection(self.collection, vectors_config=params)
        points = [
            PointStruct(id=chunk.id, vector=vector, payload=chunk.to_payload())
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        for start in range(0, len(points), UPSERT_BATCH):
            self.client.upsert(self.collection, points[start : start + UPSERT_BATCH], wait=True)

    @explain_connection_errors
    def delete_file(self, file: str) -> None:
        if self.client.collection_exists(self.collection):
            selector = FilterSelector(filter=build_filter({"file": file}))
            self.client.delete(self.collection, selector, wait=True)

    @explain_connection_errors
    def search(self, vector: list[float], limit: int, filters: Filters) -> list[Hit]:
        result = self.client.query_points(
            self.collection, query=vector, limit=limit, query_filter=build_filter(filters.active())
        )
        return [Hit(Chunk.from_payload(point.payload), point.score) for point in result.points]

    @explain_connection_errors
    def all_chunks(self) -> list[Chunk]:
        """Lädt alle Chunks, zum Beispiel für den BM25-Index oder später für Fine-Tuning-Daten."""
        if not self.client.collection_exists(self.collection):
            return []
        chunks, offset = [], None
        while True:
            points, offset = self.client.scroll(self.collection, limit=512, offset=offset)
            chunks += [Chunk.from_payload(point.payload) for point in points]
            if offset is None:
                return sorted(chunks, key=lambda chunk: (chunk.file, chunk.index))


def build_filter(conditions: dict) -> Filter:
    return Filter(
        must=[FieldCondition(key=key, match=MatchValue(value=value)) for key, value in conditions.items()]
    )
