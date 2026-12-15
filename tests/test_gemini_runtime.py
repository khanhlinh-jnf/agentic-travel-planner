"""Runtime Gemini routing and token accounting; no external API requests."""

from types import SimpleNamespace

import pytest

from app.config import settings
from app.schemas import TripRequestPatch
from app.services import llm
from app.services.observability import run_scope


@pytest.fixture
def gemini_runtime(monkeypatch):
    from google import genai

    configured = SimpleNamespace(
        llm_provider="gemini",
        llm_model="gemini-3.5-flash-lite",
        use_mock_llm=False,
        use_mock_travel_data=True,
        gemini_api_key="test-google-key",
        primary_api_key="openai-key-must-not-be-used",
        telemetry_capture_content=False,
        llm_max_completion_tokens=3200,
    )
    monkeypatch.setattr(llm, "settings", configured)
    monkeypatch.setattr(llm, "_client", lambda: pytest.fail("Gemini mode called OpenAI"))
    calls = []
    client_options = []
    response = SimpleNamespace(
        text='{"travelers":2}',
        candidates=[SimpleNamespace(finish_reason="STOP")],
        usage_metadata=SimpleNamespace(
            prompt_token_count=128,
            candidates_token_count=20,
            thoughts_token_count=12,
            cached_content_token_count=16,
        ),
    )

    def generate(**kwargs):
        calls.append(kwargs)
        return response

    def client(**kwargs):
        client_options.append(kwargs)
        return SimpleNamespace(
            models=SimpleNamespace(generate_content=generate), close=lambda: None
        )

    monkeypatch.setattr(genai, "Client", client)
    clear_client = getattr(getattr(llm, "_gemini_client", None), "cache_clear", None)
    if clear_client:
        clear_client()
    yield configured, response, calls, client_options
    clear_client = getattr(getattr(llm, "_gemini_client", None), "cache_clear", None)
    if clear_client:
        clear_client()


@pytest.mark.asyncio
async def test_runtime_gemini_uses_google_schema_and_records_thinking_tokens(gemini_runtime):
    _, _, calls, options = gemini_runtime
    with run_scope("gemini-runtime", "gemini-user", "start") as run:
        parsed = llm._managed_parse(
            "trip_intake",
            TripRequestPatch,
            {"today": "2099-01-01", "current_request": "{}", "user_message": "2 people"},
        )
        assert parsed.travelers == 2
        assert run.llm_calls == 1
        assert run.generations[-1]["input_tokens"] == 128
        assert run.generations[-1]["output_tokens"] == 32
        assert run.generations[-1]["cached_input_tokens"] == 16
        assert run.generations[-1]["model"] == "gemini-3.5-flash-lite"
    assert len(calls) == 1
    assert calls[0]["config"].response_json_schema["title"] == "TripRequestPatch"
    assert calls[0]["config"].response_mime_type == "application/json"
    assert options[0]["api_key"] == "test-google-key"
    assert options[0]["http_options"].retry_options.attempts == 1


def test_gemini_credentials_cannot_be_satisfied_by_an_openai_key(gemini_runtime):
    configured, _, calls, _ = gemini_runtime
    configured.gemini_api_key = ""
    assert llm.live_model_available() is False
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        llm.parse_trip_request("2 people")
    assert not calls


@pytest.mark.asyncio
@pytest.mark.parametrize("code", [500, 502, 503, 504])
async def test_gemini_recovers_from_transient_errors_on_same_client(
    gemini_runtime, monkeypatch, code
):
    _, response, calls, _ = gemini_runtime
    pauses, acquired = [], []

    class Unavailable(Exception):
        pass

    def generate(**kwargs):
        calls.append(kwargs)
        if len(calls) < 3:
            error = Unavailable("private provider detail")
            error.code = code
            raise error
        return response

    def client():
        acquired.append(1)
        return SimpleNamespace(models=SimpleNamespace(generate_content=generate))

    monkeypatch.setattr(llm, "_gemini_client", client)
    monkeypatch.setattr(llm, "sleep", pauses.append, raising=False)
    with run_scope("recover", "user", "start") as run:
        result = llm.parse_trip_request("2 people")
        assert result.travelers == 2
        assert run.llm_calls == 3
        assert len([e for e in run.events if e["kind"] == "retry"]) == 2
        assert run.summary()["usage_incomplete"]
    assert acquired == [1]
    assert len(pauses) == 2 and 1 <= pauses[0] < pauses[1] <= 3


@pytest.mark.asyncio
async def test_persistent_gemini_503_stops_after_three_calls(gemini_runtime, monkeypatch):
    from app.services.llm_errors import LLMProviderError

    calls = []

    class Unavailable(Exception):
        code = 503

    def generate(**kwargs):
        calls.append(kwargs)
        raise Unavailable("private provider detail")

    monkeypatch.setattr(
        llm,
        "_gemini_client",
        lambda: SimpleNamespace(models=SimpleNamespace(generate_content=generate)),
    )
    monkeypatch.setattr(llm, "sleep", lambda _: None, raising=False)
    with run_scope("unavailable", "user", "start"):
        with pytest.raises(LLMProviderError) as error:
            llm.parse_trip_request("2 people")
        assert error.value.status_code == 503
        assert "3" in str(error.value)
        assert "private" not in str(error.value)
    assert len(calls) == 3


@pytest.mark.asyncio
async def test_capabilities_show_selected_provider_and_missing_key_without_secrets(
    monkeypatch, gemini_runtime
):
    from app import main

    configured, _, _, _ = gemini_runtime
    configured.gemini_api_key = ""
    monkeypatch.setattr(main, "settings", configured)
    result = await main.capabilities()
    assert result["llm_provider"] == "gemini"
    assert result["llm_model"] == "gemini-3.5-flash-lite"
    assert result["llm_mode"] == "unconfigured"
    assert "openai-key" not in str(result)
    assert "api_key" not in result


@pytest.mark.asyncio
async def test_gemini_quota_error_never_retries_or_uses_openai(gemini_runtime, monkeypatch):
    from app.services.llm_errors import LLMProviderError

    _, _, calls, _ = gemini_runtime

    class QuotaError(Exception):
        code = 429

    def fail(**kwargs):
        calls.append(kwargs)
        raise QuotaError("provider detail must not reach the user")

    monkeypatch.setattr(
        llm,
        "_gemini_client",
        lambda: SimpleNamespace(models=SimpleNamespace(generate_content=fail)),
    )
    with run_scope("gemini-quota", "gemini-user", "start") as run:
        with pytest.raises(LLMProviderError) as error:
            llm._managed_parse(
                "trip_intake",
                TripRequestPatch,
                {
                    "today": "2099-01-01",
                    "current_request": "{}",
                    "user_message": "2 people",
                },
            )
        assert error.value.status_code == 429
        assert "provider detail" not in str(error.value)
        assert run.llm_calls == 1
        assert run.summary()["usage_incomplete"]
    assert len(calls) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", ["length", "json"])
async def test_gemini_invalid_output_keeps_actual_usage(gemini_runtime, invalid):
    from app.services.llm_errors import LLMProviderError, ModelOutputLimitError

    _, response, _, _ = gemini_runtime
    if invalid == "length":
        response.candidates[0].finish_reason = "MAX_TOKENS"
    else:
        response.text = "not JSON"
    with run_scope("gemini-invalid", "gemini-user", "start") as run:
        with pytest.raises(ModelOutputLimitError if invalid == "length" else LLMProviderError):
            llm._managed_parse(
                "trip_intake",
                TripRequestPatch,
                {
                    "today": "2099-01-01",
                    "current_request": "{}",
                    "user_message": "2 people",
                },
            )
        assert run.generations[-1]["output_tokens"] == 32
        assert run.generations[-1]["usage_available"]
        assert run.summary()["cost_usd"] is not None


def test_explicit_mock_mode_makes_no_google_call(gemini_runtime):
    configured, _, calls, options = gemini_runtime
    configured.use_mock_llm = True
    configured.gemini_api_key = ""
    assert llm.parse_trip_request("2 người").travelers == 2
    assert not calls and not options


@pytest.mark.asyncio
async def test_gemini_exact_cache_avoids_a_second_google_request(
    gemini_runtime, monkeypatch, tmp_path
):
    _, _, calls, _ = gemini_runtime
    monkeypatch.setattr(settings, "response_cache_enabled", True)
    monkeypatch.setattr(settings, "response_cache_backend", "sqlite")
    monkeypatch.setattr(settings, "response_cache_path", str(tmp_path / "gemini-runtime.db"))
    variables = {"today": "2099-01-01", "current_request": "{}", "user_message": "2 people"}
    with run_scope("gemini-cache", "gemini-user", "start") as run:
        llm._managed_parse("trip_intake", TripRequestPatch, variables)
        llm._managed_parse("trip_intake", TripRequestPatch, variables)
        assert run.llm_calls == 1
        assert run.summary()["response_cache_exact_hits"] == 1
        assert run.generations[-1]["output_tokens"] == 0
    assert len(calls) == 1


@pytest.mark.asyncio
async def test_provider_error_reaches_api_with_safe_status(monkeypatch):
    from fastapi import HTTPException

    from app.api import _execute_graph, travel_graph
    from app.services.llm_errors import LLMProviderError

    async def fail(*args, **kwargs):
        raise LLMProviderError("Gemini quota", status_code=429)

    monkeypatch.setattr(travel_graph, "ainvoke", fail)
    with pytest.raises(HTTPException) as error:
        await _execute_graph("gemini-http", "gemini-user", "start", {})
    assert error.value.status_code == 429
    assert error.value.detail == "Gemini quota"


@pytest.mark.asyncio
async def test_runtime_rotates_three_clients_without_extra_provider_attempts(gemini_runtime):
    configured, _, calls, options = gemini_runtime
    configured.gemini_api_keys = "second-test-key,third-test-key"
    with run_scope("three-keys", "fake-user", "start") as run:
        for index in range(3):
            result = llm._managed_parse(
                "trip_intake",
                TripRequestPatch,
                {
                    "today": "2099-01-01",
                    "current_request": "{}",
                    "user_message": f"2 people, request {index}",
                },
            )
            assert result.travelers == 2
        assert run.llm_calls == 3
    assert len(calls) == 3
    assert [option["api_key"] for option in options] == [
        "second-test-key",
        "third-test-key",
        "test-google-key",
    ]
