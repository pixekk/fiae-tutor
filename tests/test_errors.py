"""Fehlercodes mit Wartezeit und der Modellstatus für die Ampel."""

import httpx
import pytest
from fastapi.testclient import TestClient
from test_presence import ANNA, BEN

from fiae_tutor.api import create_api, routes
from fiae_tutor.api.schemas import ErrorEvent
from fiae_tutor.ingest import ingest
from fiae_tutor.ollama import Ollama

QUESTION = {"question": "Was macht ein Router im Netzwerk?"}


@pytest.fixture
def api(tutor, material):
    ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None)
    return create_api(tutor)


def last_event(response) -> str:
    return response.text.strip().split("\n\n")[-1]


@pytest.mark.parametrize(
    ("cause", "code"),
    [
        (httpx.ConnectError("x"), "ollama_offline"),
        (httpx.ConnectTimeout("x"), "ollama_offline"),
        (httpx.ReadTimeout("x"), "timeout"),
    ],
)
def test_offline_and_timeout_have_their_own_codes(api, tutor, cause, code):
    def fail(request):
        raise cause

    tutor.rag.ollama = Ollama(tutor.settings, httpx.MockTransport(fail))
    response = TestClient(api).post("/api/chat", json={"question": "Erkläre Router", "thorough": True})
    assert f'"code":"{code}"' in last_event(response)


def test_question_without_sources(api):
    response = TestClient(api).post("/api/chat", json={"question": "Kuchenrezept Schokolade"})
    assert '"code":"no_sources"' in last_event(response)
    assert "Dazu steht nichts in den Unterlagen." in last_event(response)


def test_rate_limit_says_when_to_retry(tutor, material):
    tutor.settings.rate_limit_per_minute = 1
    client = TestClient(create_api(tutor))
    client.post("/api/chat", json=QUESTION)
    response = client.post("/api/chat", json=QUESTION)
    body = response.json()
    assert (response.status_code, body["code"]) == (429, "rate_limited")
    assert 0 < body["retry_after"] <= 61
    assert response.headers["retry-after"] == str(body["retry_after"])
    assert str(body["retry_after"]) in body["message"]


def test_full_queue_says_when_to_retry(api):
    api.state.queue.max_waiting = 0
    api.state.queue.enter("anna@example.com")
    response = TestClient(api).post("/api/chat", json=QUESTION, headers=BEN)
    assert response.status_code == 429
    assert response.json()["code"] == "queue_full"
    assert response.json()["retry_after"] == 60


def test_other_errors_have_no_waiting_time(api):
    client = TestClient(api)
    response = client.get("/api/sources/gibt-es-nicht", headers=ANNA)
    assert response.json()["retry_after"] is None
    assert "retry-after" not in response.headers
    assert ErrorEvent(code="error", message="x").retry_after is None


def test_health_status(api, tutor, monkeypatch):
    client = TestClient(api)

    def status() -> str:
        return client.get("/api/health").json()["status"]

    assert status() == "ready"
    running = api.state.queue.enter("anna")
    assert status() == "ready"
    waiting = api.state.queue.enter("ben")
    assert status() == "waiting"
    api.state.queue.leave(waiting)
    api.state.queue.leave(running)

    monkeypatch.setattr(routes, "SLOW_SECONDS", -1)
    assert status() == "slow"

    def offline(request):
        raise httpx.ConnectError("offline")

    tutor.ollama = Ollama(tutor.settings, httpx.MockTransport(offline))
    assert status() == "offline"
