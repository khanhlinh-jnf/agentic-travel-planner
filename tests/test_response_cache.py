import copy
import time
from concurrent.futures import ThreadPoolExecutor

import pytest

from app.prompts.registry import PromptRegistry
from app.schemas import TripRequestPatch
from app.services.llm import heuristic_trip_patch
from app.services.response_cache import LexicalEmbedder, ResponseCache, SQLiteCache, semantic_scope

QUERY = "Mình muốn đi từ TP.HCM đến Đà Nẵng, thích biển, lịch chill."
NEAR = "Xin giúp mình đi từ TP.HCM đến Đà Nẵng, lịch chill, thích biển."


def invoke(engine, text=QUERY, *, user="a", model="model", prompt=None, call=None, context="{}"):
    prompt = prompt or PromptRegistry().local("trip_intake")
    return engine.execute(
        prompt,
        TripRequestPatch,
        {"today": "2026-09-17", "current_request": context, "user_message": text},
        model=model,
        params={"max_completion_tokens": 900},
        user_scope=user,
        call=call or (lambda: heuristic_trip_patch(text)),
    )


def test_exact_ttl_user_model_artifact_and_context(tmp_path):
    clock = [10]
    engine = ResponseCache(SQLiteCache(tmp_path / "cache.db", clock=lambda: clock[0]), ttl=2)
    assert invoke(engine)[1].layer == "miss"
    assert invoke(engine)[1].layer == "exact"
    assert invoke(engine, user="b")[1].layer == "miss"
    assert invoke(engine, model="new")[1].layer == "miss"
    assert invoke(engine, context='{"travelers":2}')[1].layer == "miss"
    prompt = copy.deepcopy(PromptRegistry().local("trip_intake"))
    prompt.version = 2
    assert invoke(engine, prompt=prompt)[1].layer == "miss"
    prompt.version = 1
    prompt.messages[0]["content"] += " More instructions."
    assert invoke(engine, prompt=prompt)[1].layer == "miss"
    clock[0] = 12
    assert invoke(engine)[1].layer == "miss"


def test_semantic_guard_and_rebind_current_text(tmp_path):
    engine = ResponseCache(SQLiteCache(tmp_path / "cache.db"), embedder=LexicalEmbedder())
    assert invoke(engine)[1].layer == "miss"
    result, outcome = invoke(engine, NEAR)
    assert outcome.layer == "semantic" and outcome.similarity == pytest.approx(1)
    assert result.free_text_constraints == [NEAR]
    assert invoke(engine, NEAR, user="b")[1].layer == "miss"
    assert invoke(engine, QUERY.replace("Đà Nẵng", "Hà Nội"))[1].layer == "miss"


@pytest.mark.parametrize(
    "text",
    [
        QUERY + " 2 người.",
        QUERY + " Ngân sách 20 triệu.",
        QUERY + " Ngày mai.",
        QUERY + " Không thích biển.",
        QUERY + " Giữ khách sạn.",
        QUERY + " ăn chay.",
        QUERY + " một người.",
        QUERY + " 2099-10-15.",
        "Mình muốn đi từ TP.HCM đến Đà Nẵng và Hà Nội, thích biển.",
    ],
)
def test_semantic_abstains_on_untrusted_intent(text):
    variables = {"today": "2026-09-17", "current_request": "{}", "user_message": text}
    assert semantic_scope("trip_intake", variables) is None
    assert semantic_scope("revision_router", variables) is None


def test_semantic_scope_keeps_reversed_route_direction():
    text = "Mình muốn đi từ Đà Nẵng đến TP.HCM, thích biển, lịch chill."
    variables = {"today": "2026-09-17", "current_request": "{}", "user_message": text}
    scope = semantic_scope("trip_intake", variables)
    forward = semantic_scope(
        "trip_intake",
        {
            **variables,
            "user_message": "Mình muốn đi từ TP.HCM đến Đà Nẵng, thích biển, lịch chill.",
        },
    )
    assert scope["guard"]["origin"] == "Đà Nẵng"
    assert scope["guard"]["destination"] == "TP.HCM"
    assert forward["guard"] != scope["guard"]


def test_singleflight_concurrent_exact_requests(tmp_path):
    engine = ResponseCache(SQLiteCache(tmp_path / "cache.db"))
    calls = []

    def generate():
        calls.append(1)
        time.sleep(0.03)
        return heuristic_trip_patch(QUERY)

    with ThreadPoolExecutor(max_workers=8) as pool:
        outcomes = list(pool.map(lambda _: invoke(engine, call=generate)[1].layer, range(8)))
    assert calls == [1]
    assert outcomes.count("miss") == 1 and outcomes.count("exact") == 7


def test_corrupted_cache_fail_open_and_provider_failure_not_retried(tmp_path):
    store = SQLiteCache(tmp_path / "cache.db")
    engine = ResponseCache(store)
    invoke(engine)
    with store.connect() as db:
        db.execute("UPDATE cache SET payload=?", ('{"output":{"travelers":-1}}',))
    calls = []
    _, outcome = invoke(engine, call=lambda: calls.append(1) or heuristic_trip_patch(QUERY))
    assert calls == [1] and outcome.error == "ValidationError" and outcome.layer == "miss"

    def fail():
        calls.append(2)
        raise RuntimeError("provider failed")

    with pytest.raises(RuntimeError, match="provider failed"):
        invoke(engine, "new request", call=fail)
    assert calls == [1, 2]
    assert invoke(engine, "new request")[1].layer == "miss"


def test_backend_and_embedding_failure_fall_back_once():
    class Broken:
        def get(self, key):
            raise ConnectionError("unavailable")

        def put(self, *args):
            raise ConnectionError("unavailable")

    calls = []
    engine = ResponseCache(Broken(), embedder=LexicalEmbedder())
    _, outcome = invoke(engine, call=lambda: calls.append(1) or heuristic_trip_patch(QUERY))
    assert calls == [1] and outcome.error == "ConnectionError"


def test_inferred_provider_fields_cannot_enter_semantic_index(tmp_path):
    engine = ResponseCache(SQLiteCache(tmp_path / "cache.db"), embedder=LexicalEmbedder())
    invoke(engine, call=lambda: heuristic_trip_patch(QUERY).model_copy(update={"travelers": 2}))
    assert invoke(engine, NEAR)[1].layer == "miss"
    # Exact reuse remains possible for precisely the original request.
    assert invoke(engine)[1].layer == "exact"


def test_cold_service_initialization_is_shared_between_threads(monkeypatch, tmp_path):
    from app.services import model_pipeline

    original = model_pipeline.SQLiteCache
    calls = []

    def delayed(path):
        calls.append(1)
        time.sleep(.03)
        return original(path)

    monkeypatch.setattr(model_pipeline, "SQLiteCache", delayed)
    args = ("sqlite", str(tmp_path / "cold.db"), "", 86400, .93, "", "unused")
    with ThreadPoolExecutor(max_workers=8) as pool:
        engines = list(pool.map(lambda _: model_pipeline.cache_service(*args), range(8)))
    assert calls == [1]
    assert all(engine is engines[0] for engine in engines)
