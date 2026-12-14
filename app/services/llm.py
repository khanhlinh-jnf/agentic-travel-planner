"""Provider-selected Gemini/OpenAI calls with explicit offline mode."""

from __future__ import annotations

import json
import re
from datetime import date, time, timedelta
from functools import lru_cache
from time import perf_counter
from types import SimpleNamespace

from openai import LengthFinishReasonError, OpenAI

from app.config import settings
from app.prompts import registry
from app.schemas import (
    FlightOption,
    HotelOption,
    ItineraryActivity,
    ItineraryDay,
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


@lru_cache(maxsize=1)
def _client() -> OpenAI:
    if not settings.primary_api_key:
        raise RuntimeError("OPENAI_API_KEYS chưa được cấu hình")
    return OpenAI(api_key=settings.primary_api_key, max_retries=0, timeout=120)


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


def live_model_available() -> bool:
    return bool(
        configured_keys(settings) if settings.llm_provider == "gemini" else settings.primary_api_key
    )


def _use_offline_fallback() -> bool:
    if settings.use_mock_llm:
        return True
    if settings.llm_provider == "gemini" and not live_model_available():
        raise LLMConfigurationError("Chưa có GEMINI_API_KEY hoặc GEMINI_API_KEYS trong .env.")
    return not live_model_available()


def _model_for_prompt(prompt):
    model = prompt.config.get("model") or settings.llm_model
    mismatch = (
        settings.llm_provider == "gemini" and not model.startswith("gemini-")
    ) or (settings.llm_provider == "openai" and model.startswith("gemini-"))
    if mismatch:
        raise LLMConfigurationError("LLM_MODEL không khớp LLM_PROVIDER. Kiểm tra cấu hình .env.")
    return model


def _gemini_generate(messages, schema, model, cap):
    from google.genai import types

    system = "\n".join(message["content"] for message in messages if message["role"] == "system")
    contents = [
        types.Content(
            role="model" if message["role"] == "assistant" else "user",
            parts=[types.Part.from_text(text=message["content"])],
        )
        for message in messages if message["role"] != "system"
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
        _record_live_call()
        response = client.models.generate_content(
            model=model, contents=contents, config=config
        )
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
        raise LLMProviderError("Chưa nhận được phản hồi từ Gemini. Hãy thử lại sau.") from exc
    usage = getattr(response, "usage_metadata", None)
    normalized = None if usage is None else SimpleNamespace(
        prompt_tokens=getattr(usage, "prompt_token_count", 0) or 0,
        completion_tokens=(getattr(usage, "candidates_token_count", 0) or 0)
        + (getattr(usage, "thoughts_token_count", 0) or 0),
        prompt_tokens_details=SimpleNamespace(
            cached_tokens=getattr(usage, "cached_content_token_count", 0) or 0
        ),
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


def _managed_parse(name, schema, variables, *, token_limit=None):
    from app.services.model_pipeline import execute_model_call

    prompt = registry().get(name)
    model = _model_for_prompt(prompt)
    cap = min(5000, token_limit or int(prompt.config["max_completion_tokens"]))
    return execute_model_call(prompt, schema, variables, model=model,
        params={"max_completion_tokens": cap, "provider": settings.llm_provider},
        call=lambda: _provider_parse(name, schema, variables, token_limit=token_limit))


def _provider_parse(name, schema, variables, *, token_limit=None):
    prompt = registry().get(name)
    messages = prompt.compile(**variables)
    if prompt.config["response_schema"] != schema.__name__:
        raise ValueError("Prompt and Python response schema mismatch")
    model = _model_for_prompt(prompt)
    cap = min(5000, token_limit or int(prompt.config["max_completion_tokens"]))
    metadata = {
        "provider": settings.llm_provider,
        "prompt": prompt.reference(), "max_completion_tokens": cap,
    }
    if prompt.fallback_reason:
        emit(name, "fallback", kind="prompt", detail=prompt.fallback_reason)
    started = perf_counter()
    with observation(
        name, "generation", model=model, metadata=metadata,
        prompt=prompt.remote,
        input=messages if settings.telemetry_capture_content else {"captured": False},
    ) as span:
        try:
            if settings.llm_provider == "gemini":
                response = _gemini_generate(messages, schema, model, cap)
            else:
                _record_live_call()
                response = _client().chat.completions.parse(
                    model=model, messages=messages, response_format=schema,
                    max_completion_tokens=cap,
                )
        except Exception as exc:
            record = record_usage(
                getattr(exc, "completion", None), model=model, prompt=prompt,
                error=type(exc).__name__,
            )
            _update_generation(span, record)
            record["duration_ms"] = round((perf_counter() - started) * 1000)
            record["provider"] = settings.llm_provider
            update_span(span, level="ERROR", status_message=type(exc).__name__)
            raise
        record = record_usage(response, model=model, prompt=prompt)
        record["duration_ms"] = round((perf_counter() - started) * 1000)
        record["provider"] = settings.llm_provider
        _update_generation(span, record)
        parsed = response.choices[0].message.parsed
        if settings.telemetry_capture_content and parsed is not None:
            update_span(span, output=parsed.model_dump(mode="json"))
        return parsed


def _update_generation(span, record):
    if not record["usage_available"]:
        return
    update = {"usage_details": {
        "input": record["input_tokens"] - record["cached_input_tokens"],
        "cached_input": record["cached_input_tokens"],
        "output": record["output_tokens"],
    }}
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
            "max_nightly_price": round(
                float(nightly_match.group(1).replace(",", ".")) * 1_000_000
            )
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
        "trip_intake", TripRequestPatch,
        {"today": today, "current_request": current_json, "user_message": text},
    )
    return parsed or heuristic_trip_patch(text, current)


def _fallback_narrative(
    request: TripRequest,
    places: list[PlaceOption] | None = None,
    revision_instruction: str = "",
) -> PlanNarrative:
    assert request.departure_date and request.duration_days and request.destination
    interests = request.interests or ["điểm nổi bật", "ẩm thực địa phương"]
    days = []
    place_options = places or []

    def activity_place(index: int) -> dict:
        if not place_options:
            return {}
        place = place_options[index % len(place_options)]
        return {
            "place_name": place.name,
            "address": place.address,
            "rating": place.rating,
            "review_count": place.review_count,
            "maps_url": place.source_url,
            "place_source": place.source,
        }
    for index in range(request.duration_days):
        current_date = request.departure_date + timedelta(days=index)
        if index == 0:
            activities = [
                ItineraryActivity(
                    time_of_day="afternoon",
                    title="Nhận phòng và làm quen khu vực",
                    description=f"Di chuyển nhẹ quanh khu lưu trú tại {request.destination}.",
                ),
                ItineraryActivity(
                    time_of_day="evening",
                    title=(place_options[0].name if place_options else "Ẩm thực địa phương"),
                    description="Dùng bữa tại địa điểm cụ thể; kiểm tra giờ mở cửa trước khi đi.",
                    estimated_cost_per_person=180_000,
                    needs_verification=True,
                    **activity_place(0),
                ),
            ]
        elif index == request.duration_days - 1:
            activities = [
                ItineraryActivity(
                    time_of_day="morning",
                    title="Buổi sáng tự do",
                    description="Mua quà hoặc thư giãn trước giờ trả phòng.",
                )
            ]
        else:
            interest = interests[(index - 1) % len(interests)]
            activities = [
                ItineraryActivity(
                    time_of_day="morning",
                    title=(
                        place_options[index % len(place_options)].name
                        if place_options
                        else f"Khám phá {interest}"
                    ),
                    description=(
                        f"Trải nghiệm {interest} tại một địa điểm cụ thể "
                        f"ở {request.destination}."
                    ),
                    estimated_cost_per_person=150_000,
                    needs_verification=True,
                    **activity_place(index),
                ),
                ItineraryActivity(
                    time_of_day="afternoon",
                    title="Khám phá khu trung tâm",
                    description="Đi bộ, nghỉ ngơi và linh hoạt theo thời tiết thực tế.",
                ),
            ]
        days.append(
            ItineraryDay(
                day=index + 1,
                date=current_date,
                title=f"Ngày {index + 1}: {request.destination}",
                activities=activities,
            )
        )
    rationale = "Ưu tiên lịch trình cân bằng, ngân sách rõ ràng và thời gian nghỉ hợp lý."
    if revision_instruction:
        rationale += f" Đã áp dụng yêu cầu sửa: {revision_instruction}"
    return PlanNarrative(
        itinerary=days,
        rationale=rationale,
        warnings=["Lịch trình offline dùng kiến thức chung; hãy xác minh thông tin realtime."],
    )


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
                "source_url",
            },
        )
        for place in (places or [])[:6]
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
        5_000,
        max(settings.llm_max_completion_tokens, 1_200 + (request.duration_days or 1) * 450),
    )
    try:
        parsed = _managed_parse(
            "itinerary_planner", PlanNarrative,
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
    return parsed or _fallback_narrative(
        request, places, revision_instruction
    )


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
        "revision_router", RevisionIntent,
        {"current_request": current.model_dump_json(), "user_message": text},
    )
    return parsed or heuristic_revision(text)
