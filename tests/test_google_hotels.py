from copy import deepcopy
from datetime import date
from importlib import import_module

import pytest

from app.mcp.providers import service
from app.services.observability import run_scope

DATES = dict(check_in_date=date(2099, 1, 14), check_out_date=date(2099, 1, 17))
SEARCH = dict(destination="Phú Quốc", adults=2, max_price=None, **DATES)


def payload():
    return {
        "search_parameters": {"currency": "VND"},
        "properties": [{
            "name": "A sourced hotel", "property_token": "public-property-id",
            "rate_per_night": {"extracted_lowest": 900_000,
                               "extracted_after_taxes_fees": 1_000_000},
            "total_rate": {"extracted_lowest": 2_700_000,
                           "extracted_after_taxes_fees": 3_000_000},
            "overall_rating": 4.6, "reviews": 123,
            "hotel_class": "Khách sạn 4 sao", "extracted_hotel_class": 4,
            "address": "1 Test Street, Phú Quốc",
            "amenities": ["Wi-Fi", "Pool"],
            "images": [{"thumbnail": "https://images.example/hotel.jpg"}],
            "link": "https://hotel.example/",
        }],
    }


def test_google_hotel_prices_ratings_images_and_public_identity_are_preserved():
    google = import_module("app.mcp.providers.google_hotels")
    hotel = google.normalize_hotels(payload(), destination="Phú Quốc", **DATES)[0]
    assert hotel.source == "serpapi"
    assert hotel.nightly_price == 1_000_000
    assert hotel.total_price == 3_000_000
    assert hotel.nights == 3
    assert hotel.rating == 4.6 and hotel.rating_scale == 5
    assert hotel.stars == 4 and hotel.review_count == 123
    assert hotel.image_url == "https://images.example/hotel.jpg"
    assert hotel.source_url == "https://hotel.example/"
    assert hotel.property_token == "public-property-id"
    changed_order = payload()
    changed_order["properties"].insert(0, {"name": "Unpriced property"})
    assert google.normalize_hotels(changed_order, destination="Phú Quốc", **DATES)[0].id == hotel.id


def test_google_hotels_rejects_wrong_currency_and_does_not_invent_prices():
    google = import_module("app.mcp.providers.google_hotels")
    wrong = payload()
    wrong["search_parameters"]["currency"] = "USD"
    with pytest.raises(google.InsufficientHotelEvidence):
        google.normalize_hotels(wrong, destination="Phú Quốc", **DATES)
    empty = payload()
    empty["properties"][0].pop("rate_per_night")
    empty["properties"][0].pop("total_rate")
    assert google.normalize_hotels(empty, destination="Phú Quốc", **DATES) == []


def test_hotel_total_only_is_spread_over_nights_without_multiplying_by_guests():
    google = import_module("app.mcp.providers.google_hotels")
    data = payload()
    data["properties"][0].pop("rate_per_night")
    hotel = google.normalize_hotels(data, destination="Phú Quốc", **DATES)[0]
    assert hotel.nightly_price == 1_000_000
    assert hotel.total_price == 3_000_000


@pytest.mark.asyncio
async def test_search_uses_serpapi_vnd_dates_and_budget_without_booking_credentials(monkeypatch):
    google = import_module("app.mcp.providers.google_hotels")
    google.reset_cache()
    calls = []

    async def provider(provider, tool, arguments):
        calls.append((provider, tool, arguments))
        return payload()

    monkeypatch.setattr(google.mcp_client, "call_provider_tool", provider)
    monkeypatch.setattr(service.settings, "use_mock_travel_data", False)
    monkeypatch.setattr(service.settings, "serpapi_api_key", "test-google-key")
    monkeypatch.setattr(service.settings, "rapidapi_key", "")
    result = await service.search_hotels(**{**SEARCH, "max_price": 1_200_000})
    assert result.source == "serpapi"
    assert len(calls) == 1 and calls[0][:2] == ("serpapi", "search")
    params = calls[0][2]["params"]
    assert params["engine"] == "google_hotels"
    assert params["currency"] == "VND" and params["adults"] == 2
    assert params["check_in_date"] == "2099-01-14"
    assert params["check_out_date"] == "2099-01-17"
    assert params["max_price"] == 1_200_000
    google.reset_cache()


@pytest.mark.asyncio
async def test_successful_search_cache_is_exact_short_lived_and_does_not_share_mutable_results(
    monkeypatch,
):
    google = import_module("app.mcp.providers.google_hotels")
    google.reset_cache()
    calls = []
    clock = [100.0]
    monkeypatch.setattr(google, "monotonic", lambda: clock[0])
    monkeypatch.setattr(google.settings, "hotel_search_cache_ttl", 300)

    async def provider(*args):
        calls.append(args)
        return payload()

    monkeypatch.setattr(google.mcp_client, "call_provider_tool", provider)
    first = await google.search_hotels_live(**SEARCH)
    first.results[0].name = "A caller edit"
    with run_scope("hotel-cache", "test", "test") as run:
        second = await google.search_hotels_live(**SEARCH)
    assert second.results[0].name == "A sourced hotel"
    assert second.results[0].observed_at == first.results[0].observed_at
    assert second.provider_call_count == 0
    assert any(e["kind"] == "cache" for e in run.events)
    assert not any(e["kind"] == "tool" for e in run.events)
    assert len(calls) == 1
    await google.search_hotels_live(**{**SEARCH, "adults": 3})
    assert len(calls) == 2
    clock[0] += 301
    await google.search_hotels_live(**SEARCH)
    assert len(calls) == 3
    google.reset_cache()


@pytest.mark.asyncio
async def test_failure_is_not_cached_and_later_search_can_recover(monkeypatch):
    google = import_module("app.mcp.providers.google_hotels")
    google.reset_cache()
    calls = []

    async def provider(*args):
        calls.append(args)
        return {"error": "Unavailable"} if len(calls) == 1 else payload()

    monkeypatch.setattr(google.mcp_client, "call_provider_tool", provider)
    with pytest.raises(google.InsufficientHotelEvidence):
        await google.search_hotels_live(**SEARCH)
    assert (await google.search_hotels_live(**SEARCH)).source == "serpapi"
    assert len(calls) == 2
    google.reset_cache()


@pytest.mark.asyncio
async def test_detail_refreshes_exact_property_and_keeps_original_option_id(monkeypatch):
    google = import_module("app.mcp.providers.google_hotels")
    original = google.normalize_hotels(payload(), destination="Phú Quốc", **DATES)[0]
    calls = []

    async def provider(provider, tool, arguments):
        calls.append(arguments["params"])
        detail = deepcopy(payload()["properties"][0])
        return {"search_parameters": {"currency": "VND"}, **detail}

    monkeypatch.setattr(google.mcp_client, "call_provider_tool", provider)
    monkeypatch.setattr(service.settings, "use_mock_travel_data", False)
    monkeypatch.setattr(service.settings, "serpapi_api_key", "test-google-key")
    result = await service.get_hotel_detail(hotel=original, **{k: v for k, v in SEARCH.items()
                                                           if k != "max_price"})
    assert result.source == "serpapi" and result.hotel.id == original.id
    assert calls[0]["property_token"] == "public-property-id"
    assert calls[0]["no_cache"] is True


@pytest.mark.asyncio
async def test_failed_detail_keeps_the_same_hotel_instead_of_a_mock_replacement(monkeypatch):
    google = import_module("app.mcp.providers.google_hotels")
    original = google.normalize_hotels(payload(), destination="Phú Quốc", **DATES)[0]

    async def unavailable(*args, **kwargs):
        raise TimeoutError()

    monkeypatch.setattr(service.settings, "use_mock_travel_data", False)
    monkeypatch.setattr(service.settings, "serpapi_api_key", "test-google-key")
    monkeypatch.setattr(google.mcp_client, "call_provider_tool", unavailable)
    result = await service.get_hotel_detail(hotel=original, **{k: v for k, v in SEARCH.items()
                                                           if k != "max_price"})
    assert result.source == "serpapi" and result.hotel == original
    assert result.warning and "giữ" in result.warning.lower()


def test_ranking_compares_google_and_legacy_ratings_on_the_same_scale():
    from app.agents.specialists import rank_hotels
    from app.schemas import HotelOption, HotelPreferences, TripRequest

    legacy = HotelOption(id="old", name="Legacy", destination="Phú Quốc", nightly_price=800_000,
                         nights=3, total_price=2_400_000, source="booking", rating=7.0)
    google = legacy.model_copy(update={"id": "new", "source": "serpapi", "rating": 4.5,
                                       "rating_scale": 5, "nightly_price": 1_000_000})
    result = rank_hotels([legacy, google], TripRequest(
        hotel_preferences=HotelPreferences(min_rating=8.0),
    ))
    assert result[0].id == "new"


@pytest.mark.asyncio
async def test_tool_progress_identifies_google_hotels_and_the_real_mcp_tool(monkeypatch):
    from types import SimpleNamespace

    from app.mcp import client

    async def invoke(arguments):
        return payload()

    async def tools(provider):
        return {"search": SimpleNamespace(ainvoke=invoke)}

    monkeypatch.setattr(client, "get_provider_tools", tools)
    with run_scope("hotel-engine", "test", "test") as run:
        await client.call_provider_tool(
            "serpapi", "search", {"params": {"engine": "google_hotels"}},
        )
    events = [e for e in run.events if e["kind"] == "tool"]
    assert [e["actor"] for e in events] == ["serpapi.search", "serpapi.search"]
    assert all(e.get("engine") == "google_hotels" for e in events)


def test_detail_at_search_limit_returns_the_original_snapshot_without_a_paid_lookup(monkeypatch):
    from types import SimpleNamespace

    from fastapi.testclient import TestClient

    from app import api
    from app.main import app
    from app.schemas import TripRequest
    from app.services import quota

    google = import_module("app.mcp.providers.google_hotels")
    hotel = google.normalize_hotels(payload(), destination="Phú Quốc", **DATES)[0]

    async def snapshot(*args, **kwargs):
        return SimpleNamespace(values={
            "trip_request": TripRequest(
                destination="Phú Quốc", departure_date=DATES["check_in_date"],
                return_date=DATES["check_out_date"], travelers=2,
            ),
            "hotel_options": [hotel], "user_id": "test",
        })

    async def forbidden(*args, **kwargs):
        pytest.fail("A quota-limited lookup called an external provider")

    monkeypatch.setattr(api.travel_graph, "aget_state", snapshot)
    monkeypatch.setattr(google.mcp_client, "call_provider_tool", forbidden)
    monkeypatch.setattr(service.settings, "use_mock_travel_data", False)
    monkeypatch.setattr(
        quota, "total", lambda _: service.settings.max_external_search_calls_per_plan,
    )
    with TestClient(app) as client:
        response = client.post("/api/trips/quota-test/hotel-details", json={"option_id": hotel.id})
    assert response.status_code == 200
    result = response.json()
    assert result["source"] == "serpapi"
    assert result["hotel"]["id"] == hotel.id
    assert result["hotel"]["observed_at"] == hotel.model_dump(mode="json")["observed_at"]
    assert "hết lượt" in result["warning"].lower()
    assert result["provider_call_count"] == 0
