"""Provider-selected Gemini/OpenAI calls with explicit offline mode."""

from __future__ import annotations

import json
import re
from datetime import date, time
from functools import lru_cache
from random import uniform
from time import perf_counter, sleep
from types import SimpleNamespace

from openai import APIError, LengthFinishReasonError, OpenAI

from app.config import settings
from app.prompts import registry
from app.schemas import (
    FlightOption,
    HotelOption,
    PlaceOption,
    PlanNarrative,
    RevisionIntent,
    TripPlan,
    TripRequest,
    TripRequestPatch,
)
from app.services.gemini_keys import configured_keys, key_pool
from app.services.llm_errors import (
    LLMConfigurationError,
    LLMProviderError,
    ModelOutputLimitError,
)
from app.services.observability import (
    current_run,
    emit,
    observation,
    record_usage,
    update_span,
)
from app.services.trip_models import provider_for, selected_model


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    if not settings.primary_api_key:
        raise RuntimeError("OPENAI_API_KEYS chưa được cấu hình")
    return OpenAI(
        api_key=settings.primary_api_key, base_url=settings.openai_base_url,
        max_retries=0, timeout=120,
    )


@lru_cache(maxsize=16)
def _gemini_client_for_key(key):
    from google import genai
    from google.genai import types

    return genai.Client(
        api_key=key,
        http_options=types.HttpOptions(
            timeout=120_000, retry_options=types.HttpRetryOptions(attempts=1)
        ),
    )


_google_clients = []


def _gemini_client():
    pool = key_pool(configured_keys(settings))
    key = pool.acquire()
    client = _gemini_client_for_key(key)
    if client not in _google_clients:
        _google_clients.append(client)
    return SimpleNamespace(
        models=client.models, cool_down=lambda seconds: pool.cool_down(key, seconds)
    )


def _clear_gemini_clients():
    while _google_clients:
        _google_clients.pop().close()
    _gemini_client_for_key.cache_clear()
    key_pool.cache_clear()


# Retain cache reset support used by offline adapter tests.
_gemini_client.cache_clear = _clear_gemini_clients


def close_llm_clients():
    _clear_gemini_clients()
    for factory in (_client,):
        info = getattr(factory, "cache_info", None)
        if info and info().currsize:
            try:
                factory().close()
            finally:
                factory.cache_clear()


def live_call_count() -> int:
    run = current_run()
    return run.llm_calls if run else 0


def _provider() -> str:
    model = selected_model.get()
    return provider_for(model) if model else settings.llm_provider


def live_model_available() -> bool:
    return bool(
        configured_keys(settings) if _provider() == "gemini" else settings.primary_api_key
    )


def _use_offline_fallback() -> bool:
    if settings.use_mock_llm:
        return True
    if _provider() == "gemini" and not live_model_available():
        raise LLMConfigurationError("Chưa có GEMINI_API_KEY hoặc GEMINI_API_KEYS trong .env.")
    if selected_model.get() and not live_model_available():
        raise LLMConfigurationError("Chưa có OPENAI_API_KEYS cho mô hình đã chọn.")
    return not live_model_available()


def _model_for_prompt(prompt):
    model = selected_model.get() or prompt.config.get("model") or settings.llm_model
    mismatch = (_provider() == "gemini" and not model.startswith("gemini-")) or (
        _provider() == "openai" and model.startswith("gemini-")
    )
    if mismatch:
        raise LLMConfigurationError("LLM_MODEL không khớp LLM_PROVIDER. Kiểm tra cấu hình .env.")
    return model


def _gemini_generate(messages, schema, model, cap, *, prompt=None):
    from google.genai import types

    system = "\n".join(message["content"] for message in messages if message["role"] == "system")
    contents = [
        types.Content(
            role="model" if message["role"] == "assistant" else "user",
            parts=[types.Part.from_text(text=message["content"])],
        )
        for message in messages
        if message["role"] != "system"
    ]
    config = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=schema.model_json_schema(),
        max_output_tokens=cap,
    )
    if model in {"gemini-3.5-flash-lite", "gemini-3.6-flash", "gemini-3-flash-preview"}:
        config.thinking_config = types.ThinkingConfig(thinking_level=types.ThinkingLevel.MINIMAL)
    client = None
    try:
        client = _gemini_client()
        for attempt in range(3):
            _record_live_call()
            try:
                response = client.models.generate_content(
                    model=model, contents=contents, config=config
                )
                break
            except Exception as transient:
                if getattr(transient, "code", None) not in {500, 502, 503, 504} or attempt == 2:
                    raise
                if prompt is not None:
                    record_usage(None, model=model, prompt=prompt, error="GeminiTransientError")
                delay = 2**attempt + uniform(0, 0.25)
                emit(
                    "gemini",
                    "running",
                    kind="retry",
                    detail=f"Gemini tạm thời không sẵn sàng. Đang thử lần {attempt + 2}/3.",
                )
                sleep(delay)
    except LLMProviderError:
        raise
    except Exception as exc:
        code = getattr(exc, "code", None)
        if code in {429, 401, 403} and callable(getattr(client, "cool_down", None)):
            client.cool_down(60 if code == 429 else 86400)
        if code == 429:
            raise LLMProviderError(
                "Gemini đã đạt giới hạn lượt gọi/quota. Hãy chờ rồi thử lại.", status_code=429
            ) from exc
        if code in {401, 403}:
            raise LLMProviderError(
                "Gemini không xác thực được API key hoặc quyền truy cập.", status_code=503
            ) from exc
        if code == 404:
            raise LLMProviderError(
                "Model Gemini chưa khả dụng cho API key này. Kiểm tra LLM_MODEL.", status_code=503
            ) from exc
        if code in {500, 502, 503, 504}:
            raise LLMProviderError(
                f"Gemini tạm thời không sẵn sàng ({code}). Đã thử 3 lần. "
                "Yêu cầu của bạn vẫn được giữ. Hãy thử lại sau một lát.",
                status_code=503,
            ) from exc
        raise LLMProviderError("Chưa nhận được phản hồi từ Gemini. Hãy thử lại sau.") from exc
    usage = getattr(response, "usage_metadata", None)
    normalized = (
        None
        if usage is None
        else SimpleNamespace(
            prompt_tokens=getattr(usage, "prompt_token_count", 0) or 0,
            completion_tokens=(getattr(usage, "candidates_token_count", 0) or 0)
            + (getattr(usage, "thoughts_token_count", 0) or 0),
            prompt_tokens_details=SimpleNamespace(
                cached_tokens=getattr(usage, "cached_content_token_count", 0) or 0
            ),
        )
    )
    completion = SimpleNamespace(usage=normalized)
    candidates = getattr(response, "candidates", None) or []
    reason = getattr(candidates[0], "finish_reason", None) if candidates else None
    if str(getattr(reason, "value", reason)).upper() == "MAX_TOKENS":
        raise ModelOutputLimitError(completion)
    try:
        parsed = schema.model_validate_json(response.text or "")
    except (ValueError, TypeError) as exc:
        raise LLMProviderError(
            "Gemini chưa trả được dữ liệu đúng cấu trúc. Hãy thử lại.", completion=completion
        ) from exc
    completion.choices = [SimpleNamespace(message=SimpleNamespace(parsed=parsed))]
    return completion


def _record_live_call() -> None:
    run = current_run()
    if run:
        run.llm_calls += 1


def _openai_options(model, name):
    if model in ("gpt-6-luna", "gpt-6.1-terra"):
        return {"reasoning_effort": "low" if name == "itinerary_planner" else "none"}
    return {}


def _managed_parse(name, schema, variables, *, token_limit=None):
    from app.services.model_pipeline import execute_model_call

    prompt = registry().get(name)
    model = _model_for_prompt(prompt)
    cap = min(
        16_000 if name == "itinerary_planner" else 5000,
        token_limit or int(prompt.config["max_completion_tokens"]),
    )
    return execute_model_call(
        prompt,
        schema,
        variables,
        model=model,
        params={
            "max_completion_tokens": cap, "provider": _provider(),
            **({"base_url": settings.openai_base_url} if _provider() == "openai" else {}),
            **_openai_options(model, name),
        },
        call=lambda: _provider_parse(name, schema, variables, token_limit=token_limit),
    )


def _provider_parse(name, schema, variables, *, token_limit=None):
    prompt = registry().get(name)
    messages = prompt.compile(**variables)
    if prompt.config["response_schema"] != schema.__name__:
        raise ValueError("Prompt and Python response schema mismatch")
    model = _model_for_prompt(prompt)
    cap = min(
        16_000 if name == "itinerary_planner" else 5000,
        token_limit or int(prompt.config["max_completion_tokens"]),
    )
    metadata = {
        "provider": _provider(),
        "prompt": prompt.reference(),
        "max_completion_tokens": cap,
    }
    if prompt.fallback_reason:
        emit(name, "fallback", kind="prompt", detail=prompt.fallback_reason)
    started = perf_counter()
    with observation(
        name,
        "generation",
        model=model,
        metadata=metadata,
        prompt=prompt.remote,
        input=messages if settings.telemetry_capture_content else {"captured": False},
    ) as span:
        try:
            if _provider() == "gemini":
                response = _gemini_generate(messages, schema, model, cap, prompt=prompt)
            else:
                _record_live_call()
                response = _client().chat.completions.parse(
                    model=model,
                    messages=messages,
                    response_format=schema,
                    max_completion_tokens=cap,
                    **_openai_options(model, name),
                )
        except Exception as exc:
            record = record_usage(
                getattr(exc, "completion", None),
                model=model,
                prompt=prompt,
                error=type(exc).__name__,
            )
            _update_generation(span, record)
            record["duration_ms"] = round((perf_counter() - started) * 1000)
            record["provider"] = _provider()
            update_span(span, level="ERROR", status_message=type(exc).__name__)
            if isinstance(exc, APIError):
                status = getattr(exc, "status_code", None)
                host = settings.openai_gateway
                reason = {
                    429: f"{host} đã đạt giới hạn lượt gọi hoặc hạn mức thanh toán.",
                    401: f"{host} không chấp nhận API key trên máy chủ.",
                    403: f"Tài khoản {host} chưa có quyền dùng mô hình này.",
                }.get(status, f"{host} chưa trả được kết quả. Hãy thử lại sau.")
                raise LLMProviderError(reason, status_code=429 if status == 429 else 502) from exc
            raise
        record = record_usage(response, model=model, prompt=prompt)
        record["duration_ms"] = round((perf_counter() - started) * 1000)
        record["provider"] = _provider()
        _update_generation(span, record)
        parsed = response.choices[0].message.parsed
        if settings.telemetry_capture_content and parsed is not None:
            update_span(span, output=parsed.model_dump(mode="json"))
        return parsed


def _update_generation(span, record):
    if not record["usage_available"]:
        return
    update = {
        "usage_details": {
            "input": record["input_tokens"] - record["cached_input_tokens"],
            "cached_input": record["cached_input_tokens"],
            "output": record["output_tokens"],
        }
    }
    if record["cost_usd"] is not None:
        update["cost_details"] = {"total": record["cost_usd"]}
    update_span(span, **update)


def _extract_budget(text: str) -> int | None:
    match = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr)\b", text, re.I)
    if match:
        return round(float(match.group(1).replace(",", ".")) * 1_000_000)
    match = re.search(r"(?:budget|ngân sách)\D{0,20}([\d.]{6,})", text, re.I)
    if match:
        return int(match.group(1).replace(".", ""))
    return None


_CITY_ALIASES = {
    "TP.HCM": ("tp.hcm", "tp hcm", "tphcm", "tp. hcm", "hồ chí minh", "sài gòn", "saigon", "hcm"),
    "Đà Nẵng": ("đà nẵng", "da nang", "danang"),
    "Phú Quốc": ("phú quốc", "phu quoc"),
    "Tokyo": ("tokyo",),
    "Hà Nội": ("hà nội", "ha noi", "hanoi"),
}


def _city_mentions(text: str) -> list[str]:
    """Canonical cities in the order they are first mentioned."""
    lowered = text.lower()
    found: list[tuple[int, str]] = []
    for city, aliases in _CITY_ALIASES.items():
        positions = [
            match.start()
            for alias in aliases
            for match in re.finditer(rf"(?<!\w){re.escape(alias)}(?!\w)", lowered)
        ]
        if positions:
            found.append((min(positions), city))
    return [city for _, city in sorted(found)]


def _extract_dates(text: str) -> list[date]:
    """ISO dates and day-first Vietnamese dates (15/12/2026, 15-12-2026), in text order."""
    found: list[tuple[int, date]] = []
    for match in re.finditer(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", text):
        year, month, day = (int(part) for part in match.groups())
        found.append((match.start(), (year, month, day)))
    for match in re.finditer(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4})\b", text):
        day, month, year = (int(part) for part in match.groups())
        found.append((match.start(), (year, month, day)))
    for match in re.finditer(
        r"\bngày\s+(\d{1,2})\s+tháng\s+(\d{1,2})(?:\s+năm|,)?\s+(\d{4})\b", text, re.I
    ):
        day, month, year = (int(part) for part in match.groups())
        found.append((match.start(), (year, month, day)))
    dates = []
    for _, (year, month, day) in sorted(found):
        try:
            # fromisoformat keeps builtin dates even when evals patch this module's `date`.
            dates.append(date.fromisoformat(f"{year:04d}-{month:02d}-{day:02d}"))
        except ValueError:
            continue
    return dates


def heuristic_trip_patch(
    text: str,
    current: TripRequest | None = None,
) -> TripRequestPatch:
    # Do not treat the dot in "TP.HCM" as a sentence delimiter.
    origin_match = re.search(r"\btừ\s+([^,;]+)", text, re.I)
    origin_candidates = _city_mentions(origin_match.group(1)) if origin_match else []
    origin = origin_candidates[0] if origin_candidates else None

    destination = None
    for city in _city_mentions(text):
        if city != origin:
            destination = city
            if city != "TP.HCM":
                break

    iso_dates = _extract_dates(text)
    return_date_match = re.search(
        r"(?:ngày về|ve ngay|về ngày|kết thúc|ket thuc|trả phòng|tra phong)",
        text,
        re.I,
    )
    if len(iso_dates) == 1 and current and current.departure_date and return_date_match:
        departure_date = None
        return_date = iso_dates[0]
    else:
        departure_date = iso_dates[0] if iso_dates else None
        return_date = iso_dates[1] if len(iso_dates) > 1 else None
    duration_match = re.search(r"\b(\d+)\s*(?:ngày|ngay|n)(?:\d+đ)?\b", text, re.I)
    travelers_match = re.search(r"\b(\d+)\s*(?:người|nguoi|khách|khach)\b", text, re.I)
    after_match = re.search(r"(?:sau|không.*trước)\s*(\d{1,2})(?:[:h](\d{2}))?", text, re.I)
    nightly_match = re.search(
        r"(?:dưới|tối đa|không quá)\s*(\d+(?:[.,]\d+)?)\s*(?:triệu|trieu|tr)\s*/?\s*(?:đêm|dem)",
        text,
        re.I,
    )

    interests = []
    interest_words = {
        "biển": "biển",
        "ăn uống": "ẩm thực",
        "đồ ăn": "ẩm thực",
        "mua sắm": "mua sắm",
        "văn hóa": "văn hóa",
        "phố đi bộ": "đi bộ",
    }
    lowered = text.lower()
    for needle, value in interest_words.items():
        if needle in lowered and value not in interests:
            interests.append(value)

    flight_preferences = None
    if after_match:
        flight_preferences = {
            "departure_after": time(
                hour=min(23, int(after_match.group(1))),
                minute=int(after_match.group(2) or 0),
            )
        }
    hotel_preferences = None
    if nightly_match:
        hotel_preferences = {
            "max_nightly_price": round(float(nightly_match.group(1).replace(",", ".")) * 1_000_000)
        }

    pace = None
    if any(word in lowered for word in ("chill", "thư giãn", "nhẹ nhàng")):
        pace = "relaxed"
    elif any(word in lowered for word in ("dày", "nhiều điểm", "tận dụng")):
        pace = "packed"

    return TripRequestPatch.model_validate(
        {
            "origin": origin,
            "destination": destination,
            "departure_date": departure_date,
            "return_date": return_date,
            "duration_days": int(duration_match.group(1)) if duration_match else None,
            "travelers": int(travelers_match.group(1)) if travelers_match else None,
            "total_budget": _extract_budget(text),
            "interests": interests or None,
            "travel_pace": pace,
            "flight_preferences": flight_preferences,
            "hotel_preferences": hotel_preferences,
            "free_text_constraints": [text] if text.strip() else None,
            # Day/month without a year, e.g. "15/12" but not "15/12/2026".
            "date_is_ambiguous": bool(
                re.search(r"(?<![\d/.-])\d{1,2}/\d{1,2}(?![\d/.-]*\d)", text)
            ),
        }
    )


def parse_trip_request(text: str, current: TripRequest | None = None) -> TripRequestPatch:
    if _use_offline_fallback():
        return heuristic_trip_patch(text, current)

    today = date.today().isoformat()
    current_json = current.model_dump_json() if current else "{}"
    parsed = _managed_parse(
        "trip_intake",
        TripRequestPatch,
        {"today": today, "current_request": current_json, "user_message": text},
    )
    return parsed or heuristic_trip_patch(text, current)


def _fallback_narrative(
    request: TripRequest,
    places: list[PlaceOption] | None = None,
    revision_instruction: str = "",
) -> PlanNarrative:
    from app.services.itinerary_content import detailed_fallback

    return detailed_fallback(request, places, revision_instruction)


def draft_narrative(
    request: TripRequest,
    flight: FlightOption,
    hotel: HotelOption,
    places: list[PlaceOption] | None = None,
    *,
    current_plan: TripPlan | None = None,
    revision_instruction: str = "",
) -> PlanNarrative:
    if _use_offline_fallback():
        return _fallback_narrative(request, places, revision_instruction)

    request_evidence = request.model_dump(mode="json", exclude_none=True)
    flight_evidence = {
        "outbound_leg": (
            flight.outbound_leg.model_dump(mode="json") if flight.outbound_leg else None
        ),
        "return_leg": flight.return_leg.model_dump(mode="json") if flight.return_leg else None,
    }
    if flight.fare_source == "google_travel_explore":
        flight_evidence["note"] = "Chưa có giờ bay. Giữ ngày đi và về linh hoạt, không tự đặt giờ."
    hotel_evidence = {
        "name": hotel.name,
        "area": hotel.area,
        "rating": hotel.rating,
        "source": hotel.source,
    }
    place_evidence = [
        place.model_dump(
            mode="json",
            include={
                "name",
                "category",
                "address",
                "rating",
                "review_count",
                "source",
                "suggested_dish",
            },
        )
        for place in (places or [])
    ]
    current = (
        current_plan.model_dump(
            mode="json",
            include={"itinerary", "rationale"},
        )
        if current_plan
        else None
    )
    token_limit = min(
        16_000,
        # Vietnamese text plus structured place fields can exhaust 3,200 tokens
        # even for three days. Scale the allowance within the existing hard cap.
        max(settings.llm_max_completion_tokens, 1_800 + (request.duration_days or 1) * 2_200),
    )
    try:
        parsed = _managed_parse(
            "itinerary_planner",
            PlanNarrative,
            {
                "trip_request": json.dumps(request_evidence, ensure_ascii=False),
                "flight": json.dumps(flight_evidence, ensure_ascii=False),
                "hotel": json.dumps(hotel_evidence, ensure_ascii=False),
                "places": json.dumps(place_evidence, ensure_ascii=False),
                "current_plan": json.dumps(current, ensure_ascii=False),
                "revision_instruction": revision_instruction or "none",
                "duration_days": request.duration_days,
            },
            token_limit=token_limit,
        )
    except (LengthFinishReasonError, ModelOutputLimitError) as exc:
        emit("planner_agent", "fallback", detail=type(exc).__name__)
        fallback = _fallback_narrative(request, places, revision_instruction)
        fallback.warnings.append(
            "Model trả lời vượt giới hạn độ dài; Planner đã dùng lịch trình fallback an toàn."
        )
        return fallback
    except LLMProviderError as exc:
        provider = "Gemini" if _provider() == "gemini" else settings.openai_gateway
        code = exc.status_code
        if provider == "Gemini":
            code = getattr(exc.__cause__, "code", None) or code
        emit("planner_agent", "fallback", detail=f"Model unavailable ({code})")
        fallback = _fallback_narrative(request, places, revision_instruction)
        reason = (
            f"{provider} bị giới hạn lượt gọi/quota ({code})"
            if code == 429
            else f"Model chưa tạo được lịch trình ({code})"
        )
        fallback.warnings.append(
            f"{reason}. Đang hiển thị lịch tham khảo từ dữ liệu đã tìm được, "
            "không phải lịch trình do model tạo. Kiểm tra chi phí và thời gian trước khi duyệt."
        )
        return fallback
    return parsed or _fallback_narrative(request, places, revision_instruction)


def heuristic_revision(text: str) -> RevisionIntent:
    lowered = text.lower()
    domains = []
    preserve_flight = bool(re.search(r"giữ[^,.;]*(?:flight|chuyến bay)", lowered))
    preserve_hotel = bool(re.search(r"giữ[^,.;]*(?:hotel|khách sạn)", lowered))
    if any(word in lowered for word in ("flight", "chuyến bay", "bay sau", "bay trước")):
        domains.append("flight")
    if any(word in lowered for word in ("hotel", "khách sạn", "resort", "/đêm")):
        domains.append("hotel")
    if any(word in lowered for word in ("ngày", "lịch", "chill", "điểm đến")):
        domains.append("itinerary")
    if any(word in lowered for word in ("budget", "ngân sách", "triệu")):
        domains.append("budget")
    if not domains:
        domains = ["itinerary"]
    patch = heuristic_trip_patch(text)
    return RevisionIntent(
        affected_domains=list(dict.fromkeys(domains)),
        patch=patch,
        preserve_flight=preserve_flight,
        preserve_hotel=preserve_hotel,
        itinerary_instruction=text if "itinerary" in domains else None,
    )


def parse_revision(text: str, current: TripRequest) -> RevisionIntent:
    if _use_offline_fallback():
        return heuristic_revision(text)
    parsed = _managed_parse(
        "revision_router",
        RevisionIntent,
        {"current_request": current.model_dump_json(), "user_message": text},
    )
    return parsed or heuristic_revision(text)
