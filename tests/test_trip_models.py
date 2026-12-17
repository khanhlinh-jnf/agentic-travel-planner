import asyncio
from types import SimpleNamespace
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient
from openai import AuthenticationError

from app import api
from app.config import settings
from app.main import app
from app.services import llm
from app.services.pricing import model_price
from app.services.trip_models import MODELS, model_scope, selected_model


@pytest.fixture
def online(monkeypatch):
    monkeypatch.setattr(settings, "llm_model", "gpt-6-luna")
    monkeypatch.setattr(settings, "llm_provider", "openai")
    monkeypatch.setattr(settings, "use_mock_llm", False)
    monkeypatch.setattr(settings, "gemini_api_key", "gemini-secret")
    monkeypatch.setattr(settings, "openai_api_keys", "openai-secret")
    return TestClient(app)


def test_public_choices_and_missing_credentials(online, monkeypatch):
    caps = online.get("/api/capabilities")
    assert caps.json()["available_models"] == list(MODELS)
    assert "secret" not in caps.text
    assert caps.json()["llm_model"] == "gpt-6-luna"
    monkeypatch.setattr(settings, "openai_api_keys", "")
    monkeypatch.setattr(settings, "openai_api_key", "")
    assert online.get("/api/capabilities").json()["available_models"] == [MODELS[2]]
    for model in (None, *MODELS[:2], "gpt-5.4-mini", "other"):
        r = online.post("/api/trips/start", json={"message": "test", "llm_model": model})
        assert r.status_code == (503 if model in (None, *MODELS[:2]) else 422)


@pytest.mark.parametrize("model", [None, *MODELS])
def test_trip_choice_survives_clarification(online, monkeypatch, model):
    seen = []

    def parse(*args):
        seen.append((selected_model.get(), llm._provider()))
        return llm.TripRequestPatch(destination="Đà Nẵng")

    monkeypatch.setattr(llm, "_managed_parse", parse)
    data = {"message": "Đi Đà Nẵng"}
    if model:
        data["llm_model"] = model
    first = online.post("/api/trips/start", json=data).json()
    expected = model or "gpt-6-luna"
    assert first["state"]["llm_model"] == expected
    assert first["interrupt"]["kind"] == "clarification"
    path = "/api/trips/" + first["thread_id"]
    assert online.get(path).json()["state"]["llm_model"] == expected
    assert online.post(path + "/resume", json={"message": "Hai người"}).is_success
    assert seen == [(expected, "gemini" if expected == MODELS[2] else "openai")] * 2
    assert selected_model.get() is None


@pytest.mark.asyncio
async def test_models_isolated_during_overlapping_requests(monkeypatch):
    async def invoke(value, config):
        await asyncio.sleep(0)
        return {"choice": await asyncio.to_thread(selected_model.get)}

    monkeypatch.setattr(api.travel_graph, "ainvoke", invoke)
    results = await asyncio.gather(*(
        api._execute_graph(m, "visitor", "start", {"llm_model": m}) for m in MODELS
    ))
    assert [r["choice"] for r in results] == list(MODELS)
    assert selected_model.get() is None


def test_openai_parameters_and_safe_error(online, monkeypatch):
    calls = []

    def fake(**kwargs):
        calls.append(kwargs)
        raise AuthenticationError(
            "do-not-expose",
            response=httpx.Response(401, request=httpx.Request("POST", "https://test")),
            body=None,
        )

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(parse=fake)))
    monkeypatch.setattr(llm, "_client", lambda: client)
    for model in MODELS[:2]:
        with model_scope(model):
            assert llm._openai_options(model, "itinerary_planner") == {"reasoning_effort": "low"}
        response = online.post("/api/trips/start", json={"llm_model": model, "message": "test"})
        assert response.status_code == 502
        assert "do-not-expose" not in response.text
        assert "OpenAI" in response.text
        assert calls[-1]["model"] == model and calls[-1]["reasoning_effort"] == "none"
        assert model_price(model)["output"] == (0.50 if model == MODELS[0] else 5.0)


def test_custom_gateway_uses_server_config_and_no_direct_price(online, monkeypatch):
    monkeypatch.setattr(settings, "openai_base_url", "https://modelapi.vn/v1")
    monkeypatch.setattr(settings, "llm_prices_json", "{}")
    assert online.get("/api/capabilities").json()["openai_gateway"] == "ModelAPI.vn"
    assert model_price("gpt-6-luna") is None
    assert model_price("gemini-3.5-flash-lite") is not None
    monkeypatch.setattr(settings, "llm_prices_json",
                        '{"gpt-6-luna":{"input":1,"output":2,"cached_input":0.1}}')
    assert model_price("gpt-6-luna")["input"] == 1
    llm._client.cache_clear()
    try:
        assert str(llm._client().base_url) == "https://modelapi.vn/v1/"
    finally:
        llm._client().close()
        llm._client.cache_clear()


def test_retry_resumes_original_model(online, monkeypatch):
    seen = []

    def parse(*args):
        seen.append(selected_model.get())
        if len(seen) == 1:
            raise llm.LLMProviderError("temporary")
        return llm.TripRequestPatch(destination="Đà Nẵng")

    monkeypatch.setattr(llm, "_managed_parse", parse)
    token = str(uuid4())
    monkeypatch.setattr(api, "uuid4", lambda: token)
    first = online.post("/api/trips/start", json={"llm_model": MODELS[1], "message": "test"})
    assert first.status_code == 502
    response = online.post(f"/api/trips/{token}/retry")
    assert response.json()["interrupt"]["kind"] == "clarification"
    assert seen == [MODELS[1], MODELS[1]]
