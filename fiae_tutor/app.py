"""Baut die Bausteine zusammen. CLI, Web-UI und Eval benutzen dieselbe Zusammenstellung."""

from dataclasses import dataclass

from .config import Settings
from .ollama import Ollama
from .quiz import Quiz
from .rag import RagPipeline
from .retrieval import Retriever
from .store import VectorStore


@dataclass
class Tutor:
    settings: Settings
    store: VectorStore
    ollama: Ollama
    retriever: Retriever
    rag: RagPipeline
    quiz: Quiz


def build_tutor(settings: Settings, ollama: Ollama | None = None) -> Tutor:
    store = VectorStore(settings)
    ollama = ollama or Ollama(settings)
    retriever = Retriever(settings, store, ollama)
    return Tutor(
        settings=settings,
        store=store,
        ollama=ollama,
        retriever=retriever,
        rag=RagPipeline(settings, retriever, ollama),
        quiz=Quiz(settings, retriever, ollama),
    )
