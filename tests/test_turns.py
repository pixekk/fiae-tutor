"""Faire Warteschlange: reihum nach Nutzern, eine Anfrage pro Nutzer, begrenzte Länge."""

import asyncio
import json
import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient
from test_presence import ANNA, BEN, chat_scope, post_chat_and_hang_up

from fiae_tutor.api import create_api, routes
from fiae_tutor.errors import TutorError
from fiae_tutor.ingest import ingest
from fiae_tutor.ollama import Ollama
from fiae_tutor.turns import QUEUE_FULL, REQUEST_RUNNING, FairQueue, QueuedOllama

QUESTION = {"question": "Was macht ein Router im Netzwerk?"}


@pytest.fixture
def api(tutor, material, monkeypatch):
    monkeypatch.setattr(routes, "QUEUE_UPDATE_SECONDS", 0.01)
    ingest(tutor.settings, tutor.store, tutor.ollama, log=lambda message: None)
    return create_api(tutor)


def serve_all(queue: FairQueue) -> list[str]:
    order = []
    while queue.active:
        order.append(queue.active.user)
        queue.leave(queue.active)
    return order


def wait_until(condition) -> None:
    for _ in range(300):
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("Bedingung nicht erreicht")


def test_three_users_take_turns():
    queue = FairQueue(max_waiting=8)
    for _ in range(5):
        queue.enter("anna")
    for _ in range(2):
        queue.enter("ben")
    queue.enter("carla")
    assert serve_all(queue) == ["anna", "ben", "carla", "anna", "ben", "anna", "anna", "anna"]


def test_position_follows_the_order_of_service():
    queue = FairQueue(max_waiting=8)
    active = queue.enter("anna")
    second = queue.enter("anna")
    ben = queue.enter("ben")
    carla = queue.enter("carla")
    assert [queue.position(turn) for turn in (active, ben, carla, second)] == [0, 1, 2, 3]
    queue.leave(ben)
    assert [queue.position(turn) for turn in (carla, second)] == [1, 2]
    queue.leave(active)
    assert carla.ready.is_set()
    assert queue.position(second) == 1


def test_one_request_per_user():
    queue = FairQueue(max_waiting=8)
    first = queue.admit("anna")
    waiting = queue.admit("ben")
    for user in ("anna", "ben"):
        with pytest.raises(TutorError, match=REQUEST_RUNNING):
            queue.admit(user)
    queue.leave(waiting)
    queue.admit("ben")
    queue.leave(first)
    queue.admit("anna")


def test_queue_is_limited():
    queue = FairQueue(max_waiting=2)
    active = queue.admit("anna")
    queue.admit("ben")
    queue.admit("carla")
    with pytest.raises(TutorError, match=QUEUE_FULL):
        queue.admit("dora")
    queue.leave(active)
    queue.admit("dora")


def test_limit_of_zero_still_serves_one_request():
    queue = FairQueue(max_waiting=0)
    queue.admit("anna")
    with pytest.raises(TutorError, match=QUEUE_FULL):
        queue.admit("ben")


def test_rejections_have_clear_status_codes(api, tutor):
    client = TestClient(api)
    queue = api.state.queue
    queue.patience = 0
    turn = queue.admit("anna@example.com")
    response = client.post("/api/chat", json=QUESTION, headers=ANNA)
    assert (response.status_code, response.json()["message"]) == (409, REQUEST_RUNNING)

    queue.max_waiting = 0
    response = client.post("/api/chat", json=QUESTION, headers=BEN)
    assert (response.status_code, response.json()["message"]) == (429, QUEUE_FULL)
    assert api.state.presence.busy == 0
    queue.leave(turn)
    assert client.post("/api/chat", json=QUESTION, headers=BEN).status_code == 200


def test_position_is_sent_before_the_answer(api):
    queue = api.state.queue
    first, second = queue.admit("anna"), queue.admit("carla")
    responses = []
    thread = threading.Thread(
        target=lambda: responses.append(TestClient(api).post("/api/chat", json=QUESTION, headers=BEN))
    )
    thread.start()
    wait_until(lambda: "ben@example.com" in queue.admitted)
    time.sleep(0.05)
    queue.leave(first)
    time.sleep(0.05)
    queue.leave(second)
    thread.join(timeout=10)

    lines = [line for line in responses[0].text.splitlines() if line.startswith("data: ")]
    events = [json.loads(line.removeprefix("data: "))["event"] for line in lines]
    positions = [event["position"] for event in events if event["type"] == "queue"]
    assert list(dict.fromkeys(positions)) == [2, 1, 0]
    assert events[len(positions)]["type"] == "sources"
    assert queue.active is None


def test_waiting_browser_that_hangs_up_leaves_the_queue(api):
    queue = api.state.queue
    turn = queue.admit("anna")
    asyncio.run(post_chat_and_hang_up(api, "Router", after_chunks=3))
    assert list(queue.admitted) == ["anna"]
    assert not queue.waiting
    assert api.state.presence.busy == 0
    queue.leave(turn)
    assert queue.active is None


def test_aborted_answer_frees_the_model(api, fake_ollama):
    fake_ollama.reply = "Sehr lange Antwort. " * 50
    asyncio.run(post_chat_and_hang_up(api, QUESTION["question"], after_chunks=4))
    assert api.state.queue.active is None
    assert api.state.queue.admitted == {}


@pytest.mark.parametrize("phase", ["verdicts", "questions", "draft"])
def test_hanging_up_stops_the_model_call_in_thorough_mode(api, tutor, fake_ollama, phase):
    started, hung_up = threading.Event(), threading.Event()
    sent = []
    calls = []

    class SlowReply(httpx.SyncByteStream):
        def __iter__(self):
            started.set()
            assert hung_up.wait(5)
            for number in range(1000):
                sent.append(number)
                yield b'{"message": {"content": "x"}}\n'

    def handle(request):
        fields = json.loads(request.content).get("format", {}).get("properties", {"draft": {}})
        calls.append(request.url.path)
        if request.url.path == "/api/chat" and phase in fields:
            return httpx.Response(200, stream=SlowReply())
        return fake_ollama.handle(request)

    fake_ollama.subquestions = ["Was ist ein Router?"]
    tutor.rag.ollama = Ollama(tutor.settings, httpx.MockTransport(handle))
    queue = api.state.queue

    async def hang_up_and_ask_again():
        requests = iter([{"type": "http.request", "body": body, "more_body": False}])

        async def receive():
            request = next(requests, None)
            if request:
                return request
            await asyncio.to_thread(started.wait, 5)
            return {"type": "http.disconnect"}

        async def send(message):
            pass

        async def ask_again():
            await asyncio.to_thread(started.wait, 5)
            turn = await asyncio.to_thread(queue.admit, "lokal")
            assert queue.active is not turn
            assert not queue.waits_for_others(turn)
            hung_up.set()
            assert await asyncio.to_thread(turn.ready.wait, 5)
            queue.leave(turn)

        await asyncio.gather(api(chat_scope(), receive, send), ask_again())

    body = json.dumps(QUESTION | {"thorough": True}).encode()
    asyncio.run(hang_up_and_ask_again())
    assert len(sent) < 10
    assert queue.active is None and queue.admitted == {}
    assert api.state.presence.busy == 0


def test_new_question_waits_briefly_for_the_hang_up():
    queue = FairQueue(max_waiting=8, patience=5)
    first = queue.admit("anna")
    threading.Timer(0.05, queue.abandon, [first]).start()
    second = queue.admit("anna")
    assert queue.active is first
    queue.leave(first)
    assert queue.active is second
    assert queue.admitted == {"anna": second}


def test_exam_waits_for_the_model_but_random_tasks_do_not(api, tutor, monkeypatch):
    client = TestClient(api)
    queue = api.state.queue
    queue.patience = 0
    turn = queue.admit("anna@example.com")
    body = {"allow_without_solution": True}
    task = client.post("/api/exam/next", json=body, headers=ANNA).json()
    for path, request in (
        ("/api/exam/next", body | {"keyword": "Router"}),
        ("/api/exam/grade", {"task_id": task["id"], "answer": "x"}),
    ):
        assert client.post(path, json=request, headers=ANNA).status_code == 409
    queue.leave(turn)
    assert client.post("/api/exam/next", json=body | {"keyword": "Router"}, headers=ANNA).is_success
    assert queue.active is None


def test_background_work_queues_every_single_call(tutor):
    queue = FairQueue(max_waiting=8)
    ollama = QueuedOllama(tutor.ollama, queue, "ingest")
    turn = queue.admit("anna")
    thread = threading.Thread(target=lambda: ollama.embed(["Text"]))
    thread.start()
    wait_until(lambda: queue.waiting)
    queue.leave(turn)
    thread.join(timeout=5)
    assert queue.active is None
    assert ollama.complete([{"role": "user", "content": "x"}])
    assert queue.active is None
