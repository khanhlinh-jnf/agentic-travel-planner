import asyncio
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from app.config import settings
from app.prompts.registry import PromptRegistry
from app.schemas import TripRequestPatch
from app.services.observability import record_usage, run_scope
from app.services.response_cache import LexicalEmbedder
from benchmarks.openai_provider import LiveBudget, OpenAIProvider
from benchmarks.openai_runner import run_live
from benchmarks.runner import offline_generate


def test_concurrent_live_budget_reserves_before_calls():
    budget = LiveBudget(max_calls=10, max_usd=1, min_interval=0)

    def admit(_):
        try:
            budget.reserve(0.3)
            return True
        except RuntimeError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(admit, range(8))) == 3
    assert budget.calls == 3
    for _ in range(3):
        budget.settle(0.3, None)
    assert budget.charged == pytest.approx(0.9)
    assert budget.reserved == pytest.approx(0)


@pytest.mark.asyncio
async def test_openai_provider_usage_and_no_retry():
    calls = []

    def parse(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(
            id="test",
            model="gpt-5.4-mini-2026-03-17",
            usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20),
            choices=[
                SimpleNamespace(message=SimpleNamespace(parsed=TripRequestPatch(travelers=2)))
            ],
        )

    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(parse=parse)), close=lambda: None
    )
    budget = LiveBudget(max_calls=1, max_usd=1, min_interval=0)
    sut = OpenAIProvider("unused", "gpt-5.4-mini", budget, client=client)
    prompt = PromptRegistry().local("trip_intake")
    variables = {"today": "2026-09-17", "current_request": "{}", "user_message": "2 people"}
    with run_scope("openai-adapter", "user", "test") as run:
        result = sut.generate(prompt, TripRequestPatch, variables)
        assert result.travelers == 2
        assert run.generations[0]["cost_usd"] == pytest.approx(0.000165)
        assert run.generations[0]["resolved_model"] == "gpt-5.4-mini-2026-03-17"
        with pytest.raises(RuntimeError, match="cap"):
            sut.generate(prompt, TripRequestPatch, variables)
    assert len(calls) == 1 and budget.calls == 1
    assert budget.reserved == 0


def test_live_replay_records_embedding_spend_and_cache_source_agreement(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "openai_api_keys", "fake-test-key")
    monkeypatch.setattr(settings, "llm_prices_json", "{}")
    monkeypatch.setattr(settings, "llm_provider", "gemini")
    monkeypatch.setattr(settings, "llm_model", "gemini-3.5-flash-lite")

    class Provider:
        def __init__(self, api_key, model, budget):
            assert model == "gpt-5.4-mini"
            self.budget, self.model = budget, model

            def embed(**kwargs):
                return SimpleNamespace(
                    usage=SimpleNamespace(prompt_tokens=10),
                    data=[SimpleNamespace(embedding=LexicalEmbedder().embed(kwargs["input"]))],
                )

            self.client = SimpleNamespace(embeddings=SimpleNamespace(create=embed))

        def generate(self, prompt, schema, variables):
            self.budget.reserve(0.01)
            usage = SimpleNamespace(usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20))
            record = record_usage(usage, model=self.model, prompt=prompt)
            self.budget.settle(0.01, record["cost_usd"])
            return offline_generate(prompt.name, variables)

        def close(self):
            pass

    report = asyncio.run(
        run_live(
            tmp_path / "run",
            model="gpt-5.4-mini",
            workers=4,
            min_interval=0,
            provider_factory=Provider,
        )
    )
    assert report["status"] == "completed"
    assert report["actual_api_calls"] == 540
    assert report["actual_bill_usd"] is None
    exact = report["scenarios"]["exact"]
    sem = report["scenarios"]["exact_semantic"]
    assert exact["summary"]["exact_hits"] == 40
    assert sem["summary"]["semantic_hits"] == 20
    assert sem["summary"]["cache_hit_agreement"] == 1
    assert sem["embedding_api_calls"] == 40
    assert sem["embedding_cost_usd"] == pytest.approx(0.000008)
    assert sem["net_cost_estimate_usd"] == pytest.approx(
        sem["summary"]["generation_cost_estimate_usd"] + sem["embedding_cost_usd"]
    )
    assert len((tmp_path / "run/requests.jsonl").read_text("utf-8").splitlines()) == 600
