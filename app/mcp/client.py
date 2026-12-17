"""MCP clients for live providers and the deterministic local fallback."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import sys
from time import monotonic
from typing import Any, Literal

import anyio
import httpx

from app.config import settings
from app.services.observability import emit, tool_span

ProviderName = Literal["mock", "serpapi", "booking"]
_cached_tools: dict[tuple[str, str], dict[str, Any]] = {}
_quota_until: dict[tuple[str, str], float] = {}


class MCPEmptyResponseError(RuntimeError):
    """A remote MCP tool completed without structured content or text."""


class MCPQuotaError(RuntimeError):
    public_message = "Nhà cung cấp đã hết quota tháng cho gói hiện tại."

    def __init__(self):
        super().__init__(self.public_message)


def _connection(provider: ProviderName) -> dict[str, Any]:
    if provider == "mock":
        return {
            "command": sys.executable,
            "args": ["-m", "app.mcp.server"],
            "cwd": str(settings.project_root),
            "transport": "stdio",
            "env": {"MOCK_TRAVEL_DATA_DIR": str(settings.mock_data_dir)},
        }
    if provider == "serpapi":
        return {
            "url": settings.serpapi_mcp_url,
            "transport": "streamable_http",
            "headers": {"Authorization": f"Bearer {settings.serpapi_api_key}"},
        }

    connection: dict[str, Any] = {
        "url": settings.booking_mcp_url,
        "transport": "streamable_http",
    }
    if settings.rapidapi_key:
        connection["headers"] = {"x-rapidapi-key": settings.rapidapi_key}
    return connection


async def get_provider_tools(provider: ProviderName) -> dict[str, Any]:
    key = _provider_key(provider)
    if key in _cached_tools:
        return _cached_tools[key]

    from langchain_mcp_adapters.client import MultiServerMCPClient

    client = MultiServerMCPClient({provider: _connection(provider)})
    tools = await client.get_tools(server_name=provider)
    _cached_tools[key] = {tool.name: tool for tool in tools}
    return _cached_tools[key]


def _provider_key(provider: ProviderName) -> tuple[str, str]:
    # Changing credentials or the gateway immediately bypasses an old cooldown.
    connection = json.dumps(_connection(provider), sort_keys=True)
    return provider, hashlib.sha256(connection.encode()).hexdigest()


def _raise_if_quota(value: Any) -> None:
    if isinstance(value, dict):
        value = value.get("message", "")
    if isinstance(value, str) and re.search(r"exceeded.*monthly.*quota", value, re.I | re.S):
        raise MCPQuotaError()


def _parse_json_text(value: str) -> Any:
    text = value.strip()
    if not text.startswith(("{", "[")):
        _raise_if_quota(text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        fenced = re.search(r"```(?:json)?\s*([\s\S]*?)```", text, re.I)
        if fenced:
            return json.loads(fenced.group(1))
        starts = [position for position in (text.find("{"), text.find("[")) if position >= 0]
        if starts:
            start = min(starts)
            end = max(text.rfind("}"), text.rfind("]"))
            if end > start:
                return json.loads(text[start : end + 1])
        raise


def _coerce_payload(value: Any) -> Any:
    if isinstance(value, str):
        parsed = _parse_json_text(value)
        return _coerce_payload(parsed) if isinstance(parsed, (dict, list)) else parsed
    if isinstance(value, list):
        if value and all(isinstance(item, dict) and "type" not in item for item in value):
            return value
        text_parts: list[str] = []
        for item in value:
            if isinstance(item, dict) and item.get("type") == "text":
                text_parts.append(str(item.get("text", "")))
            elif hasattr(item, "text"):
                text_parts.append(str(item.text))
        if text_parts:
            text = "".join(text_parts).strip()
            if not text:
                raise MCPEmptyResponseError("MCP tool returned an empty text response")
            return _coerce_payload(_parse_json_text(text))
        return value
    if isinstance(value, dict):
        _raise_if_quota(value.get("error"))
        for key in ("structuredContent", "structured_content"):
            if key in value and value[key] is not None:
                return _coerce_payload(value[key])
        if "content" in value and set(value) <= {"content", "isError", "_meta"}:
            return _coerce_payload(value["content"])
        return value
    if hasattr(value, "model_dump"):
        return _coerce_payload(value.model_dump(mode="json"))
    raise TypeError(f"Unsupported MCP result type: {type(value).__name__}")


def _is_transient(exc: Exception) -> bool:
    if isinstance(exc, ExceptionGroup):
        return bool(exc.exceptions) and all(_is_transient(item) for item in exc.exceptions)
    if isinstance(exc, httpx.HTTPStatusError):
        return exc.response.status_code in {500, 502, 503, 504}
    return isinstance(exc, (
        TimeoutError, ConnectionError, httpx.TimeoutException, httpx.NetworkError,
        httpx.RemoteProtocolError, anyio.EndOfStream, anyio.BrokenResourceError,
    ))


async def call_provider_tool(provider: ProviderName, name: str, arguments: dict) -> Any:
    key = _provider_key(provider)
    if provider != "mock" and _quota_until.get(key, 0) > monotonic():
        emit(f"{provider}.{name}", "skipped", kind="provider", detail=MCPQuotaError.public_message)
        raise MCPQuotaError()

    async def invoke():
        tools = await get_provider_tools(provider)
        if name not in tools:
            raise LookupError(f"MCP tool not found on {provider}: {name}")
        return _coerce_payload(await tools[name].ainvoke(arguments))

    attempts = 1 if provider == "mock" else 2
    for attempt in range(attempts):
        try:
            params = arguments.get("params", {})
            with tool_span(
                provider, name, engine=params.get("engine"),
                deep_search=params.get("deep_search") == "true",
            ):
                if provider == "mock":
                    return await invoke()
                return await asyncio.wait_for(invoke(), timeout=20)
        except MCPQuotaError:
            _quota_until[key] = monotonic() + 60
            raise
        except Exception as exc:
            if attempt + 1 >= attempts or not _is_transient(exc):
                raise
            emit(
                f"{provider}.{name}", "running", kind="retry",
                detail="Kết nối MCP tạm gián đoạn. Đang thử lại một lần.", retry_in_ms=500,
            )
            await asyncio.sleep(0.5)


def reset_cache() -> None:
    _cached_tools.clear()
    _quota_until.clear()
