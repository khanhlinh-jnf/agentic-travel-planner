from datetime import date

from app.agents.planner import build_plan
from app.mcp.providers.mock import search_flights_mock, search_hotels_mock, search_places_mock
from app.schemas import PlaceOption, TripRequest
from app.services.itinerary_content import detailed_fallback, fill_meals, is_meal


def test_danang_fallback_with_flights_and_meal_evidence():
    start, end = date(2099, 1, 13), date(2099, 1, 16)
    request = TripRequest(
        origin="TP.HCM",
        destination="Đà Nẵng",
        departure_date=start,
        return_date=end,
        duration_days=4,
        travelers=2,
        total_budget=20_000_000,
    )
    flights = search_flights_mock(
        origin=request.origin,
        destination=request.destination,
        departure_date=start,
        return_date=end,
        adults=2,
    )
    hotels = search_hotels_mock(
        destination=request.destination,
        check_in_date=start,
        check_out_date=end,
        adults=2,
        max_price=None,
    )
    places = search_places_mock(destination=request.destination)
    plan = build_plan(request, flights.results, hotels.results, places.results)
    rows = [row for day in plan.itinerary for row in day.activities]
    meals = [row for row in rows if is_meal(row.title)]
    assert len(meals) == 10
    assert all(
        row.place_name and row.address and row.maps_url and " · " in row.title for row in meals
    )
    assert all(row.place_source == "michelin" and row.rating is None for row in meals)
    assert len({row.place_name for row in meals}) == 10
    visits = [row.place_name for row in rows if row.place_name and not is_meal(row.title)]
    assert len(visits) == len(set(visits)) == 6
    assert plan.budget.food == sum(row.estimated_cost_per_person for row in meals) * 2
    assert any("tôm nướng" in row.title and row.place_name == "Bé Ni 2" for row in meals)


def test_generic_meals_use_provider_evidence_without_inventing_menu_or_repeating():
    request = TripRequest(destination="Hà Nội", departure_date=date(2099, 1, 13), duration_days=1)
    restaurant = PlaceOption(id="food", name="Quán Phở A", category="Nhà hàng", source="serpapi")
    plan = detailed_fallback(request)
    fill_meals(plan, request, [restaurant], "")
    matches = [a for a in plan.itinerary[0].activities if a.place_name]
    assert len(matches) == 1 and "phở" in matches[0].title
    restricted = detailed_fallback(request)
    fill_meals(restricted, request, [restaurant], "Tôi ăn chay")
    assert not any(a.place_name for a in restricted.itinerary[0].activities)
