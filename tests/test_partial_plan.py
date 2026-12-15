from datetime import date

import pytest

from app.graph import planner_agent_node
from app.mcp.providers.mock import search_flights_mock, search_hotels_mock, search_places_mock
from app.schemas import TripRequest
from app.services import llm
from app.services.llm_errors import LLMProviderError
from app.services.observability import run_scope


@pytest.mark.asyncio
async def test_quota_at_final_planner_returns_reviewable_plan_with_existing_results(monkeypatch):
    start, end = date(2099, 1, 13), date(2099, 1, 16)
    request = TripRequest(
        origin="TP.HCM",
        destination="Đà Nẵng",
        departure_date=start,
        return_date=end,
        duration_days=4,
        travelers=2,
        total_budget=20_000_000,
    )
    flights = search_flights_mock(
        origin=request.origin,
        destination=request.destination,
        departure_date=start,
        return_date=end,
        adults=2,
    ).results
    flights = [f.model_copy(update={"source": "serpapi"}) for f in flights]
    hotels = search_hotels_mock(
        destination=request.destination,
        check_in_date=start,
        check_out_date=end,
        adults=2,
        max_price=None,
    ).results
    places = search_places_mock(destination=request.destination).results
    monkeypatch.setattr(llm, "_use_offline_fallback", lambda: False)

    def quota(*args, **kwargs):
        raise LLMProviderError("Gemini quota", status_code=429)

    monkeypatch.setattr(llm, "_managed_parse", quota)
    with run_scope("partial-plan", "test", "start") as run:
        command = await planner_agent_node(
            {
                "trip_request": request,
                "flight_options": flights,
                "hotel_options": hotels,
                "place_options": places,
                "warnings": ["Booking MCP lỗi; đang dùng khách sạn mô phỏng."],
            }
        )
        assert command.goto == "review"
        plan = command.update["trip_plan"]
        assert plan.recommended_flight == flights[0]
        assert plan.recommended_hotel == hotels[0]
        assert len(plan.itinerary) == 4
        assert plan.budget.flight == flights[0].total_price
        assert any("429" in warning for warning in plan.warnings)
        assert any("Booking" in warning for warning in plan.warnings)
        assert any(event["status"] == "fallback" for event in run.events)
        assert run.summary()["mcp_tool_calls"] == 0
