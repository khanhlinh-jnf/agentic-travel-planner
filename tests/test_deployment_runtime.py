from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import api
from app.config import settings
from app.main import app


def test_live_search_limit_reports_error_instead_of_silent_mock(monkeypatch):
    from app.graph import _live_search_allowed
    from app.services import quota

    monkeypatch.setattr(settings, "use_mock_travel_data", False)
    monkeypatch.setattr(settings, "max_external_search_calls_per_plan", 6)
    monkeypatch.setattr(quota, "total", lambda _: 6)
    with pytest.raises(RuntimeError, match="hết lượt"):
        _live_search_allowed({"thread_id": "quota-test"})


def test_public_trip_cannot_be_read_by_another_visitor(monkeypatch):
    owner, stranger = str(uuid4()), str(uuid4())

    async def snapshot(*args, **kwargs):
        return SimpleNamespace(values={"user_id": owner, "raw_request": "private"}, interrupts=())

    monkeypatch.setattr(settings, "public_demo", True)
    monkeypatch.setattr(api.travel_graph, "aget_state", snapshot)
    response = TestClient(app).get(
        "/api/trips/private-thread", headers={"X-Visitor-ID": stranger}
    )
    assert response.status_code == 404
    assert "private\"" not in response.text


def test_public_mutation_requires_visitor_before_graph_execution(monkeypatch):
    async def forbidden(*args, **kwargs):
        pytest.fail("Unidentified request executed the graph")

    monkeypatch.setattr(settings, "public_demo", True)
    monkeypatch.setattr(api, "_execute_graph", forbidden)
    response = TestClient(app).post("/api/trips/start", json={"message": "2 people"})
    assert response.status_code == 401


@pytest.mark.asyncio
async def test_public_concurrency_slot_lasts_until_response_finishes(monkeypatch):
    import asyncio

    import httpx
    from starlette.responses import JSONResponse

    from app.services import database
    from app.services.public_demo import PublicDemoMiddleware

    entered, release = asyncio.Event(), asyncio.Event()
    reservations = []

    async def reserve():
        reservations.append(1)
        return True

    async def handler(scope, receive, send):
        if scope["method"] == "POST":
            entered.set()
            await release.wait()
        await JSONResponse({"ok": True})(scope, receive, send)

    monkeypatch.setattr(settings, "public_demo", True)
    monkeypatch.setattr(database, "enabled", lambda: True)
    monkeypatch.setattr(database, "reserve_public_action", reserve)
    application = PublicDemoMiddleware(handler)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=application), base_url="http://test",
        headers={"X-Visitor-ID": str(uuid4())},
    ) as client:
        first = asyncio.create_task(client.post("/api/trips/start"))
        await entered.wait()
        busy = await client.post("/api/trips/start")
        assert busy.status_code == 429
        assert busy.headers["retry-after"] == "15"
        assert (await client.get("/api/trips/known")).status_code == 200
        release.set()
        assert (await first).status_code == 200
        assert (await client.post("/api/trips/start")).status_code == 200
    assert len(reservations) == 2


@pytest.mark.asyncio
async def test_required_database_never_silently_falls_back_to_memory(monkeypatch):
    from app.services.database import database_runtime

    monkeypatch.setattr(settings, "database_url", "")
    monkeypatch.setattr(settings, "database_required", True)
    with pytest.raises(RuntimeError, match="DATABASE_URL"):
        async with database_runtime():
            pytest.fail("Required database was bypassed")


@pytest.mark.asyncio
async def test_visitor_bearer_token_is_not_the_exportable_owner_id(monkeypatch):
    import httpx
    from starlette.responses import JSONResponse

    from app.services.public_demo import PublicDemoMiddleware, visitor_id

    secret = str(uuid4())

    async def handler(scope, receive, send):
        await JSONResponse({"owner": visitor_id.get()})(scope, receive, send)

    monkeypatch.setattr(settings, "public_demo", True)
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=PublicDemoMiddleware(handler)), base_url="http://test",
    ) as client:
        response = await client.get("/api/trips/who", headers={"X-Visitor-ID": secret})
        assert secret not in response.text
        assert len(response.json()["owner"]) == 64
        assert (await client.get("/api/trips/who", headers={
            "X-Visitor-ID": response.json()["owner"],
        })).status_code == 401


@pytest.mark.asyncio
async def test_lookup_history_is_persisted_for_postgres_sessions(monkeypatch):
    from app.services import database
    from app.services.observability import lookup_run

    saved = []

    async def save(thread_id, record):
        saved.append((thread_id, record))

    async def operation():
        return SimpleNamespace(source="mock")

    monkeypatch.setattr(database, "save_run", save)
    await lookup_run("lookup-test", "owner", "flight_lookup", operation)
    assert len(saved) == 1
    assert saved[0][1]["action"] == "flight_lookup"
    assert saved[0][1]["status"] == "fallback"
