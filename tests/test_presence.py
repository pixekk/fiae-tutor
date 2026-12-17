"""Nutzeranzeige: Wer ist online, wie viele Anfragen laufen gerade."""

import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from fiae_tutor.api import create_api
from fiae_tutor.api.auth import EMAIL_HEADER
from fiae_tutor.api.presence import Presence
from fiae_tutor.errors import TutorError
from fiae_tutor.ingest import ingest

ANNA = {EMAIL_HEADER: "anna@example.com"}
BEN = {EMAIL_HEADER: "ben@example.com"}


@pytest.fixture
def api(tutor, material):
    ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None)
    return create_api(tutor)


def chat_scope() -> dict:
    return {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "path": "/api/chat",
        "raw_path": b"/api/chat",
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
    }


async def post_chat_and_hang_up(api, question: str, after_chunks: int) -> list[bytes]:
    """Spielt einen Browser nach, der die Verbindung mitten in der Antwort trennt."""
    body = json.dumps({"question": question}).encode()
    requests = iter([{"type": "http.request", "body": body, "more_body": False}])
    gone = asyncio.Event()
    chunks = []

    async def receive():
        request = next(requests, None)
        if request:
            return request
        await gone.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.body":
            chunks.append(message["body"])
        if len(chunks) >= after_chunks:
            gone.set()
            await asyncio.sleep(0.01)

    await api(chat_scope(), receive, send)
    return chunks


def test_online_expires_after_60_seconds():
    now = [0.0]
    presence = Presence(clock=lambda: now[0])
    presence.heartbeat("anna")
    now[0] = 30
    presence.heartbeat("ben")
    now[0] = 59
    assert presence.online() == 2
    now[0] = 60
    assert presence.online() == 1
    now[0] = 90
    assert presence.online() == 0


def test_several_tabs_count_once_and_only_numbers_are_sent(api):
    client = TestClient(api)
    client.get("/api/presence", headers=ANNA)
    client.get("/api/presence", headers={EMAIL_HEADER: " Anna@Example.com "})
    assert client.get("/api/presence", headers=ANNA).json() == {"online": 1, "busy": 0}
    assert client.get("/api/presence", headers=BEN).json() == {"online": 2, "busy": 0}


def test_chat_counts_as_busy_until_it_ends(api, tutor, monkeypatch):
    seen = []
    run = tutor.rag.run

    def spy(*args):
        seen.append(api.state.presence.busy)
        return run(*args)

    monkeypatch.setattr(tutor.rag, "run", spy)
    TestClient(api).post("/api/chat", json={"question": "Router"})
    assert seen == [1]
    assert api.state.presence.busy == 0


def test_exam_requests_count_as_busy_even_if_they_fail(api, tutor, monkeypatch):
    seen = []

    def fail(*args):
        seen.append(api.state.presence.busy)
        raise TutorError("Ollama hat die Antwort abgebrochen.", code="model_error")

    client = TestClient(api)
    body = {"allow_without_solution": True}
    task = client.post("/api/exam/next", json=body).json()
    monkeypatch.setattr(tutor.quiz, "draw", fail)
    monkeypatch.setattr(tutor.quiz, "grade", fail)
    assert client.post("/api/exam/next", json=body).status_code == 502
    assert client.post("/api/exam/grade", json={"task_id": task["id"], "answer": "x"}).status_code == 502
    assert seen == [1, 1]
    assert api.state.presence.busy == 0


@pytest.mark.parametrize("after_chunks", [1, 4])
def test_busy_drops_when_the_browser_hangs_up(api, fake_ollama, after_chunks):
    fake_ollama.reply = "Sehr lange Antwort. " * 50
    chunks = asyncio.run(post_chat_and_hang_up(api, "Was macht ein Router im Netzwerk?", after_chunks))
    assert len(chunks) < 50
    assert api.state.presence.busy == 0


def test_busy_drops_after_an_error(api, tutor, monkeypatch):
    def fail(*args):
        raise ValueError

    monkeypatch.setattr(tutor.rag, "run", fail)
    TestClient(api).post("/api/chat", json={"question": "Router"})
    assert api.state.presence.busy == 0
