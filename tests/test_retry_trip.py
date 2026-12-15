from uuid import uuid4

from fastapi.testclient import TestClient

from app import api, graph
from app.main import app
from app.services.llm import heuristic_trip_patch
from app.services.llm_errors import LLMProviderError


def test_retry_resumes_failed_intake_and_does_not_replay_when_already_waiting(monkeypatch):
    thread = uuid4()
    monkeypatch.setattr(api, "uuid4", lambda: thread)
    calls = []

    def parse(text, current):
        calls.append(text)
        if len(calls) == 1:
            raise LLMProviderError("Gemini tạm thời không sẵn sàng.", status_code=503)
        return heuristic_trip_patch(text, current)

    monkeypatch.setattr(graph, "parse_trip_request", parse)
    with TestClient(app) as client:
        original = "Tôi muốn đi Phú Quốc."
        failed = client.post("/api/trips/start", json={"message": original})
        assert failed.status_code == 503
        retried = client.post(f"/api/trips/{thread}/retry")
        assert retried.status_code == 200
        body = retried.json()
        assert body["thread_id"] == str(thread)
        assert body["state"]["raw_request"] == original
        assert body["interrupt"]["kind"] == "clarification"
        assert calls == [original, original]
        assert client.post(f"/api/trips/{thread}/retry").status_code == 200
        assert len(calls) == 2


def test_retry_requires_ownership(monkeypatch):
    from types import SimpleNamespace

    from app.config import settings
    from app.services import database

    monkeypatch.setattr(settings, "public_demo", True)
    monkeypatch.setattr(database, "enabled", lambda: True)

    async def reserve():
        return True

    monkeypatch.setattr(database, "reserve_public_action", reserve)

    async def snapshot(*args, **kwargs):
        return SimpleNamespace(values={"user_id": "another-owner"}, interrupts=())

    monkeypatch.setattr(api.travel_graph, "aget_state", snapshot)
    client = TestClient(app, headers={"X-Visitor-ID": str(uuid4())})
    assert client.post("/api/trips/private/retry").status_code == 404


def test_retry_revision_keeps_trip_choices_and_does_not_search_flights_again(monkeypatch):
    from app.mcp.providers.mock import search_flights_mock, search_hotels_mock, search_places_mock
    from app.services.llm import heuristic_revision

    searched = []

    async def flights(request, **kwargs):
        searched.append("flights")
        return search_flights_mock(
            origin=request.origin,
            destination=request.destination,
            departure_date=request.departure_date,
            return_date=request.return_date,
            adults=request.travelers,
        )

    async def hotels(request, **kwargs):
        searched.append("hotels")
        return search_hotels_mock(
            destination=request.destination,
            check_in_date=request.departure_date,
            check_out_date=request.return_date,
            adults=request.travelers,
            max_price=None,
        )

    async def places(request, **kwargs):
        return search_places_mock(destination=request.destination)

    calls = []

    def revise(text, current):
        calls.append(text)
        if len(calls) == 1:
            raise LLMProviderError("Gemini unavailable", status_code=503)
        return heuristic_revision(text)

    monkeypatch.setattr(graph, "search_flights", flights)
    monkeypatch.setattr(graph, "search_hotels", hotels)
    monkeypatch.setattr(graph, "search_places", places)
    monkeypatch.setattr(graph, "parse_revision", revise)
    with TestClient(app) as client:
        body = client.post(
            "/api/trips/start",
            json={
                "message": (
                    "Từ TP.HCM đến Đà Nẵng từ 2099-01-13 đến 2099-01-16, "
                    "2 người, ngân sách 20 triệu."
                )
            },
        ).json()
        thread = body["thread_id"]
        original = body["state"]["trip_plan"]
        message = "Ngày 2 thư thả hơn, giữ nguyên chuyến bay và khách sạn."
        failed = client.post(
            f"/api/trips/{thread}/resume", json={"action": "revise", "message": message}
        )
        assert failed.status_code == 503
        result = client.post(f"/api/trips/{thread}/retry")
        assert result.status_code == 200
        retried = result.json()
        assert retried["interrupt"]["kind"] == "plan_review"
        assert retried["state"]["trip_plan"]["selected_flight_id"] == original["selected_flight_id"]
        assert retried["state"]["trip_plan"]["selected_hotel_id"] == original["selected_hotel_id"]
        assert calls == [message, message]
        assert searched == ["flights", "hotels"]
