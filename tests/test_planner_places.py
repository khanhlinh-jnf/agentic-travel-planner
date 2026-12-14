from datetime import date

from app.agents.planner import _attach_place_evidence
from app.schemas import ItineraryActivity, ItineraryDay, PlaceOption, PlanNarrative


def test_meal_never_inherits_tourist_attraction_facts():
    place = PlaceOption(
        id="mountain", name="Ngũ Hành Sơn", category="Tourist attraction", source="serpapi"
    )
    narrative = PlanNarrative(
        itinerary=[
            ItineraryDay(
                day=1,
                date=date(2099, 10, 15),
                title="Khám phá",
                activities=[
                    ItineraryActivity(
                        time_of_day="afternoon",
                        title="Ăn trưa",
                        description="Dùng bữa gần khu tham quan.",
                        place_name=place.name,
                        image_url="https://example.com/mountain.jpg",
                    )
                ],
            )
        ],
        rationale="Test",
    )
    result = _attach_place_evidence(narrative, [place]).itinerary[0].activities[0]
    assert result.place_name is None
    assert result.image_url is None


def test_detailed_offline_days_include_meals_and_multiple_visits():
    from app.schemas import TripRequest
    from app.services.itinerary_content import detailed_fallback, is_meal

    request = TripRequest(
        origin="TP.HCM",
        destination="Đà Nẵng",
        departure_date=date(2099, 10, 15),
        return_date=date(2099, 10, 18),
        duration_days=4,
        travelers=2,
        total_budget=20_000_000,
    )
    narrative = detailed_fallback(request)
    assert all(len(day.activities) >= 6 for day in narrative.itinerary)
    assert all(sum(is_meal(a.title) for a in day.activities) == 3 for day in narrative.itinerary)


def test_transport_activity_does_not_duplicate_a_meal_place() -> None:
    place = PlaceOption(
        id="seafood",
        name="Mộc quán Seafood Đà Nẵng",
        address="26 Tô Hiến Thành, Đà Nẵng",
        rating=4.8,
        review_count=100,
        source="mock",
    )
    narrative = PlanNarrative(
        itinerary=[
            ItineraryDay(
                day=1,
                date=date(2099, 10, 15),
                title="Đến Đà Nẵng",
                activities=[
                    ItineraryActivity(
                        time_of_day="evening",
                        title="Bay từ TP.HCM đến Đà Nẵng",
                        description="Nhận phòng và nghỉ ngơi.",
                        place_name=place.name,
                        estimated_cost_per_person=200_000,
                    ),
                    ItineraryActivity(
                        time_of_day="evening",
                        title="Ăn tối hải sản",
                        description="Ăn tại quán ven biển.",
                        place_name=place.name,
                        estimated_cost_per_person=350_000,
                    ),
                ],
            )
        ],
        rationale="Demo",
    )

    result = _attach_place_evidence(narrative, [place])
    flight, dinner = result.itinerary[0].activities

    assert flight.time_of_day == "flexible"
    assert flight.place_name is None
    assert flight.estimated_cost_per_person == 0
    assert dinner.place_name == place.name
    assert dinner.estimated_cost_per_person == 350_000
