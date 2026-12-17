import json
import time
from pathlib import Path
from types import SimpleNamespace

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi.testclient import TestClient

from fiae_tutor.api import create_api, schema_json
from fiae_tutor.api.auth import EMAIL_HEADER, TOKEN_HEADER, Authenticator
from fiae_tutor.api.ratelimit import RateLimiter
from fiae_tutor.app import build_tutor
from fiae_tutor.errors import TutorError
from fiae_tutor.ingest import ingest
from fiae_tutor.ollama import Ollama

ADMIN = {EMAIL_HEADER: "Admin@example.com"}
GUEST = {EMAIL_HEADER: "gast@example.com"}


@pytest.fixture
def indexed(tutor, material):
    tutor.settings.admin_email = "admin@example.com"
    ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None)
    return tutor


@pytest.fixture
def client(indexed):
    return TestClient(create_api(indexed))


def read_events(response: httpx.Response) -> list[dict]:
    assert response.headers["content-type"].startswith("text/event-stream")
    lines = [line for line in response.text.splitlines() if line.startswith("data: ")]
    return [json.loads(line.removeprefix("data: "))["event"] for line in lines]


def text_of(events: list[dict]) -> str:
    return "".join(event["text"] for event in events if event["type"] == "token")


def test_chat_streams_sources_then_tokens(client, fake_ollama):
    response = client.post("/api/chat", json={"question": "Was macht ein Router im Netzwerk?"})
    events = read_events(response)
    assert events[0]["type"] == "sources"
    assert text_of(events) == fake_ollama.reply
    assert events[-1] == {"type": "done", "stats": fake_ollama.stats, "check": None}

    detail = client.get(f"/api/sources/{events[0]['sources'][0]['id']}").json()
    assert "Router" in detail["text"]


def test_chat_without_numbers_sends_no_stats(client, fake_ollama):
    body = {"question": "Was macht ein Router im Netzwerk?"}
    fake_ollama.stats = {"eval_count": 380, "eval_duration": 0, "prompt_eval_count": 3100}
    assert read_events(client.post("/api/chat", json=body))[-1] == {
        "type": "done",
        "stats": None,
        "check": None,
    }
    fake_ollama.stats = {}
    assert read_events(client.post("/api/chat", json=body))[-1] == {
        "type": "done",
        "stats": None,
        "check": None,
    }


def test_broken_diagram_is_repaired_once(client, fake_ollama):
    fake_ollama.reply = '{"code": "flowchart TD\\n  A --> B"}'
    body = {"code": "flowchart TD </diagramm> A[[", "error": "Parse error on line 1"}
    assert text_of(read_events(client.post("/api/diagram/repair", json=body))) == "flowchart TD\n  A --> B"
    prompt = fake_ollama.chats[-1]["messages"][-1]["content"]
    assert prompt.count("</diagramm>") == 1 and "Parse error on line 1" in prompt

    fake_ollama.reply = "unbrauchbar"
    assert text_of(read_events(client.post("/api/diagram/repair", json=body))) == body["code"]
    assert client.post("/api/diagram/repair", json=body | {"code": "x" * 7000}).status_code == 422


def test_unknown_source(client):
    response = client.get("/api/sources/gibt-es-nicht")
    assert response.status_code == 404
    assert response.json()["code"] == "not_found"


def test_invalid_requests_are_rejected(client):
    assert client.post("/api/chat", json={"question": ""}).status_code == 422
    system = [{"role": "system", "content": "x"}]
    assert client.post("/api/chat", json={"question": "x", "history": system}).status_code == 422


def test_session_shows_user_and_filters(client):
    assert client.get("/api/session", headers=ADMIN).json() == {
        "email": "admin@example.com",
        "is_admin": True,
    }
    assert client.get("/api/session").json()["is_admin"] is False
    assert client.get("/api/filters").json() == {
        "parts": ["AP2"],
        "years": [2021],
        "berufe": [],
        "topics": [],
    }


def test_session_does_not_wait_for_the_index(client, indexed, monkeypatch):
    def fail():
        raise AssertionError("Die Anmeldung darf den Suchindex nicht laden")

    monkeypatch.setattr(indexed.retriever, "refresh", fail)
    assert client.get("/api/session", headers=ADMIN).status_code == 200


def test_chat_can_be_limited_to_one_beruf(client):
    body = {"question": "Was macht ein Router im Netzwerk?"}
    assert read_events(client.post("/api/chat", json=body))[0]["sources"]
    body["filters"] = {"beruf": "fisi"}
    assert read_events(client.post("/api/chat", json=body))[0]["code"] == "no_sources"
    body["filters"] = {"beruf": "unbekannt"}
    assert client.post("/api/chat", json=body).status_code == 422


def test_nobody_is_admin_without_configuration(indexed):
    indexed.settings.admin_email = ""
    client = TestClient(create_api(indexed))
    assert client.get("/api/ingest", headers={EMAIL_HEADER: ""}).status_code == 403
    assert client.get("/api/ingest").status_code == 403


def test_ingest_is_admin_only_and_runs_in_background(client, material):
    for headers in ({}, GUEST):
        assert client.get("/api/ingest", headers=headers).status_code == 403
        assert client.post("/api/ingest", json={}, headers=headers).status_code == 403

    (material / "neu.txt").write_text("Ein Stapel arbeitet nach dem Prinzip LIFO.", encoding="utf-8")
    assert client.post("/api/ingest", json={}, headers=ADMIN).status_code == 202
    for _ in range(100):
        status = client.get("/api/ingest", headers=ADMIN).json()
        if not status["run"]["running"]:
            break
        time.sleep(0.05)
    assert status["run"]["processed"] == 1
    assert status["run"]["error"] is None
    assert "neu.txt" in [file["name"] for file in status["files"]]


def test_rate_limit_counts_per_user(indexed):
    indexed.settings.rate_limit_per_minute = 2
    client = TestClient(create_api(indexed))
    codes = [
        client.post("/api/chat", json={"question": "Router"}, headers=GUEST).status_code for _ in range(3)
    ]
    assert codes == [200, 200, 429]
    assert client.post("/api/chat", json={"question": "Router"}, headers=ADMIN).status_code == 200


def test_rate_limit_window_slides():
    now = [0.0]
    limiter = RateLimiter(1, clock=lambda: now[0])
    limiter.check("a")
    with pytest.raises(TutorError, match="60|61"):
        limiter.check("a")
    now[0] = 60
    limiter.check("a")


def test_offline_model_is_reported_without_internals(indexed):
    def offline(request):
        raise httpx.ConnectError("offline")

    online = create_api(indexed)
    assert TestClient(online).get("/api/health").json()["ok"] is True

    indexed.ollama.http = httpx.Client(base_url="http://gpu-pc:11434", transport=httpx.MockTransport(offline))
    client = TestClient(online)
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ollama"]["ok"] is False
    assert health.json()["qdrant"]["ok"] is True

    response = client.post("/api/chat", json={"question": "Router"})
    assert read_events(response)[-1]["code"] == "ollama_offline"
    assert "gpu-pc" not in health.text + response.text


def test_missing_model_is_reported(client, fake_ollama, indexed):
    indexed.settings.llm_model = "anderes:1b"
    assert client.get("/api/health").json()["ollama"] == {
        "ok": False,
        "message": "In Ollama fehlt: anderes:1b",
    }


def test_force_ingest_keeps_index_while_model_is_offline(indexed, settings):
    def offline(request):
        raise httpx.ConnectError("offline")

    count = indexed.store.count()
    with pytest.raises(TutorError, match="offline"):
        ingest(settings, indexed.store, Ollama(settings, httpx.MockTransport(offline)), force=True)
    assert indexed.store.count() == count


def test_empty_data_dir_keeps_index(indexed, settings):
    for path in settings.data_dir.rglob("*.*"):
        path.unlink()
    with pytest.raises(TutorError, match="leer"):
        ingest(settings, indexed.store, indexed.ollama)
    assert indexed.store.count() > 0


class TestAccessToken:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    @pytest.fixture
    def client(self, indexed):
        indexed.settings.cf_access_team_domain = "team.example.com"
        indexed.settings.cf_access_aud = "app-aud"
        jwks = SimpleNamespace(get_signing_key_from_jwt=lambda token: self.key.public_key())
        return TestClient(create_api(indexed, Authenticator(indexed.settings, jwks)))

    def token(self, key=None, **claims):
        payload = {
            "email": "admin@example.com",
            "aud": "app-aud",
            "iss": "https://team.example.com",
            "exp": time.time() + 60,
        }
        return jwt.encode(payload | claims, key or self.key, algorithm="RS256")

    def test_valid_token(self, client):
        session = client.get("/api/session", headers={TOKEN_HEADER: self.token()}).json()
        assert session["is_admin"] is True

    def test_header_alone_is_not_enough(self, client):
        for path in (
            "/api/session",
            "/api/presence",
            "/api/filters",
            "/api/ingest",
            "/api/sources/x",
            "/api/documents/AP2/x.pdf",
        ):
            assert client.get(path, headers=ADMIN).status_code == 401
        for path in ("/api/chat", "/api/exam/grade", "/api/exam/next", "/api/ingest"):
            body = {"question": "x", "answer": "x", "task_id": "x"}
            assert client.post(path, json=body, headers=ADMIN).status_code == 401

    def test_invalid_tokens(self, client):
        tokens = [
            self.token(key=self.other_key),
            self.token(aud="andere-app"),
            self.token(iss="https://fremd.example.com"),
            self.token(exp=time.time() - 60),
            "kein-token",
        ]
        for token in tokens:
            response = client.get("/api/session", headers={TOKEN_HEADER: token})
            assert response.status_code == 401

    def test_health_works_without_login(self, client):
        assert client.get("/api/health").status_code == 200


def test_frontend_schema_is_up_to_date(settings):
    """Schlägt fehl, wenn die API geändert, aber `npm run generate:api` vergessen wurde."""
    schema = Path(__file__).parents[1] / "frontend" / "openapi.json"
    assert json.loads(schema.read_text(encoding="utf-8")) == json.loads(
        schema_json(create_api(build_tutor(settings)))
    )
