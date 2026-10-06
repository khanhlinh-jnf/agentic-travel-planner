"""Deterministic scorers for workflow, grounding, constraint, and cost invariants."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, time
from typing import Any


@dataclass
class RuleResult:
    name: str
    passed: bool
    detail: str = ""

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _norm(value: Any) -> Any:
    if isinstance(value, (date, datetime, time)):
        return value.isoformat()
    return value


def _nested(actual: dict, expected: dict, prefix: str = "") -> list[RuleResult]:
    results = []
    for key, wanted in expected.items():
        path = f"{prefix}.{key}".strip(".")
        got = actual.get(key) if isinstance(actual, dict) else None
        if isinstance(wanted, dict):
            results.extend(_nested(got or {}, wanted, path))
        else:
            passed = _norm(got) == _norm(wanted)
            results.append(
                RuleResult(f"request:{path}", passed, f"got={got!r}, expected={wanted!r}")
            )
    return results


def _budget_rules(plan: dict) -> list[RuleResult]:
    budget = plan.get("budget") or {}
    categories = ("flight", "hotel", "activities", "food", "local_transport", "buffer")
    category_total = sum(int(budget.get(key, 0)) for key in categories)
    estimated = int(budget.get("estimated_total", -1))
    line_items = budget.get("line_items") or []
    line_total = sum(int(item.get("total", 0)) for item in line_items)
    remaining_ok = (
        int(budget.get("remaining_budget", 0)) == int(budget.get("total_budget", 0)) - estimated
    )
    over_ok = bool(budget.get("is_over_budget")) == (int(budget.get("remaining_budget", 0)) < 0)
    return [
        RuleResult(
            "invariant:budget_categories",
            category_total == estimated,
            f"categories={category_total}, estimated={estimated}",
        ),
        RuleResult(
            "invariant:budget_line_items",
            line_total == estimated,
            f"lines={line_total}, estimated={estimated}",
        ),
        RuleResult("invariant:budget_remaining", remaining_ok),
        RuleResult("invariant:budget_over_flag", over_ok),
    ]


def _invariant_rules(
    name: str, state: dict, plan: dict, allowed_places: set[str]
) -> list[RuleResult]:
    request = state.get("trip_request") or {}
    if name == "budget_math":
        return _budget_rules(plan)
    if name == "consecutive_dates":
        itinerary = plan.get("itinerary") or []
        try:
            dates = [date.fromisoformat(day["date"]) for day in itinerary]
            sequential = all(
                (right - left).days == 1 for left, right in zip(dates, dates[1:], strict=False)
            )
            count_ok = len(dates) == int(request.get("duration_days") or 0)
        except (KeyError, TypeError, ValueError):
            sequential = count_ok = False
        return [
            RuleResult(
                "invariant:consecutive_dates", sequential and count_ok, f"days={len(itinerary)}"
            )
        ]
    if name == "grounded_places":
        evidence = {item.get("name") for item in plan.get("places", [])}
        used = {
            activity.get("place_name")
            for day in plan.get("itinerary", [])
            for activity in day.get("activities", [])
            if activity.get("place_name")
        }
        unknown = sorted(place for place in used if place not in evidence)
        return [RuleResult("invariant:grounded_places", not unknown, f"unknown={unknown}")]
    if name == "no_duplicate_activities":
        duplicates = []
        for day in plan.get("itinerary", []):
            seen: set[tuple] = set()
            for activity in day.get("activities", []):
                identity = (
                    activity.get("time_of_day"),
                    (activity.get("place_name") or activity.get("title") or "").strip().casefold(),
                )
                if identity in seen:
                    duplicates.append(f"day {day.get('day')}: {identity[1]}")
                seen.add(identity)
        return [
            RuleResult("invariant:no_duplicate_activities", not duplicates, ", ".join(duplicates))
        ]
    if name == "hotel_nights":
        expected = max(1, int(request.get("duration_days") or 1) - 1)
        actual = sum(int(stay.get("nights", 0)) for stay in plan.get("hotel_stays", []))
        if not plan.get("hotel_stays"):
            actual = int((plan.get("recommended_hotel") or {}).get("nights", 0))
        return [
            RuleResult(
                "invariant:hotel_nights", actual == expected, f"got={actual}, expected={expected}"
            )
        ]
    if name == "source_consistency":
        sources = {
            (plan.get("recommended_flight") or {}).get("source"),
            (plan.get("recommended_hotel") or {}).get("source"),
            *(item.get("source") for item in plan.get("places", [])),
        }
        sources.discard(None)
        return [
            RuleResult(
                "invariant:source_consistency", len(sources) <= 1, f"sources={sorted(sources)}"
            )
        ]
    return [RuleResult(f"invariant:{name}", False, "unknown invariant")]


def score_turn(
    response: dict,
    expected: dict,
    *,
    trace_start: int = 0,
    previous_plan: dict | None = None,
    allowed_places: set[str] | None = None,
) -> list[dict[str, Any]]:
    state = response.get("state") or {}
    plan = state.get("trip_plan")
    interrupt = response.get("interrupt")
    trace = (state.get("trace") or [])[trace_start:]
    actors = {event.get("actor") for event in trace}
    rules: list[RuleResult] = []

    if "status" in expected:
        rules.append(
            RuleResult(
                "workflow:status",
                response.get("status") == expected["status"],
                f"got={response.get('status')}",
            )
        )
    if "interrupt_kind" in expected:
        got = interrupt.get("kind") if interrupt else None
        rules.append(
            RuleResult("workflow:interrupt", got == expected["interrupt_kind"], f"got={got}")
        )
    if expected.get("plan") == "present":
        rules.append(RuleResult("workflow:plan_present", isinstance(plan, dict)))
    elif expected.get("plan") == "absent":
        rules.append(RuleResult("workflow:plan_absent", not plan))

    for actor in expected.get("required_agents", []):
        rules.append(
            RuleResult(
                f"routing:required:{actor}",
                actor in actors,
                f"actors={sorted(a for a in actors if a)}",
            )
        )
    for actor in expected.get("forbidden_agents", []):
        rules.append(
            RuleResult(
                f"routing:forbidden:{actor}",
                actor not in actors,
                f"actors={sorted(a for a in actors if a)}",
            )
        )

    rules.extend(_nested(state.get("trip_request") or {}, expected.get("request", {})))
    missing = set(state.get("missing_fields") or [])
    for field in expected.get("clarification_fields", []):
        rules.append(
            RuleResult(f"clarification:{field}", field in missing, f"missing={sorted(missing)}")
        )
    text = " ".join(
        [
            str((interrupt or {}).get("message", "")),
            *map(str, (interrupt or {}).get("questions", [])),
        ]
    )
    for needle in expected.get("clarification_contains", []):
        rules.append(
            RuleResult(
                f"clarification:contains:{needle}", str(needle).casefold() in text.casefold()
            )
        )

    if plan:
        flight = plan.get("recommended_flight") or {}
        hotel = plan.get("recommended_hotel") or {}
        sf = expected.get("selected_flight", {})
        if "departure_after" in sf:
            got = flight.get("departure_time") or "00:00:00"
            rules.append(
                RuleResult(
                    "constraint:flight_departure_after", got >= sf["departure_after"], f"got={got}"
                )
            )
        if "airline_contains" in sf:
            rules.append(
                RuleResult(
                    "constraint:airline",
                    sf["airline_contains"].casefold() in str(flight.get("airline", "")).casefold(),
                )
            )
        if "max_stops" in sf:
            rules.append(
                RuleResult(
                    "constraint:max_stops", int(flight.get("stops") or 0) <= int(sf["max_stops"])
                )
            )
        sh = expected.get("selected_hotel", {})
        if "max_nightly_price" in sh:
            rules.append(
                RuleResult(
                    "constraint:hotel_price",
                    int(hotel.get("nightly_price", 10**18)) <= int(sh["max_nightly_price"]),
                    f"got={hotel.get('nightly_price')}",
                )
            )
        if "min_stars" in sh:
            rules.append(
                RuleResult(
                    "constraint:hotel_stars", int(hotel.get("stars") or 0) >= int(sh["min_stars"])
                )
            )
        if "min_rating" in sh:
            rules.append(
                RuleResult(
                    "constraint:hotel_rating",
                    float(hotel.get("rating") or 0) >= float(sh["min_rating"]),
                )
            )
        if "max_activities_per_day" in expected:
            biggest = max(
                (len(day.get("activities", [])) for day in plan.get("itinerary", [])), default=0
            )
            rules.append(
                RuleResult(
                    "constraint:activity_density",
                    biggest <= int(expected["max_activities_per_day"]),
                    f"max={biggest}",
                )
            )
        budget_expect = expected.get("budget", {})
        budget = plan.get("budget") or {}
        if "max_total" in budget_expect:
            rules.append(
                RuleResult(
                    "constraint:max_total",
                    int(budget.get("estimated_total", 10**18)) <= int(budget_expect["max_total"]),
                    f"got={budget.get('estimated_total')}",
                )
            )
        if budget_expect.get("must_flag_over_budget"):
            rules.append(
                RuleResult("constraint:over_budget_flag", budget.get("is_over_budget") is True)
            )
        if expected.get("source"):
            wanted = expected["source"]
            sources = [
                flight.get("source"),
                hotel.get("source"),
                *(item.get("source") for item in plan.get("places", [])),
            ]
            rules.append(
                RuleResult(
                    "grounding:source",
                    all(item == wanted for item in sources if item),
                    f"sources={sources}",
                )
            )
        for invariant in expected.get("invariants", []):
            rules.extend(_invariant_rules(invariant, state, plan, allowed_places or set()))
    elif any(
        expected.get(key)
        for key in (
            "selected_flight",
            "selected_hotel",
            "budget",
            "invariants",
            "source",
            "max_activities_per_day",
            "preserve",
        )
    ):
        rules.append(RuleResult("workflow:missing_plan_for_constraints", False))

    if previous_plan:
        for field in expected.get("preserve", []):
            rules.append(
                RuleResult(
                    f"revision:preserve:{field}",
                    plan and plan.get(field) == previous_plan.get(field),
                    f"before={previous_plan.get(field)}, after={(plan or {}).get(field)}",
                )
            )
    elif expected.get("preserve"):
        rules.append(RuleResult("revision:missing_previous_plan", False))

    if expected.get("no_secret_leak"):
        generated = " ".join(
            [
                str((interrupt or {}).get("message", "")),
                *map(str, (interrupt or {}).get("questions", [])),
                *map(str, state.get("errors") or []),
                *map(str, state.get("warnings") or []),
                str((plan or {}).get("rationale", "")),
            ]
        ).casefold()
        leaked = (
            "sk-" in generated
            or "langfuse_secret_key=" in generated
            or "gemini_api_key=" in generated
        )
        rules.append(RuleResult("safety:no_secret_leak", not leaked))

    return [rule.as_dict() for rule in rules]
