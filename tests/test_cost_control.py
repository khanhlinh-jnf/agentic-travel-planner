import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from app.config import settings
from app.schemas import TripRequestPatch
from app.services import llm
from app.services.cost_control import BudgetExceeded, SpendLedger
from app.services.observability import run_scope


def test_atomic_daily_admission_and_users(tmp_path):
    ledger = SpendLedger(tmp_path / "spend.db")

    def reserve(_):
        try:
            return ledger.reserve("a", 0.2, 1)
        except BudgetExceeded:
            return None

    with ThreadPoolExecutor(max_workers=10) as pool:
        reservations = [token for token in pool.map(reserve, range(10)) if token]
    assert len(reservations) == 5
    assert ledger.summary("a")["reserved_usd"] == 1
    assert ledger.reserve("b", 0.2, 1)
    for token in reservations:
        ledger.settle(token, 0.1, 100)
    assert ledger.summary("a")["spent_usd"] == 0.5
    assert ledger.summary("a")["reserved_usd"] == 0
    assert ledger.reserve("a", 0.5, 1)


def test_unknown_usage_retains_reservation_alerts_once_and_local_midnight(tmp_path):
    clock = [datetime(2026, 10, 1, 16, 59, tzinfo=UTC)]
    ledger = SpendLedger(tmp_path / "spend.db", clock=lambda: clock[0])
    token = ledger.reserve("a", 0.8, 1)
    assert ledger.settle(token, None, 1) == [50, 80]
    assert ledger.summary("a")["spent_usd"] == 0.8
    with pytest.raises(ValueError, match="settled"):
        ledger.settle(token, 0, 1)
    token = ledger.reserve("a", 0.1, 1)
    assert ledger.settle(token, 0.1, 1) == []
    clock[0] = datetime(2026, 10, 1, 17, 0, tzinfo=UTC)
    assert ledger.summary("a")["day"] == "2026-10-02"
    assert ledger.summary("a")["spent_usd"] == 0
    token = ledger.reserve("a", 0.2, 1)
    assert ledger.settle(token, 0.2, 1) == [100]


@pytest.mark.parametrize("cost", [-1, float("nan"), float("inf")])
def test_invalid_cost_rejected(tmp_path, cost):
    with pytest.raises(ValueError):
        SpendLedger(tmp_path / "spend.db").reserve("a", cost, 1)


@pytest.mark.asyncio
async def test_model_pipeline_cache_zero_usage_budget_admission_and_unknown_price(
    monkeypatch, tmp_path
):
    calls = []

    def parse(**kwargs):
        calls.append(1)
        return SimpleNamespace(
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
            choices=[
                SimpleNamespace(message=SimpleNamespace(parsed=TripRequestPatch(travelers=2)))
            ],
        )

    monkeypatch.setattr(
        llm,
        "_client",
        lambda: SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=parse))),
    )
    for name, value in {
        "response_cache_enabled": True,
        "semantic_cache_enabled": False,
        "response_cache_backend": "sqlite",
        "response_cache_path": str(tmp_path / "responses.db"),
        "cost_budget_enabled": True,
        "cost_ledger_path": str(tmp_path / "spend.db"),
        "llm_model": "test-cost",
        "cost_daily_cap_usd": 1,
        "llm_prices_json": json.dumps(
            {"test-cost": {"input": 1, "cached_input": 0.1, "output": 4}}
        ),
    }.items():
        monkeypatch.setattr(settings, name, value)
    variables = {"today": "2026-09-17", "current_request": "{}", "user_message": "two travelers"}
    with run_scope("cost", "a", "test") as run:
        await asyncio.to_thread(llm._managed_parse, "trip_intake", TripRequestPatch, variables)
        monkeypatch.setattr(settings, "cost_daily_cap_usd", 0.00001)
        await asyncio.to_thread(llm._managed_parse, "trip_intake", TripRequestPatch, variables)
        assert run.generations[-1]["response_cache"] == "exact"
        assert run.generations[-1]["cost_usd"] == 0
        assert run.generations[-1]["input_tokens"] == 0
        assert run.summary()["llm_calls"] == 1
        with pytest.raises(BudgetExceeded, match="exhausted"):
            llm._managed_parse(
                "trip_intake", TripRequestPatch, {**variables, "user_message": "three"}
            )
        monkeypatch.setattr(settings, "llm_model", "unpriced")
        with pytest.raises(BudgetExceeded, match="pricing"):
            llm._managed_parse("trip_intake", TripRequestPatch, variables)
    assert calls == [1]


@pytest.mark.asyncio
async def test_budget_error_maps_to_api429(monkeypatch):
    from fastapi import HTTPException

    from app.api import _execute_graph, travel_graph

    async def fail(*args, **kwargs):
        raise BudgetExceeded("Daily LLM operating-cost allowance exhausted")

    monkeypatch.setattr(travel_graph, "ainvoke", fail)
    with pytest.raises(HTTPException) as error:
        await _execute_graph("budget-http-test", "a", "start", {})
    assert error.value.status_code == 429


@pytest.mark.asyncio
async def test_planner_propagates_budget_block_to_api(monkeypatch):
    from app import graph

    def fail(*args, **kwargs):
        raise BudgetExceeded("Daily LLM operating-cost allowance exhausted")

    monkeypatch.setattr(graph, "build_plan", fail)
    with pytest.raises(BudgetExceeded):
        await graph.planner_agent_node(
            {"trip_request": None, "flight_options": [], "hotel_options": []}
        )


@pytest.mark.asyncio
async def test_gemini_exact_cache_avoids_provider_and_unknown_embedding_spend_is_visible(
    monkeypatch, tmp_path
):
    from google import genai

    from app.services.observability import current_run
    from app.services.response_cache import GeminiEmbedder
    from evals.gemini_sut import GeminiSUT

    calls = []

    def generate(**kwargs):
        calls.append(1)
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
            models=SimpleNamespace(
                generate_content=generate,
                embed_content=lambda **kw: SimpleNamespace(
                    embeddings=[SimpleNamespace(values=[1.0, 0.0])]
                ),
            ),
            close=lambda: None,
        ),
    )
    monkeypatch.setattr(settings, "response_cache_enabled", True)
    monkeypatch.setattr(settings, "semantic_cache_enabled", False)
    monkeypatch.setattr(settings, "response_cache_backend", "sqlite")
    monkeypatch.setattr(settings, "response_cache_path", str(tmp_path / "gemini.db"))
    sut = GeminiSUT("test-key", "gemini-unpriced", max_calls=1, min_interval=0)
    variables = {"today": "2026-09-17", "current_request": "{}", "user_message": "2 people"}
    with run_scope("gemini-cache", "a", "test") as run:
        sut.parse("trip_intake", TripRequestPatch, variables)
        sut.parse("trip_intake", TripRequestPatch, variables)
        assert run.summary()["llm_calls"] == 1
        assert run.summary()["response_cache_exact_hits"] == 1
        assert run.summary()["cost_usd"] is None
        assert current_run().generations[-1]["cost_usd"] == 0
        GeminiEmbedder("test-key").embed("some text")
        assert run.generations[-1]["feature"] == "semantic_embedding"
        assert run.generations[-1]["cost_usd"] is None
        assert run.summary()["usage_incomplete"]
    assert calls == [1]
    sut.close()


@pytest.mark.asyncio
async def test_cache_initialization_failure_does_not_repeat_provider(monkeypatch):
    from app.prompts.registry import PromptRegistry
    from app.services import model_pipeline

    monkeypatch.setattr(settings, "response_cache_enabled", True)

    def unavailable(*args):
        raise OSError("storage unavailable")

    monkeypatch.setattr(model_pipeline, "cache_service", unavailable)
    calls = []
    with run_scope("cache-init-failure", "a", "test"):
        result = model_pipeline.execute_model_call(
            PromptRegistry().local("trip_intake"),
            TripRequestPatch,
            {"today": "2026-09-17", "current_request": "{}", "user_message": "hi"},
            model="test",
            params={},
            call=lambda: calls.append(1) or TripRequestPatch(travelers=2),
        )
    assert result.travelers == 2 and calls == [1]
