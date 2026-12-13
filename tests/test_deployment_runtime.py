from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import api
from app.config import settings
from app.main import app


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
