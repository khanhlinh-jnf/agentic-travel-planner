"""Google Hotels through the existing SerpApi MCP connection, with a short search cache."""

from __future__ import annotations

import hashlib
import json
import math
from collections import OrderedDict
from datetime import UTC, date, datetime
from time import monotonic
from typing import Any
from urllib.parse import quote_plus, urlparse

from app.config import settings
from app.mcp import client as mcp_client
from app.schemas import HotelDetailResult, HotelOption, HotelSearchResult
from app.services.observability import emit

_cache: OrderedDict[str, tuple[float, HotelSearchResult]] = OrderedDict()
_WARNING = (
    "Giá Google Hotels là giá tham khảo; kiểm tra tổng tiền, thuế và phòng trước khi đặt."
)


class InsufficientHotelEvidence(RuntimeError):
    """No usable hotel prices in the requested currency were returned."""


def _number(value: Any) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return value if value >= 0 else None
    return None


def _rate(value: Any) -> int | None:
    if not isinstance(value, dict):
        return None
    for key in ("extracted_after_taxes_fees", "extracted_lowest", "extracted_display_price"):
        number = _number(value.get(key))
        if number is not None and number > 0:
            return round(number)
    return None


def _safe_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    parsed = urlparse(value)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname
            or parsed.username or parsed.password or "api_key=" in parsed.query.lower()
            or parsed.hostname == "serpapi.com" or parsed.hostname.endswith(".serpapi.com")):
        return None
    return value


def normalize_hotels(
    payload: Any, *, destination: str, check_in_date: date, check_out_date: date,
) -> list[HotelOption]:
    if not isinstance(payload, dict) or payload.get("error"):
        raise InsufficientHotelEvidence("Google Hotels returned no usable hotel response")
    if payload.get("search_parameters", {}).get("currency") != "VND":
        raise InsufficientHotelEvidence("Google Hotels response currency was not VND")
    nights = (check_out_date - check_in_date).days
    if nights < 1:
        raise InsufficientHotelEvidence("Hotel dates must include at least one night")
    rows = payload.get("properties")
    if not isinstance(rows, list):
        rows = [payload] if payload.get("name") else []
    observed = datetime.now(UTC)
    results = []
    seen = set()
    for raw in rows:
        if not isinstance(raw, dict) or raw.get("type") not in {None, "hotel"}:
            continue
        name = raw.get("name")
        nightly, total = _rate(raw.get("rate_per_night")), _rate(raw.get("total_rate"))
        if not isinstance(name, str) or not name.strip() or (nightly is None and total is None):
            continue
        nightly = nightly if nightly is not None else round(total / nights)
        total = total if total is not None else nightly * nights
        token = raw.get("property_token")
        token = token if isinstance(token, str) and token else None
        identity = token or f"{name.strip()}|{raw.get('link', '')}"
        option_id = "GH" + hashlib.sha256(identity.encode()).hexdigest()[:16]
        if option_id in seen:
            continue
        seen.add(option_id)
        rating = _number(raw.get("overall_rating"))
        stars = _number(raw.get("extracted_hotel_class"))
        if stars is None:
            stars = _number(raw.get("hotel_class"))
        images = raw.get("images") or []
        photo = next((
            _safe_url(image.get("thumbnail")) or _safe_url(image.get("original_image"))
            for image in images if isinstance(image, dict)
            and (_safe_url(image.get("thumbnail")) or _safe_url(image.get("original_image")))
        ), None)
        amenities = raw.get("amenities") or []
        amenities = amenities if isinstance(amenities, list) else []
        reviews = _number(raw.get("reviews"))
        address = raw.get("address")
        results.append(HotelOption(
            id=option_id, name=name.strip(), destination=destination,
            area=address if isinstance(address, str) else None,
            rating=rating if rating is not None and rating <= 5 else None, rating_scale=5,
            stars=int(stars) if stars is not None and stars in {1, 2, 3, 4, 5} else None,
            nightly_price=nightly, total_price=total, nights=nights,
            amenities=[item for item in amenities if isinstance(item, str)],
            review_count=round(reviews) if reviews is not None else None,
            source="serpapi", property_token=token, image_url=photo,
            source_url=_safe_url(raw.get("link")) or (
                "https://www.google.com/travel/hotels?q="
                + quote_plus(f"{name.strip()} {destination}") + "&hl=vi&curr=VND"
            ), observed_at=observed,
        ))
        if len(results) >= settings.travel_search_max_results:
            break
    return results


def _params(destination: str, check_in_date: date, check_out_date: date, adults: int) -> dict:
    return {
        "engine": "google_hotels", "q": f"hotels in {destination}",
        "check_in_date": check_in_date.isoformat(), "check_out_date": check_out_date.isoformat(),
        "adults": adults, "currency": "VND", "hl": "vi", "gl": "vn",
    }


async def search_hotels_live(
    *, destination: str, check_in_date: date, check_out_date: date,
    adults: int, max_price: int | None,
) -> HotelSearchResult:
    params = _params(destination, check_in_date, check_out_date, adults)
    params["sort_by"] = "3"
    if max_price is not None:
        params["max_price"] = max_price
    key = hashlib.sha256((settings.serpapi_mcp_url + "\0" + settings.serpapi_api_key
                          + "\0" + json.dumps(params, sort_keys=True)).encode()).hexdigest()
    cached = _cache.get(key)
    if settings.hotel_search_cache_ttl and cached and cached[0] > monotonic():
        _cache.move_to_end(key)
        emit("hotel_agent", "success", kind="cache",
             detail="Dùng kết quả khách sạn đã tra cứu gần đây; chưa gọi MCP thêm.")
        return cached[1].model_copy(deep=True, update={
            "provider_call_count": 0,
            "warning": _WARNING + " Đang dùng kết quả đã lưu ngắn hạn, không phải lượt tra mới.",
        })
    payload = await mcp_client.call_provider_tool(
        "serpapi", "search", {"params": params, "mode": "complete"},
    )
    results = normalize_hotels(payload, destination=destination,
                               check_in_date=check_in_date, check_out_date=check_out_date)
    if not results:
        raise InsufficientHotelEvidence("Google Hotels returned no hotel with a usable VND price")
    result = HotelSearchResult(
        source="serpapi", results=results, warning=_WARNING, provider_call_count=1,
    )
    if settings.hotel_search_cache_ttl:
        _cache[key] = (monotonic() + settings.hotel_search_cache_ttl, result.model_copy(deep=True))
        _cache.move_to_end(key)
        while len(_cache) > 64:
            _cache.popitem(last=False)
    return result


async def get_hotel_detail_live(
    *, hotel: HotelOption, destination: str, check_in_date: date,
    check_out_date: date, adults: int,
) -> HotelDetailResult:
    if not hotel.property_token:
        raise InsufficientHotelEvidence("No property token was supplied for this hotel")
    params = _params(destination, check_in_date, check_out_date, adults)
    params.update(property_token=hotel.property_token, no_cache=True)
    payload = await mcp_client.call_provider_tool(
        "serpapi", "search", {"params": params, "mode": "complete"},
    )
    results = normalize_hotels(payload, destination=destination,
                               check_in_date=check_in_date, check_out_date=check_out_date)
    if not results or (results[0].property_token
                       and results[0].property_token != hotel.property_token):
        raise InsufficientHotelEvidence("Google Hotels returned no matching property")
    refreshed = results[0].model_copy(update={
        "id": hotel.id, "property_token": hotel.property_token,
    })
    return HotelDetailResult(
        source="serpapi", hotel=refreshed, warning=_WARNING, provider_call_count=1,
        observed_at=refreshed.observed_at,
    )


def reset_cache() -> None:
    _cache.clear()
