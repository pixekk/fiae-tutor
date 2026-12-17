"""Testumgebung ohne GPU, Ollama, Docker und echte Unterlagen.

Alle Texte sind für die Tests frei erfunden. Bitte niemals Inhalte aus data/ hierher kopieren.
"""

import json
import os
import re
import zlib
from pathlib import Path

import httpx
import pytest
from fpdf import FPDF

from fiae_tutor.app import Tutor, build_tutor
from fiae_tutor.bm25 import tokenize
from fiae_tutor.config import Settings
from fiae_tutor.ingest import ingest
from fiae_tutor.ollama import Ollama

EXAM_PAGES = (
    """Abschlussprüfung Übungsheft

1. Aufgabe (20 Punkte)
Eine Gärtnerei möchte ihre Pflanzen in einer relationalen Datenbank verwalten.
a) Entwerfen Sie Tabellen in dritter Normalform.
b) Schreiben Sie eine SQL-Abfrage für alle Pflanzen.
""",
    """2. Aufgabe (30 Punkte)
Ein Verein plant ein Netzwerk mit einem Router und einem Switch.
a) Erklären Sie den Unterschied zwischen Router und Switch.
""",
)

SOLUTION = """1. Aufgabe (20 Punkte)
Tabellen Pflanze und Standort, verbunden über einen Fremdschlüssel in der Datenbank.

2. Aufgabe (30 Punkte)
Der Router verbindet Netze, der Switch verbindet Geräte im selben Netzwerk.
"""

NOTES = """# Datensicherung

## Vollsicherung
Bei der Vollsicherung wird jedes Mal der komplette Datenbestand kopiert. """ + (
    "Das braucht viel Speicherplatz, macht die Wiederherstellung aber besonders einfach. " * 3
)


class FakeOllama:
    """Spielt die Ollama-API nach. Die Embeddings zählen Wörter: Gleiche Wörter ergeben ähnliche Vektoren."""

    def __init__(self):
        self.reply = "Erfundene Antwort [1]."
        self.stats = {"eval_count": 380, "eval_duration": 9_000_000_000, "prompt_eval_count": 3100}
        self.intent = "fachfrage"
        self.wants_example = False
        self.changes_answer = False
        self.topic = ""
        self.intent_calls: list[dict] = []
        self.embedded: list[str] = []
        self.chats: list[dict] = []
        self.calls: list[str] = []
        self.subquestions: list[str] = []
        # Antworten auf einzelne Teilfragen. Ohne Eintrag gilt reply.
        self.part_replies: dict[str, str] = {}
        self.unsupported: set[int] = set()

    def handle(self, request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else {}
        if request.url.path in ("/api/embed", "/api/chat"):
            self.calls.append(request.url.path)
        if request.url.path == "/api/embed":
            self.embedded += body["input"]
            return httpx.Response(200, json={"embeddings": [self.vector(text) for text in body["input"]]})
        if request.url.path == "/api/chat":
            reply = self.reply
            fields = body.get("format", {}).get("properties", {})
            if "intent" in fields:
                self.intent_calls.append(body)
                reply = json.dumps({"intent": self.intent, "example": self.wants_example})
            else:
                self.chats.append(body)
            if not fields:
                prompt = body["messages"][-1]["content"]
                reply = next(
                    (text for part, text in self.part_replies.items() if f"\n{part}\n" in prompt), reply
                )
            if "changes_answer" in fields:
                follow_up = {"question": self.topic, "changes_answer": self.changes_answer}
                reply = json.dumps(follow_up | {"example": self.wants_example})
            if "questions" in fields:
                reply = json.dumps({"questions": self.subquestions})
            if "verdicts" in fields:
                reply = json.dumps({"verdicts": self.verdicts(body["messages"][-1]["content"])})
            events = [{"message": {"content": character}} for character in reply]
            events.append({"message": {"content": ""}, "done": True} | self.stats)
            return httpx.Response(200, text="\n".join(json.dumps(event) for event in events))
        return httpx.Response(200, json={"models": [{"name": "gemma4:12b"}, {"name": "bge-m3:latest"}]})

    def verdicts(self, prompt: str) -> list[dict]:
        answer = prompt.split("<antwort>")[1]
        numbers = [int(number) for number in re.findall(r"^(\d+): ", answer, re.MULTILINE)]
        return [{"number": number, "supported": number not in self.unsupported} for number in numbers]

    @staticmethod
    def vector(text: str) -> list[float]:
        vector = [0.0] * 512
        for token in tokenize(text):
            vector[zlib.crc32(token.encode()) % 512] += 1
        return vector if any(vector) else [1.0] * 512


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    data_dir = tmp_path / "data"
    data_dir.mkdir()
    return Settings(
        _env_file=None,
        qdrant_url=":memory:",
        data_dir=data_dir,
        storage_dir=tmp_path / "storage",
        chunk_size=600,
        chunk_overlap=100,
        min_score=0.05,
    )


@pytest.fixture
def fake_ollama() -> FakeOllama:
    return FakeOllama()


@pytest.fixture
def tutor(settings: Settings, fake_ollama: FakeOllama) -> Tutor:
    return build_tutor(settings, Ollama(settings, httpx.MockTransport(fake_ollama.handle)))


@pytest.fixture
def material(settings: Settings) -> Path:
    write_material(settings.data_dir)
    return settings.data_dir


def write_material(data_dir: Path) -> None:
    exam_dir = data_dir / "AP2" / "2021 Sommer"
    exam_dir.mkdir(parents=True)
    write_pdf(exam_dir / "Aufgaben.pdf", *EXAM_PAGES)
    (exam_dir / "Loesungen.txt").write_text(SOLUTION, encoding="utf-8")
    (data_dir / "Datensicherung.md").write_text(NOTES, encoding="utf-8")


def write_pdf(path: Path, *pages: str) -> None:
    pdf = FPDF()
    pdf.set_font("Helvetica", size=11)
    for text in pages:
        pdf.add_page()
        if text:
            pdf.multi_cell(0, 6, text)
    pdf.output(str(path))


def add_files(tutor, files: dict[str, str]) -> None:
    for name, text in files.items():
        path = tutor.settings.data_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None)


live = pytest.mark.skipif(not os.environ.get("FIAE_LIVE_TESTS"), reason="braucht ein echtes Ollama")


@pytest.fixture
def live_tutor(settings):
    settings.min_score = 0.3
    settings.ollama_url = os.environ.get("OLLAMA_URL", settings.ollama_url)
    return build_tutor(settings)


def ask(tutor, question: str, thorough: bool) -> str:
    *_, answer = tutor.rag.run(question, thorough=thorough)
    text = "".join(answer.tokens)
    print(text)
    return text
