import asyncio
from types import SimpleNamespace

import httpx
import pytest

from app.mcp import client
from app.mcp.providers import serpapi
from app.services.observability import run_scope


@pytest.fixture(autouse=True)
def clean_mcp_cache():
    client.reset_cache()
    yield
    client.reset_cache()


def fake_tool(monkeypatch, invoke):
    async def tools(provider):
        return {"search": SimpleNamespace(ainvoke=invoke)}

    monkeypatch.setattr(client, "get_provider_tools", tools)


@pytest.mark.asyncio
async def test_temporary_mcp_failure_retries_and_reports_each_real_attempt(monkeypatch):
    calls = []

    async def invoke(arguments):
        calls.append(arguments)
        if len(calls) == 1:
            raise httpx.HTTPStatusError(
                "Unavailable", request=httpx.Request("POST", "https://example.test"),
                response=httpx.Response(503),
            )
        return {"local_results": [{"title": "A real result"}]}

    fake_tool(monkeypatch, invoke)
    with run_scope("mcp-retry", "test", "test") as run:
        result = await client.call_provider_tool("serpapi", "search", {})
    assert result["local_results"][0]["title"] == "A real result"
    assert len(calls) == 2
    assert [e["status"] for e in run.events if e["kind"] == "tool"] == [
        "running", "error", "running", "success",
    ]
    assert any(e["kind"] == "retry" for e in run.events)


@pytest.mark.asyncio
async def test_nested_transport_timeout_retries_but_is_bounded(monkeypatch):
    calls = []

    async def invoke(arguments):
        calls.append(arguments)
        raise ExceptionGroup("MCP session", [TimeoutError()])

    fake_tool(monkeypatch, invoke)
    with pytest.raises(ExceptionGroup):
        await client.call_provider_tool("serpapi", "search", {})
    assert len(calls) == 2


@pytest.mark.asyncio
async def test_authentication_errors_are_not_retried(monkeypatch):
    calls = []

    async def invoke(arguments):
        calls.append(arguments)
        raise httpx.HTTPStatusError(
            "Unauthorized", request=httpx.Request("POST", "https://example.test"),
            response=httpx.Response(401),
        )

    fake_tool(monkeypatch, invoke)
    with pytest.raises(httpx.HTTPStatusError):
        await client.call_provider_tool("serpapi", "search", {})
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_monthly_quota_cooldown_avoids_hammering_and_expires(monkeypatch):
    calls = []
    clock = [100.0]
    monkeypatch.setattr(client, "monotonic", lambda: clock[0], raising=False)

    async def invoke(arguments):
        calls.append(arguments)
        return [{"type": "text", "text": "You have exceeded the MONTHLY quota."}]

    fake_tool(monkeypatch, invoke)
    for _ in range(2):
        with pytest.raises(client.MCPQuotaError):
            await client.call_provider_tool("booking", "search", {})
    assert len(calls) == 1
    clock[0] += 61
    with pytest.raises(client.MCPQuotaError):
        await client.call_provider_tool("booking", "search", {})
    assert len(calls) == 2


def test_structured_quota_is_recognized_without_exposing_provider_message():
    with pytest.raises(client.MCPQuotaError) as exc:
        client._coerce_payload({
            "error": {"message": "You have exceeded the MONTHLY quota. secret"},
        })
    assert "secret" not in str(exc.value)


def test_json_text_quota_is_recognized():
    with pytest.raises(client.MCPQuotaError):
        client._coerce_payload('{"error": "You have exceeded the MONTHLY quota."}')


@pytest.mark.asyncio
async def test_fallback_counts_actual_remote_attempts_not_cooldown_skips(monkeypatch):
    from datetime import date

    from app.mcp.providers import service
    from app.mcp.providers.mock import search_hotels_mock

    monkeypatch.setattr(service.settings, "use_mock_travel_data", False)
    monkeypatch.setattr(service.settings, "rapidapi_key", "test-key")

    async def invoke(arguments):
        return [{"type": "text", "text": "You have exceeded the MONTHLY quota."}]

    async def fallback(**kwargs):
        return search_hotels_mock(**kwargs)

    async def tools(provider):
        return {"search_hotels": SimpleNamespace(ainvoke=invoke)}

    monkeypatch.setattr(client, "get_provider_tools", tools)
    monkeypatch.setattr(service, "_mock_hotels", fallback)
    arguments = dict(
        destination="Phú Quốc", check_in_date=date(2099, 1, 14),
        check_out_date=date(2099, 1, 17), adults=2, max_price=None,
    )
    with run_scope("mcp-cooldown-count", "test", "test"):
        first = await service.search_hotels(**arguments)
        second = await service.search_hotels(**arguments)
    assert first.provider_call_count == 1
    assert second.provider_call_count == 0


@pytest.mark.asyncio
async def test_cancellation_does_not_retry(monkeypatch):
    calls = []

    async def invoke(arguments):
        calls.append(arguments)
        raise asyncio.CancelledError()

    fake_tool(monkeypatch, invoke)
    with pytest.raises(asyncio.CancelledError):
        await client.call_provider_tool("serpapi", "search", {})
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_maps_search_error_tries_a_different_query_before_mock(monkeypatch):
    calls = []

    async def provider(name, tool, arguments):
        calls.append(arguments["params"])
        if len(calls) == 1:
            return {"error": "Failed to retrieve maps results"}
        return {"local_results": [{"title": "Bãi Sao", "type": "Bãi biển"}]}

    monkeypatch.setattr(serpapi.mcp_client, "call_provider_tool", provider)
    result = await serpapi.search_places_live(destination="Phú Quốc")
    assert result.source == "serpapi"
    assert result.results[0].name == "Bãi Sao"
    assert len(calls) == 3


@pytest.mark.asyncio
async def test_real_restaurants_survive_an_empty_attraction_search(monkeypatch):
    async def provider(name, tool, arguments):
        if arguments["params"]["q"].startswith("nhà hàng"):
            return {"local_results": [{"title": "Bún quậy Kiến Xây", "type": "Nhà hàng"}]}
        return {"local_results": []}

    monkeypatch.setattr(serpapi.mcp_client, "call_provider_tool", provider)
    result = await serpapi.search_places_live(destination="Phú Quốc")
    assert result.source == "serpapi"
    assert result.results[0].name == "Bún quậy Kiến Xây"
    assert result.warning
