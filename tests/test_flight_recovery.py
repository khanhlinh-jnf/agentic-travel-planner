from datetime import date

import pytest

from app.config import settings
from app.mcp.providers import serpapi as sp
from app.schemas import FlightPreferences

TRIP = dict(
    origin="TP.HCM",
    destination="Đà Nẵng",
    departure_date=date(2099, 1, 13),
    return_date=date(2099, 1, 16),
    adults=2,
    preferences=FlightPreferences(prefer_direct=True),
)
EMPTY = {"search_metadata": {"status": "Success"}, "error": "No results"}


@pytest.mark.asyncio
async def test_only_missing_leg_uses_deep_search(monkeypatch):
    calls = []

    async def search(provider, name, arguments):
        params = arguments["params"]
        calls.append(params)
        if params["type"] == "1":
            return EMPTY
        if params["departure_id"] == "DAD" and not params.get("deep_search"):
            raise sp.mcp_client.MCPEmptyResponseError("empty")
        day = params["outbound_date"]
        return {
            "best_flights": [
                {
                    "flights": [
                        {
                            "airline": "Test",
                            "departure_airport": {"time": f"{day} 07:30"},
                            "arrival_airport": {"time": f"{day} 09:00"},
                        }
                    ],
                    "price": 1000000,
                    "booking_token": "one-leg-only",
                }
            ]
        }

    monkeypatch.setattr(sp.mcp_client, "call_provider_tool", search)
    result = await sp.search_flights_live(**TRIP)
    assert len(calls) == result.provider_call_count == 4
    assert [p["departure_id"] for p in calls] == ["SGN", "SGN", "DAD", "DAD"]
    assert calls[-1] == {**calls[-2], "deep_search": "true"}
    assert all("deep_search" not in p for p in calls[:-1])
    option = result.results[0]
    assert option.fare_source == "separate_tickets"
    assert option.return_leg and option.outbound_leg and not option.booking_token


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [None, "currency", "date", "airport", "adults", "stops"])
async def test_explore_is_an_estimate_for_the_requested_trip_only(monkeypatch, invalid):
    calls = []

    async def search(provider, name, arguments):
        params = arguments["params"]
        calls.append(params)
        if params["engine"] == "google_flights":
            return EMPTY
        assert params["engine"] == "google_travel_explore"
        option = {
            "airline": "Test",
            "price": 4567000,
            "duration": 85,
            "number_of_stops": 1 if invalid == "stops" else 0,
            "departure_airport": {"id": "SGN"},
            "arrival_airport": {"id": "HAN" if invalid == "airport" else "DAD"},
        }
        return {
            "result": {
                "search_parameters": {
                    **params,
                    "currency": "USD" if invalid == "currency" else "VND",
                    "adults": 1 if invalid == "adults" else 2,
                },
                "start_date": "2099-01-13",
                "end_date": "2099-01-17" if invalid == "date" else "2099-01-16",
                "flights": [option, option],
            }
        }

    monkeypatch.setattr(sp.mcp_client, "call_provider_tool", search)
    if invalid:
        with pytest.raises(sp.InsufficientSerpApiEvidence):
            await sp.search_flights_live(**TRIP)
        return
    result = await sp.search_flights_live(**TRIP)
    assert len(calls) == result.provider_call_count == 4
    assert len(result.results) == 1
    option = result.results[0]
    assert option.source == "serpapi" and option.fare_source == "google_travel_explore"
    assert option.total_price == 4567000 and "tham khảo" in result.warning
    assert not option.return_leg and not option.outbound_leg
    assert not option.departure_time and not option.booking_token


@pytest.mark.asyncio
async def test_recovery_budget_and_remaining_initial_plan(monkeypatch):
    from app.graph import _live_search_allowed, quota

    calls = []

    async def search(provider, name, arguments):
        calls.append(arguments)
        return EMPTY

    monkeypatch.setattr(sp.mcp_client, "call_provider_tool", search)
    monkeypatch.setattr(settings, "max_external_search_calls_per_plan", 2)
    monkeypatch.setattr(settings, "use_mock_travel_data", False)
    with pytest.raises(sp.InsufficientSerpApiEvidence):
        await sp.search_flights_live(**TRIP)
    assert len(calls) == 2
    monkeypatch.setattr(quota, "total", lambda _: 2)
    for agent in ("hotel", "place"):
        state = {"active_agent": agent, "flight_options": [object()]}
        assert not _live_search_allowed(state)
        with pytest.raises(RuntimeError):
            _live_search_allowed({**state, "trip_plan": object()})
