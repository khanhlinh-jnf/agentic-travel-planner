import pytest

from app.mcp.client import _coerce_payload
from app.mcp.providers import serpapi


def test_plain_text_monthly_quota_is_an_actionable_provider_error():
    with pytest.raises(RuntimeError, match="quota tháng") as error:
        _coerce_payload(
            [
                {
                    "type": "text",
                    "text": (
                        "You have exceeded the MONTHLY quota for Requests "
                        "on your current plan, BASIC."
                    ),
                }
            ]
        )
    assert error.value.public_message == str(error.value)


def test_place_type_lists_are_supported():
    places = serpapi.normalize_places(
        {
            "local_results": [
                {
                    "title": "Bãi Sao",
                    "type": ["Bãi biển", "Điểm du lịch"],
                    "rating": 4.5,
                    "address": "Phú Quốc",
                }
            ]
        }
    )
    assert places[0].category == "Bãi biển, Điểm du lịch"


@pytest.mark.asyncio
async def test_geographic_result_is_researched_before_using_mock(monkeypatch):
    calls = []

    async def provider(name, tool, arguments):
        params = arguments["params"]
        calls.append(params)
        if len(calls) == 1:
            return {
                "place_results": {
                    "title": "Phú Quốc",
                    "type": ["Đảo"],
                    "gps_coordinates": {"latitude": 10.2, "longitude": 103.9},
                }
            }
        if len(calls) == 2:
            return {"local_results": [{"title": "Bãi Sao", "type": ["Bãi biển"], "rating": 4.5}]}
        return {"local_results": [{"title": "Quán Bún Quậy A", "type": ["Nhà hàng"]}]}

    monkeypatch.setattr(serpapi.mcp_client, "call_provider_tool", provider)
    result = await serpapi.search_places_live(destination="Phú Quốc")
    assert [p.name for p in result.results] == ["Bãi Sao", "Quán Bún Quậy A"]
    assert result.source == "serpapi"
    assert result.provider_call_count == 3
    assert calls[1]["q"] == "tourist attractions in Phú Quốc"
    assert calls[1]["ll"] == "@10.2,103.9,11z"


@pytest.mark.asyncio
async def test_hotel_quota_keeps_its_reason_in_fallback_warning(monkeypatch):
    from datetime import date

    from app.mcp.client import MCPQuotaError
    from app.mcp.providers import service
    from app.mcp.providers.mock import search_hotels_mock

    monkeypatch.setattr(service.settings, "use_mock_travel_data", False)
    monkeypatch.setattr(service.settings, "serpapi_api_key", "test-key")

    async def unavailable(**kwargs):
        raise MCPQuotaError()

    async def fallback(**kwargs):
        return search_hotels_mock(**kwargs)

    monkeypatch.setattr(service, "search_hotels_live", unavailable)
    monkeypatch.setattr(service, "_mock_hotels", fallback)
    result = await service.search_hotels(
        destination="Phú Quốc",
        check_in_date=date(2099, 1, 14),
        check_out_date=date(2099, 1, 17),
        adults=2,
        max_price=None,
    )
    assert result.source == "mock"
    assert "hết quota tháng" in result.warning
    assert "JSONDecodeError" not in result.warning
