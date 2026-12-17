"""Dünner Client für die Ollama-HTTP-API. Mehr als zwei Endpunkte braucht RAG nicht."""

import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

import httpx

from .config import Settings
from .errors import RequestCancelled, TutorError

Message = dict[str, str]
EMBED_BATCH = 16
cancellation: ContextVar[threading.Event | None] = ContextVar("cancellation", default=None)


def stop_if_cancelled() -> None:
    event = cancellation.get()
    if event and event.is_set():
        raise RequestCancelled


@dataclass
class TokenStats:
    """Zahlen aus dem letzten Chunk einer Ollama-Antwort. None, solange sie nicht vorliegen."""

    eval_count: int | None = None
    eval_duration: int | None = None
    prompt_eval_count: int | None = None

    def read(self, event: dict) -> None:
        self.eval_count = event.get("eval_count")
        self.eval_duration = event.get("eval_duration")
        self.prompt_eval_count = event.get("prompt_eval_count")

    def add(self, other: "TokenStats") -> None:
        self.eval_count = (self.eval_count or 0) + (other.eval_count or 0)
        self.eval_duration = (self.eval_duration or 0) + (other.eval_duration or 0)
        self.prompt_eval_count = max(self.prompt_eval_count or 0, other.prompt_eval_count or 0)

    @property
    def is_complete(self) -> bool:
        return bool(self.eval_count and self.eval_duration and self.prompt_eval_count)


class Ollama:
    def __init__(self, settings: Settings, transport: httpx.BaseTransport | None = None):
        self.settings = settings
        # Langes Lese-Timeout: Beim ersten Aufruf muss Ollama das Modell erst in den VRAM laden.
        timeout = httpx.Timeout(5, read=300)
        self.http = httpx.Client(base_url=settings.ollama_url, timeout=timeout, transport=transport)

    def embed(self, texts: list[str]) -> list[list[float]]:
        """Wandelt Texte in Vektoren um. Ähnliche Bedeutung ergibt ähnliche Richtung im Raum."""
        vectors = []
        for start in range(0, len(texts), EMBED_BATCH):
            stop_if_cancelled()
            batch = {"model": self.settings.embed_model, "input": texts[start : start + EMBED_BATCH]}
            with self.handle_errors(self.settings.embed_model):
                response = self.http.post("/api/embed", json=batch)
                response.raise_for_status()
            vectors += response.json()["embeddings"]
        return vectors

    def stream(
        self, messages: list[Message], schema: dict | None = None, stats: TokenStats | None = None
    ) -> Iterator[str]:
        """Liefert die Antwort Stück für Stück. Mit schema erzwingt Ollama gültiges JSON.

        stats wird gefüllt, sobald der letzte Chunk da ist.
        """
        body = {
            "model": self.settings.llm_model,
            "messages": messages,
            "stream": True,
            "think": self.settings.llm_think,
            "options": {
                # Ohne num_ctx nutzt Ollama einen kleinen Standardwert und schneidet lange
                # Prompts stillschweigend ab. Dann fehlen dem Modell Quellen.
                "num_ctx": self.settings.llm_num_ctx,
                "temperature": self.settings.llm_temperature,
            },
        }
        if schema:
            body["format"] = schema
        stop_if_cancelled()
        with (
            self.handle_errors(self.settings.llm_model),
            self.http.stream("POST", "/api/chat", json=body) as response,
        ):
            if response.is_error:
                response.read()
            response.raise_for_status()
            for line in response.iter_lines():
                stop_if_cancelled()
                event = json.loads(line)
                if "error" in event:
                    raise TutorError(
                        "Ollama hat die Antwort abgebrochen.", code="model_error", detail=event["error"]
                    )
                if content := event["message"]["content"]:
                    yield content
                if stats and event.get("done"):
                    stats.read(event)

    def complete(self, messages: list[Message], schema: dict | None = None) -> str:
        return "".join(self.stream(messages, schema))

    def installed_models(self) -> list[str]:
        with self.handle_errors(""):
            response = self.http.get("/api/tags", timeout=3)
            response.raise_for_status()
        return [model["name"] for model in response.json()["models"]]

    def missing_models(self) -> list[str]:
        installed = self.installed_models()
        required = dict.fromkeys([self.settings.llm_model, self.settings.embed_model])
        return [name for name in required if name not in installed and f"{name}:latest" not in installed]

    @contextmanager
    def handle_errors(self, model: str):
        try:
            yield
        except httpx.HTTPStatusError as error:
            if error.response.status_code == 404:
                raise TutorError(
                    f"Modell fehlt in Ollama. Bitte ausführen: ollama pull {model}", code="model_missing"
                ) from error
            raise TutorError(
                f"Ollama meldet Fehler {error.response.status_code}.",
                code="model_error",
                detail=error.response.text[:300],
            ) from error
        except (httpx.ReadTimeout, httpx.WriteTimeout, httpx.PoolTimeout) as error:
            raise TutorError(
                "Das Modell hat zu lange nicht geantwortet. Bitte versuche es noch einmal.",
                code="timeout",
                detail=f"{self.settings.ollama_url}: {error}",
            ) from error
        except httpx.HTTPError as error:
            raise TutorError(
                "Modell gerade offline. Der Rechner mit Ollama ist nicht erreichbar.",
                code="ollama_offline",
                detail=f"{self.settings.ollama_url}: {error}",
            ) from error
