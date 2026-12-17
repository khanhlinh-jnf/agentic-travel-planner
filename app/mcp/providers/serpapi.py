"""Build SerpApi MCP calls and normalize Google Flights payloads."""

from __future__ import annotations

import re
from datetime import UTC, date, datetime, time
from typing import Any
from urllib.parse import quote_plus, urlparse

from app.config import settings
from app.mcp import client as mcp_client
from app.mcp.providers.mock import city_code
from app.schemas import (
    FlightBookingOffer,
    FlightBookingOptionsResult,
    FlightLeg,
    FlightOption,
    FlightPreferences,
    FlightSearchResult,
    FlightSegment,
    PlaceOption,
    PlaceSearchResult,
)


class InsufficientSerpApiEvidence(RuntimeError):
    """The provider answered, but no usable flight evidence was found."""


def _safe_url(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    return value if urlparse(value).scheme in {"http", "https"} else None


def _integer(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return round(value) if value >= 0 else None
    if isinstance(value, str):
        digits = re.sub(r"[^0-9]", "", value)
        return int(digits) if digits else None
    return None


def _clock(value: Any) -> time | None:
    if not isinstance(value, str):
        return None
    match = re.search(r"(\d{1,2}):(\d{2})", value)
    if not match:
        return None
    try:
        return time(hour=int(match.group(1)), minute=int(match.group(2)))
    except ValueError:
        return None


def _date_time(value: Any) -> datetime | None:
    if not isinstance(value, str):
        return None
    match = re.search(r"\d{4}-\d{2}-\d{2}[ T]\d{1,2}:\d{2}", value)
    if not match:
        return None
    try:
        return datetime.fromisoformat(match.group(0))
    except ValueError:
        return None


def _flight_leg(
    raw: dict[str, Any],
    *,
    direction: str,
    price_per_person: int | None = None,
    adults: int = 1,
) -> FlightLeg | None:
    segments: list[FlightSegment] = []
    for raw_segment in raw.get("flights") or []:
        if not isinstance(raw_segment, dict):
            continue
        departure = raw_segment.get("departure_airport") or {}
        arrival = raw_segment.get("arrival_airport") or {}
        departure_at = _date_time(departure.get("time"))
        arrival_at = _date_time(arrival.get("time"))
        if not departure_at or not arrival_at:
            continue
        segments.append(
            FlightSegment(
                airline=str(raw_segment.get("airline") or "Unknown airline"),
                flight_number=raw_segment.get("flight_number"),
                origin_airport=str(departure.get("id") or "?"),
                origin_airport_name=departure.get("name"),
                destination_airport=str(arrival.get("id") or "?"),
                destination_airport_name=arrival.get("name"),
                departure_at=departure_at,
                arrival_at=arrival_at,
                duration_minutes=_integer(raw_segment.get("duration")),
                aircraft=raw_segment.get("airplane"),
                travel_class=raw_segment.get("travel_class"),
            )
        )
    if not segments:
        return None
    return FlightLeg(
        direction=direction,
        segments=segments,
        duration_minutes=_integer(raw.get("total_duration")),
        stops=len(raw.get("layovers") or []) or max(0, len(segments) - 1),
        price_per_person=price_per_person,
        total_price=price_per_person * adults if price_per_person is not None else None,
    )


def _payload_dict(payload: Any) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise InsufficientSerpApiEvidence("SerpApi MCP returned a non-object payload")
    for key in ("result", "data", "response"):
        nested = payload.get(key)
        if isinstance(nested, dict) and (
            {"best_flights", "other_flights", "booking_options", "flights"}.intersection(nested)
        ):
            return nested
    return payload


def flight_search_params(
    *,
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date | None,
    adults: int,
    preferences: FlightPreferences | None = None,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "engine": "google_flights",
        "departure_id": city_code(origin),
        "arrival_id": city_code(destination),
        "outbound_date": departure_date.isoformat(),
        "type": "1" if return_date else "2",
        "adults": adults,
        "currency": "VND",
        "hl": "vi",
        "gl": "vn",
        "sort_by": "1",
    }
    if return_date:
        params["return_date"] = return_date.isoformat()
    if preferences:
        if preferences.prefer_direct:
            params["stops"] = "1"
        if preferences.max_budget:
            params["max_price"] = max(1, preferences.max_budget // adults)
        if preferences.departure_after or preferences.departure_before:
            start = preferences.departure_after.hour if preferences.departure_after else 0
            end = preferences.departure_before.hour if preferences.departure_before else 23
            params["outbound_times"] = f"{start},{end}"
    return params


def _flight_payload(payload: Any) -> dict[str, Any]:
    body = _payload_dict(payload)
    if (body.get("search_parameters") or {}).get("currency", "VND") != "VND":
        raise InsufficientSerpApiEvidence("Unexpected flight currency")
    return body


def normalize_flight_search(
    payload: Any,
    *,
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date | None,
    adults: int,
) -> FlightSearchResult:
    body = _flight_payload(payload)
    raw_options = [
        *body.get("best_flights", []),
        *body.get("other_flights", []),
    ]
    source_url = (
        _safe_url(
            body.get("search_metadata", {}).get("google_flights_url")
            or body.get("search_metadata", {}).get("google_url")
        )
        or "https://www.google.com/travel/flights"
    )
    observed = datetime.now(UTC)
    results: list[FlightOption] = []
    for raw in raw_options:
        if not isinstance(raw, dict):
            continue
        segments = raw.get("flights") or []
        if not segments or not isinstance(segments, list):
            continue
        first = segments[0] if isinstance(segments[0], dict) else {}
        last = segments[-1] if isinstance(segments[-1], dict) else {}
        price = _integer(raw.get("price"))
        if not price:
            continue
        airlines = list(
            dict.fromkeys(
                str(segment.get("airline"))
                for segment in segments
                if isinstance(segment, dict) and segment.get("airline")
            )
        )
        numbers = [
            str(segment.get("flight_number"))
            for segment in segments
            if isinstance(segment, dict) and segment.get("flight_number")
        ]
        carbon = raw.get("carbon_emissions") or {}
        outbound_leg = _flight_leg(
            raw,
            direction="outbound",
            price_per_person=price if return_date is None else None,
            adults=adults,
        )
        results.append(
            FlightOption(
                id=f"SF{len(results) + 1}",
                airline=" + ".join(airlines) or "Unknown airline",
                flight_number=" / ".join(numbers) or None,
                origin=origin,
                destination=destination,
                departure_date=departure_date,
                return_date=return_date,
                departure_time=_clock((first.get("departure_airport") or {}).get("time")),
                arrival_time=_clock((last.get("arrival_airport") or {}).get("time")),
                duration_minutes=_integer(raw.get("total_duration")),
                stops=len(raw.get("layovers") or []) or max(0, len(segments) - 1),
                price_per_person=price,
                total_price=price * adults,
                source="serpapi",
                source_url=source_url,
                fare_source="google_flights",
                observed_at=observed,
                booking_token=raw.get("booking_token"),
                departure_token=raw.get("departure_token"),
                carbon_emissions_grams=_integer(carbon.get("this_flight")),
                outbound_leg=outbound_leg,
                price_scope="round_trip" if return_date else "one_way",
                price_note=(
                    "SerpApi cung cấp giá khứ hồi gộp, không tách giá từng chiều."
                    if return_date
                    else None
                ),
            )
        )
        if len(results) >= settings.travel_search_max_results:
            break
    if not results:
        raise InsufficientSerpApiEvidence("SerpApi returned no flight with a usable price")
    return FlightSearchResult(source="serpapi", results=results, provider_call_count=1)


async def search_flights_live(
    *,
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date | None,
    adults: int,
    preferences: FlightPreferences | None = None,
) -> FlightSearchResult:
    calls = 0

    async def fetch(params):
        nonlocal calls
        if calls >= settings.max_external_search_calls_per_plan:
            raise InsufficientSerpApiEvidence("Flight search limit reached")
        calls += 1
        try:
            return await mcp_client.call_provider_tool(
                "serpapi", "search", {"params": params, "mode": "complete"}
            )
        except mcp_client.MCPEmptyResponseError as exc:
            raise InsufficientSerpApiEvidence("Empty search response") from exc

    trip = dict(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        adults=adults,
        preferences=preferences,
    )
    try:
        if return_date:
            try:
                result = await _search_round_trip_with_departure_token(fetch=fetch, **trip)
            except InsufficientSerpApiEvidence:
                result = await _search_round_trip_as_two_one_ways(fetch=fetch, **trip)
        else:
            result = await _one_way(fetch=fetch, **trip)
    except InsufficientSerpApiEvidence:
        result = await _explore_fares(fetch=fetch, **trip)
    result.provider_call_count = calls
    return result


async def _one_way(
    *, fetch, origin, destination, departure_date, adults, preferences, return_date=None
):
    route = dict(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=None,
        adults=adults,
    )
    params = flight_search_params(**route, preferences=preferences)
    for deep in (False, True):
        if deep:
            params = {**params, "deep_search": "true"}
        try:
            payload = await fetch(params)
            result = normalize_flight_search(payload, **route)
        except InsufficientSerpApiEvidence:
            if deep:
                raise
            continue
        result.results = [option for option in result.results if option.outbound_leg]
        if result.results:
            return result
    raise InsufficientSerpApiEvidence("No timed one-way flights")


async def _explore_fares(
    *, fetch, origin, destination, departure_date, return_date, adults, preferences
):
    # Explore gives route-level estimates, never a timed or bookable itinerary.
    if preferences and (preferences.departure_after or preferences.departure_before):
        raise InsufficientSerpApiEvidence("Explore cannot verify a departure time constraint")
    params = flight_search_params(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        adults=adults,
        preferences=preferences,
    )
    params["engine"] = "google_travel_explore"
    params.pop("sort_by")
    params.pop("max_price", None)
    body = _payload_dict(await fetch(params))
    query = body.get("search_parameters") or {}
    if (
        body.get("start_date") != params["outbound_date"]
        or body.get("end_date") != params.get("return_date")
        or query.get("currency") != "VND"
        or str(query.get("adults", 1)) != str(adults)
        or str(query.get("type")) != params["type"]
    ):
        raise InsufficientSerpApiEvidence("Unverified dates, currency or passengers")
    url = _safe_url(body.get("google_flights_link"))
    if url and urlparse(url).hostname not in {"google.com", "www.google.com"}:
        url = None
    seen = set()
    results = []
    note = (
        "Google Travel Explore chỉ cung cấp giá tham khảo cho hành trình. "
        "Chưa có giờ bay và số hiệu chuyến. Hãy kiểm tra lại giá cho cả nhóm."
    )
    for raw in body.get("flights") or []:
        if not isinstance(raw, dict):
            continue
        price = raw.get("price")
        airline = raw.get("airline")
        stops = _integer(raw.get("number_of_stops"))
        duration = _integer(raw.get("duration"))
        if (
            (raw.get("departure_airport") or {}).get("id") != params["departure_id"]
            or (raw.get("arrival_airport") or {}).get("id") != params["arrival_id"]
            or not isinstance(airline, str)
            or not airline.strip()
            or type(price) is not int
            or price <= 0
            or (params.get("stops") == "1" and stops != 0)
            or (preferences and preferences.max_budget and price > preferences.max_budget)
            or (
                preferences
                and preferences.airline
                and preferences.airline.casefold() not in airline.casefold()
            )
        ):
            continue
        identity = (airline, price, duration, stops)
        if identity in seen:
            continue
        seen.add(identity)
        results.append(
            FlightOption(
                id=f"EX{len(results) + 1}",
                source="serpapi",
                fare_source="google_travel_explore",
                source_url=url,
                airline=airline,
                origin=origin,
                destination=destination,
                departure_date=departure_date,
                return_date=return_date,
                duration_minutes=duration,
                stops=stops,
                total_price=price,
                price_per_person=round(price / adults),
                price_scope="round_trip" if return_date else "one_way",
                price_note=note,
            )
        )
        if len(results) >= settings.travel_search_max_results:
            break
    if not results:
        raise InsufficientSerpApiEvidence("No verified Explore fare")
    return FlightSearchResult(source="serpapi", results=results, warning=note)


async def _search_round_trip_with_departure_token(
    *,
    fetch,
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date,
    adults: int,
    preferences: FlightPreferences | None,
) -> FlightSearchResult:
    params = flight_search_params(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        adults=adults,
        preferences=preferences,
    )
    payload = await fetch(params)
    outbound = normalize_flight_search(
        payload,
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        adults=adults,
    )

    selected_outbound = next(
        (item for item in outbound.results if item.departure_token and item.outbound_leg), None
    )
    if not selected_outbound:
        raise InsufficientSerpApiEvidence("No timed outbound flight with departure token")
    return_payload = await fetch({**params, "departure_token": selected_outbound.departure_token})
    return_body = _flight_payload(return_payload)
    raw_returns = [
        *return_body.get("best_flights", []),
        *return_body.get("other_flights", []),
    ]
    combinations: list[FlightOption] = []
    for raw in raw_returns:
        if not isinstance(raw, dict):
            continue
        price = _integer(raw.get("price"))
        return_leg = _flight_leg(raw, direction="return")
        if not price or not return_leg:
            continue
        outbound_numbers = [
            segment.flight_number
            for segment in selected_outbound.outbound_leg.segments
            if segment.flight_number
        ]
        return_numbers = [
            segment.flight_number for segment in return_leg.segments if segment.flight_number
        ]
        airlines = list(
            dict.fromkeys(
                [
                    *(segment.airline for segment in selected_outbound.outbound_leg.segments),
                    *(segment.airline for segment in return_leg.segments),
                ]
            )
        )
        combinations.append(
            selected_outbound.model_copy(
                update={
                    "id": f"SF{len(combinations) + 1}",
                    "airline": " + ".join(airlines),
                    "flight_number": " / ".join([*outbound_numbers, *return_numbers]) or None,
                    "price_per_person": price,
                    "total_price": price * adults,
                    "booking_token": raw.get("booking_token"),
                    "return_leg": return_leg,
                    "price_scope": "round_trip",
                    "price_note": (
                        "Giá là tổng khứ hồi; Google Flights không tách giá riêng từng chiều."
                    ),
                }
            )
        )
        if len(combinations) >= settings.travel_search_max_results:
            break
    if not combinations:
        raise InsufficientSerpApiEvidence("SerpApi returned no usable return-flight option")
    return FlightSearchResult(
        source="serpapi",
        results=combinations,
        provider_call_count=2,
        warning=(
            "Các lựa chọn đang ghép với chuyến đi được xếp hạng cao nhất; "
            "giá hiển thị là tổng khứ hồi."
        ),
    )


async def _search_round_trip_as_two_one_ways(
    *,
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date,
    adults: int,
    preferences: FlightPreferences | None,
    fetch,
) -> FlightSearchResult:
    """Keep a successful leg and only retry the leg with insufficient data."""
    outbound = await _one_way(
        fetch=fetch,
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        adults=adults,
        preferences=preferences,
    )
    returning = await _one_way(
        fetch=fetch,
        origin=destination,
        destination=origin,
        departure_date=return_date,
        adults=adults,
        preferences=preferences,
    )
    combinations: list[FlightOption] = []
    for outbound_option in outbound.results:
        if not outbound_option.outbound_leg:
            continue
        for return_option in returning.results:
            if not return_option.outbound_leg:
                continue
            return_leg = return_option.outbound_leg.model_copy(update={"direction": "return"})
            airlines = list(
                dict.fromkeys(
                    [
                        *(segment.airline for segment in outbound_option.outbound_leg.segments),
                        *(segment.airline for segment in return_leg.segments),
                    ]
                )
            )
            numbers = [
                *(segment.flight_number for segment in outbound_option.outbound_leg.segments),
                *(segment.flight_number for segment in return_leg.segments),
            ]
            price_per_person = outbound_option.price_per_person + return_option.price_per_person
            combinations.append(
                outbound_option.model_copy(
                    update={
                        "id": f"SF{len(combinations) + 1}",
                        "airline": " + ".join(airlines),
                        "flight_number": " / ".join(number for number in numbers if number) or None,
                        "return_date": return_date,
                        "price_per_person": price_per_person,
                        "total_price": price_per_person * adults,
                        "return_leg": return_leg,
                        "price_scope": "round_trip",
                        "fare_source": "separate_tickets",
                        "booking_token": None,
                        "departure_token": None,
                        "price_note": "Tổng giá hai vé một chiều. Cần kiểm tra từng vé riêng.",
                    }
                )
            )
            if len(combinations) >= settings.travel_search_max_results:
                break
        if len(combinations) >= settings.travel_search_max_results:
            break
    if not combinations:
        raise InsufficientSerpApiEvidence("SerpApi returned no usable one-way combination")
    return FlightSearchResult(
        source="serpapi",
        results=combinations,
        warning="Chưa đủ dữ liệu vé khứ hồi. Đã ghép hai kết quả một chiều từ Google Flights.",
    )


def normalize_places(payload: Any) -> list[PlaceOption]:
    if not isinstance(payload, dict):
        return []
    body = payload
    for key in ("result", "data", "response"):
        nested = body.get(key)
        if isinstance(nested, dict) and ("local_results" in nested or "place_results" in nested):
            body = nested
            break
    raw_places = body.get("local_results") or []
    if isinstance(body.get("place_results"), dict):
        raw_places = [body["place_results"], *raw_places]
    observed = datetime.now(UTC)
    results: list[PlaceOption] = []
    for raw in raw_places:
        if not isinstance(raw, dict) or not raw.get("title"):
            continue
        name = str(raw["title"])
        address = raw.get("address")
        maps_query = quote_plus(f"{name} {address or ''}")
        maps_url = f"https://www.google.com/maps/search/?api=1&query={maps_query}"
        try:
            rating = float(raw["rating"]) if raw.get("rating") is not None else None
        except (TypeError, ValueError):
            rating = None
        if rating is not None and not 0 <= rating <= 5:
            rating = None
        category = raw.get("type")
        if isinstance(category, list):
            category = ", ".join(str(value) for value in category)
        results.append(
            PlaceOption(
                id=f"SP{len(results) + 1}",
                name=name,
                category=category,
                address=address,
                rating=rating,
                review_count=_integer(raw.get("reviews")),
                price_level=raw.get("price"),
                source="serpapi",
                source_url=maps_url,
                image_url=_safe_url(raw.get("thumbnail") or raw.get("image")),
                observed_at=observed,
            )
        )
        if len(results) >= 8:
            break
    return results


async def search_places_live(*, destination: str) -> PlaceSearchResult:
    payload = await mcp_client.call_provider_tool(
        "serpapi",
        "search",
        {
            "params": {
                "engine": "google_maps",
                "type": "search",
                # Combining attractions and restaurants into one long query can
                # produce "Failed to retrieve maps results" for Vietnamese cities.
                "q": f"địa điểm tham quan {destination}",
                "hl": "vi",
                "gl": "vn",
            },
            "mode": "complete",
        },
    )
    results = normalize_places(payload)
    calls = 1
    area_result = results and all(
        place.name.casefold() == destination.strip().casefold()
        and re.search(
            r"đảo|island|city|tỉnh|province|country|thành phố", place.category or "", re.I
        )
        for place in results
    )
    if not results or area_result:
        params = {
            "engine": "google_maps",
            "type": "search",
            "q": f"tourist attractions in {destination}",
            "hl": "vi",
            "gl": "vn",
        }
        detail = payload.get("place_results") if isinstance(payload, dict) else None
        coordinates = detail.get("gps_coordinates") if isinstance(detail, dict) else None
        coordinates = coordinates if isinstance(coordinates, dict) else {}
        lat, lon = coordinates.get("latitude"), coordinates.get("longitude")
        if isinstance(lat, (int, float)) and isinstance(lon, (int, float)):
            params["ll"] = f"@{lat},{lon},11z"
        payload = await mcp_client.call_provider_tool(
            "serpapi", "search", {"params": params, "mode": "complete"}
        )
        calls += 1
        results = normalize_places(payload)
        results = [p for p in results if p.name.casefold() != destination.strip().casefold()]
    warning = (
        None
        if results
        else "Google Maps chưa trả về điểm tham quan; đang giữ các nhà hàng tìm được."
    )
    try:
        calls += 1
        meals = normalize_places(
            await mcp_client.call_provider_tool(
                "serpapi",
                "search",
                {
                    "params": {
                        "engine": "google_maps",
                        "type": "search",
                        "q": f"nhà hàng {destination}",
                        "hl": "vi",
                        "gl": "vn",
                    },
                    "mode": "complete",
                },
            )
        )
        if meals:
            seen = {item.name.casefold() for item in results}
            results.extend(item for item in meals if item.name.casefold() not in seen)
        else:
            warning = (
                "Google Maps chưa trả về nhà hàng. Kiểm tra lại các gợi ý ăn uống trước khi đi."
            )
    except Exception:
        warning = (
            "Chưa tra được nhà hàng qua Google Maps. Kiểm tra giờ mở cửa và thực đơn trước khi đi."
        )
    if not results:
        raise InsufficientSerpApiEvidence("SerpApi Google Maps returned no usable place")
    results = [
        item.model_copy(update={"id": f"SP{index + 1}"}) for index, item in enumerate(results)
    ]
    return PlaceSearchResult(
        source="serpapi", results=results, warning=warning, provider_call_count=calls
    )


def _booking_offer(raw: dict[str, Any], currency: str, direction: str) -> FlightBookingOffer | None:
    seller = raw.get("book_with")
    if not seller:
        return None
    request = raw.get("booking_request") or {}
    post_data = request.get("post_data") if isinstance(request, dict) else None
    direct_url = request.get("url") if isinstance(request, dict) and not post_data else None
    baggage = raw.get("baggage_prices") or []
    if isinstance(baggage, str):
        baggage = [baggage]
    return FlightBookingOffer(
        seller=str(seller),
        price=_integer(raw.get("price")),
        currency=currency,
        marketed_as=[str(value) for value in raw.get("marketed_as") or []],
        baggage=[str(value) for value in baggage],
        is_airline=bool(raw.get("airline", False)),
        booking_url=_safe_url(direct_url),
        requires_provider_form=bool(post_data),
        direction=direction,
    )


def normalize_booking_options(payload: Any) -> list[FlightBookingOffer]:
    body = _payload_dict(payload)
    offers: list[FlightBookingOffer] = []
    for option in body.get("booking_options", []):
        if not isinstance(option, dict):
            continue
        for key in ("together", "departing", "returning"):
            raw = option.get(key)
            if isinstance(raw, dict):
                direction = {
                    "together": "round_trip",
                    "departing": "outbound",
                    "returning": "return",
                }[key]
                offer = _booking_offer(raw, "VND", direction)
                if offer:
                    offers.append(offer)
    return offers[: settings.travel_search_max_results]


async def flight_booking_options_live(
    *,
    flight: FlightOption,
    origin: str,
    destination: str,
    departure_date: date,
    return_date: date | None,
    adults: int,
) -> FlightBookingOptionsResult:
    params = flight_search_params(
        origin=origin,
        destination=destination,
        departure_date=departure_date,
        return_date=return_date,
        adults=adults,
    )
    booking_token = flight.booking_token
    calls = 0
    warning: str | None = None
    if not booking_token and flight.departure_token:
        return_params = {**params, "departure_token": flight.departure_token}
        returned = await mcp_client.call_provider_tool(
            "serpapi", "search", {"params": return_params, "mode": "complete"}
        )
        calls += 1
        returned_body = _payload_dict(returned)
        candidates = [
            *returned_body.get("best_flights", []),
            *returned_body.get("other_flights", []),
        ]
        booking_token = next(
            (
                candidate.get("booking_token")
                for candidate in candidates
                if isinstance(candidate, dict) and candidate.get("booking_token")
            ),
            None,
        )
        warning = "Demo ghép lựa chọn chiều về được SerpApi xếp đầu tiên trước khi lấy seller."
    if not booking_token:
        raise InsufficientSerpApiEvidence("Selected flight has no booking token")

    booking_params = {**params, "booking_token": booking_token}
    payload = await mcp_client.call_provider_tool(
        "serpapi", "search", {"params": booking_params, "mode": "complete"}
    )
    calls += 1
    offers = normalize_booking_options(payload)
    if not offers:
        raise InsufficientSerpApiEvidence("SerpApi returned no usable booking options")
    safety = "Chỉ hiển thị lựa chọn; giá chưa được giữ và ứng dụng không gửi yêu cầu đặt vé."
    warning = f"{warning} {safety}" if warning else safety
    return FlightBookingOptionsResult(
        source="serpapi",
        warning=warning,
        results=offers,
        provider_call_count=calls,
    )
