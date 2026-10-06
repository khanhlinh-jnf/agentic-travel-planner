"""No network: prove Gemini evaluation cannot call OpenAI or exceed its request cap."""

from datetime import date
from types import SimpleNamespace

import pytest

from evals.gemini_api import CallBudget
from evals.runtime import evaluation_runtime


def test_shared_call_budget_stops_at_cap():
    budget = CallBudget(max_calls=2, min_interval=0)
    budget.before_call()
    budget.before_call()
    with pytest.raises(RuntimeError, match="cap"):
        budget.before_call()
    assert budget.calls == 2


def test_gemini_adapter_uses_schema_and_pinned_prompt_without_openai(monkeypatch):
    from google import genai

    from app.schemas import TripRequestPatch
    from app.services import llm
    from evals.gemini_sut import GeminiSUT

    calls = []
    closed = []

    def generate(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            text='{"travelers":2}',
            usage_metadata=SimpleNamespace(
                prompt_token_count=100,
                candidates_token_count=10,
                thoughts_token_count=0,
                cached_content_token_count=0,
            ),
        )

    monkeypatch.setattr(
        genai,
        "Client",
        lambda **kwargs: SimpleNamespace(
            models=SimpleNamespace(generate_content=generate), close=lambda: closed.append(True)
        ),
    )
    sut = GeminiSUT("test-key", "gemini-test", max_calls=1, min_interval=0)
    with evaluation_runtime(date(2026, 9, 17), gemini=sut):
        assert llm.live_model_available()
        with pytest.raises(RuntimeError, match="disabled"):
            llm._client()
        result = llm._managed_parse(
            "trip_intake",
            TripRequestPatch,
            {
                "today": "2026-09-17",
                "current_request": "{}",
                "user_message": "2 people",
            },
        )
        assert result.travelers == 2
        assert calls[0]["model"] == "gemini-test"
        assert calls[0]["config"].response_json_schema["title"] == "TripRequestPatch"
        with pytest.raises(RuntimeError, match="cap"):
            llm._managed_parse(
                "trip_intake",
                TripRequestPatch,
                {
                    "today": "2026-09-17",
                    "current_request": "{}",
                    "user_message": "2 people",
                },
            )
    assert len(calls) == 1
    assert closed == [True]
