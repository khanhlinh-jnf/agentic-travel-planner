"""Real database checks. Use a dedicated TEST_DATABASE_URL, never the application's .env DB."""

import asyncio
import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services import database, observability

pytestmark = pytest.mark.skipif(
    not os.getenv("TEST_DATABASE_URL"), reason="Dedicated TEST_DATABASE_URL not configured"
)


@pytest.fixture
def postgres(monkeypatch):
    monkeypatch.setattr(settings, "database_url", os.environ["TEST_DATABASE_URL"])
    monkeypatch.setattr(settings, "database_required", True)
    monkeypatch.setattr(settings, "public_demo", True)
    monkeypatch.setattr(settings, "demo_daily_action_limit", 1000)


def test_plan_review_restores_after_pool_shutdown_and_remains_editable(postgres):
    owner = {"X-Visitor-ID": str(uuid4())}
    stranger = {"X-Visitor-ID": str(uuid4())}
    with TestClient(app, headers=owner) as client:
        assert client.get("/api/capabilities").json()["trip_persistence"] == "postgres"
        created = client.post("/api/trips/start", json={
            "message": "Tôi muốn đi từ TP.HCM đến Đà Nẵng từ 2099-10-15 đến 2099-10-17, "
                       "2 người, ngân sách 20 triệu VND, thích biển."
        })
        assert created.status_code == 200, created.text
        original = created.json()
        thread_id = original["thread_id"]
        assert original["interrupt"]["kind"] == "plan_review"
        assert len(original["messages"]) == 2
        assert original["observability"]["runs"]
        assert owner["X-Visitor-ID"] not in created.text
        flight = original["state"]["flight_options"][0]
        lookup = client.post(f"/api/trips/{thread_id}/flight-booking-options", json={
            "option_id": flight["id"],
        })
        assert lookup.status_code == 200, lookup.text
        original = client.get(f"/api/trips/{thread_id}").json()
        assert original["observability"]["runs"][-1]["action"] == "flight_lookup"
    assert not database.enabled()
    observability._history.pop(thread_id, None)
    with TestClient(app, headers=owner) as restarted:
        restored = restarted.get(f"/api/trips/{thread_id}")
        assert restored.status_code == 200, restored.text
        assert restored.json()["state"]["trip_plan"] == original["state"]["trip_plan"]
        assert restored.json()["observability"]["runs"] == original["observability"]["runs"]
        assert restored.json()["messages"] == original["messages"]
        assert restarted.get(f"/api/trips/{thread_id}", headers=stranger).status_code == 404
        assert not restarted.get("/api/trips", headers=stranger).json()["trips"]
        assert restarted.get("/api/trips").json()["trips"][0]["id"] == thread_id
        revised = restarted.post(f"/api/trips/{thread_id}/resume", json={
            "action": "revise", "message": "Đổi khách sạn rẻ hơn, giữ nguyên chuyến bay."
        })
        assert revised.status_code == 200, revised.text
        assert revised.json()["interrupt"]["kind"] == "plan_review"
        assert len(revised.json()["messages"]) == 4
        approved = restarted.post(f"/api/trips/{thread_id}/resume", json={"action": "approve"})
        assert approved.status_code == 200, approved.text
        assert approved.json()["status"] == "completed"
        assert restarted.delete(f"/api/trips/{thread_id}", headers=stranger).status_code == 404
        assert restarted.delete(f"/api/trips/{thread_id}").status_code == 200
        assert restarted.get(f"/api/trips/{thread_id}").status_code == 404
        assert not restarted.get("/api/trips").json()["trips"]


@pytest.mark.asyncio
async def test_daily_limit_is_atomic_across_parallel_reservations(postgres, monkeypatch):
    monkeypatch.setattr(settings, "demo_daily_action_limit", 2)
    async with database.database_runtime():
        await database.execute("DELETE FROM travel_daily_actions WHERE day = CURRENT_DATE")
        accepted = await asyncio.gather(*(database.reserve_public_action() for _ in range(12)))
        assert sum(accepted) == 2
    async with database.database_runtime():
        assert not await database.reserve_public_action()
