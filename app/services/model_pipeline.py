"""Shared cache and operating-cost controls around provider generations."""

import json
import logging
from functools import lru_cache
from threading import RLock
from time import perf_counter

from app.config import settings
from app.services.cost_control import BudgetExceeded, SpendLedger
from app.services.cost_metrics import input_breakdown
from app.services.gemini_keys import configured_keys
from app.services.observability import current_run, emit, record_usage
from app.services.pricing import model_price
from app.services.response_cache import (
    CacheOutcome,
    GeminiEmbedder,
    RedisCache,
    ResponseCache,
    SQLiteCache,
)

logger = logging.getLogger("travel.cost")
_services = set()
_service_lock = RLock()


@lru_cache(maxsize=4)
def _build_cache_service(backend, path, url, ttl, threshold, api_key, embedding_model):
    if backend not in {"sqlite", "redis"}:
        raise ValueError("RESPONSE_CACHE_BACKEND must be sqlite or redis")
    store = RedisCache(url) if backend == "redis" else SQLiteCache(path)
    embedder = GeminiEmbedder(api_key, embedding_model) if api_key else None
    service = ResponseCache(store, ttl=ttl, embedder=embedder, threshold=threshold)
    _services.add(service)
    return service


def cache_service(*args):
    # lru_cache alone may evaluate a cold key twice under concurrent calls.
    # Share one engine so its per-query single-flight lock also covers startup.
    with _service_lock:
        return _build_cache_service(*args)


def close_cache_services():
    for service in list(_services):
        for resource in (service.embedder, getattr(service.store, "client", None)):
            if resource:
                try:
                    resource.close()
                except Exception as exc:
                    logger.warning("cache_close_failed error_type=%s", type(exc).__name__)
    _services.clear()
    _build_cache_service.cache_clear()


@lru_cache(maxsize=4)
def ledger_service(path, timezone):
    return SpendLedger(path, timezone=timezone)


def execute_model_call(prompt, schema, variables, *, model, params, call):
    if not settings.response_cache_enabled and not settings.cost_budget_enabled:
        run = current_run()
        before = len(run.generations) if run else 0
        try:
            return call()
        finally:
            if run:
                for record in run.generations[before:]:
                    record.update(
                        response_cache="miss",
                        feature=prompt.name,
                        input_breakdown_estimate=input_breakdown(prompt, variables, schema),
                    )
    run = current_run()
    started = perf_counter()
    before = len(run.generations) if run else 0

    def generate():
        ledger, reservation = None, None
        if settings.cost_budget_enabled:
            if run is None:
                raise BudgetExceeded("Cost-limited calls require a user request scope")
            rates = model_price(model)
            if rates is None:
                raise BudgetExceeded("Model pricing is required for the operating-cost limit")
            # Conservative admission estimate, including structured-output schema overhead.
            input_ceiling = len(
                json.dumps(prompt.compile(**variables), ensure_ascii=False).encode()
            )
            input_ceiling += len(json.dumps(schema.model_json_schema()).encode()) + 1024
            maximum = (
                input_ceiling * rates["input"] + params["max_completion_tokens"] * rates["output"]
            ) / 1e6
            ledger = ledger_service(
                str(settings.resolve_path(settings.cost_ledger_path)), settings.cost_timezone
            )
            reservation = ledger.reserve(run.user_id, maximum, settings.cost_daily_cap_usd)
        try:
            return call()
        finally:
            if reservation:
                records = run.generations[before:]
                actual = (
                    sum(g["cost_usd"] for g in records)
                    if records and all(g["cost_usd"] is not None for g in records)
                    else None
                )
                alerts = ledger.settle(reservation, actual, settings.cost_monthly_budget_usd)
                for threshold in alerts:
                    logger.warning("monthly_llm_budget_threshold percent=%s", threshold)
                    emit(prompt.name, "warning", kind="cost_budget", threshold=threshold)

    if settings.response_cache_enabled and run is not None:
        try:
            service = cache_service(
                settings.response_cache_backend,
                str(settings.resolve_path(settings.response_cache_path)),
                settings.response_cache_redis_url,
                settings.response_cache_ttl,
                settings.semantic_cache_threshold,
                (configured_keys(settings) or ("",))[0]
                if settings.semantic_cache_enabled and not settings.cost_budget_enabled
                else "",
                settings.semantic_embedding_model,
            )
        except Exception as exc:
            # Only initialization is caught: never retry a failed provider generation.
            emit(prompt.name, "fallback", kind="response_cache", detail=type(exc).__name__)
            service = None
        if service is None:
            result, outcome = generate(), CacheOutcome()
        else:
            result, outcome = service.execute(
                prompt,
                schema,
                variables,
                model=model,
                params=params,
                user_scope=run.user_id,
                call=generate,
            )
        if outcome.layer != "miss":
            record = record_usage(None, model=model, prompt=prompt)
            record.update(
                input_tokens=0,
                output_tokens=0,
                cached_input_tokens=0,
                cost_usd=0.0,
                usage_available=True,
                response_cache=outcome.layer,
                feature=prompt.name,
                duration_ms=round((perf_counter() - started) * 1000),
                similarity=outcome.similarity,
            )
            emit(prompt.name, "success", kind="response_cache", layer=outcome.layer)
        if outcome.error:
            emit(prompt.name, "fallback", kind="response_cache", detail=outcome.error)
    else:
        result, outcome = generate(), None
    if run:
        for record in run.generations[before:]:
            record.setdefault("response_cache", "miss")
            record.setdefault("feature", prompt.name)
            record["input_breakdown_estimate"] = input_breakdown(prompt, variables, schema)
    return result
