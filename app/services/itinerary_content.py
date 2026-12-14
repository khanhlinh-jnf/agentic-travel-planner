"""Build the offline schedule, then resolve meals for the actual flight window."""

import re
from datetime import timedelta

from app.schemas import ItineraryActivity, ItineraryDay, PlaceOption, PlanNarrative, TripRequest
from app.services.dining import choose_meal, dish_for, food_place, order_tip


def is_meal(title: str) -> bool:
    return bool(
        re.search(
            (
                r"\b(?:ăn sáng|ăn trưa|ăn tối|bữa sáng|bữa trưa|bữa tối|dùng bữa|"
                r"ẩm thực|hải sản|breakfast|lunch|dinner)\b"
            ),
            title.casefold(),
        )
    )


def fill_meals(
    narrative: PlanNarrative, request: TripRequest, places: list[PlaceOption], revision: str
):
    """Keep specific model choices. Resolve unnamed meals only from known restaurants."""
    constraints = " ".join([*request.free_text_constraints, *request.interests, revision])
    restricted = re.search(
        r"chay|dị ứng|kiêng|không (?:ăn|dùng)|tránh |halal|vegan|vegetarian|allerg|gluten|ăn riêng",
        constraints,
        re.I,
    )
    by_name = {p.name.casefold(): p for p in places if food_place(p)}
    used = set()
    labels = {"morning": "Ăn sáng", "afternoon": "Ăn trưa", "evening": "Ăn tối"}
    for day in narrative.itinerary:
        today = set()
        for item in day.activities:
            if not is_meal(item.title):
                continue
            place = by_name.get((item.place_name or "").strip().casefold())
            if not place:
                place = next(
                    (p for name, p in by_name.items() if name in item.title.casefold()), None
                )
            period = item.time_of_day
            for word, slot in (("sáng", "morning"), ("trưa", "afternoon"), ("tối", "evening")):
                if word in item.title.casefold():
                    period = slot
                    break
            if restricted or re.search(
                r"tại khách sạn|tại phòng|tự nấu|trên máy bay", item.title, re.I
            ):
                continue
            replace = not place or place.name in today
            if replace:
                place = choose_meal(places, period, used, today)
            if not place:
                continue
            used.add(place.name)
            today.add(place.name)
            item.place_name = place.name
            dish = dish_for(place)
            if replace or item.title.casefold() in (
                "ăn sáng",
                "ăn trưa",
                "ăn tối",
                "ăn tối địa phương",
                "ăn sáng địa phương",
            ):
                label = labels.get(period, "Dùng bữa")
                item.title = f"{label} · {dish or place.name}"
                item.description = (
                    order_tip(place)
                    if dish
                    else (
                        f"Xem thực đơn tại {place.name} trước khi đi. Chưa có thông tin món cụ thể."
                    )
                )
            elif dish and dish.casefold() not in f"{item.title} {item.description}".casefold():
                item.description += f" Gợi ý gọi {dish}."
            item.needs_verification = True


_VISITS = {
    "Bãi biển Mỹ Khê": (
        "Tản bộ dọc bờ biển, dành khoảng một giờ tắm biển trong khu vực có cờ cho phép."
    ),
    "Bảo tàng Điêu khắc Chăm Đà Nẵng": (
        "Dành 60–90 phút xem các bộ sưu tập Mỹ Sơn và Trà Kiệu, chú ý các phù điêu sa thạch."
    ),
    "Chợ Hàn": "Dạo các sạp đặc sản, thử đồ khô và hỏi giá theo cân trước khi mua quà.",
    "Ngũ Hành Sơn": (
        "Dành khoảng hai giờ đi bộ trên núi Thủy Sơn, ghé động Huyền Không và chùa Tam Thai."
    ),
    "Chùa Linh Ứng Bãi Bụt": (
        "Ghé sân chùa và ngắm vịnh từ bán đảo Sơn Trà. Chọn trang phục kín đáo khi vào chính điện."
    ),
    "Cầu Rồng": "Tản bộ ven sông Hàn, chọn góc chụp toàn cảnh cây cầu từ đường Bạch Đằng.",
}


def detailed_fallback(request, places=None, revision_instruction=""):
    visits = list(
        {
            p.name.casefold(): p
            for p in (places or [])
            if not food_place(p) and p.name != "Điểm tham quan trung tâm"
        }.values()
    )
    days = []
    used = set()

    def schedule_day(index: int):
        activities = []

        def add(period, title, description, cost=0, place=None):
            activities.append(
                ItineraryActivity(
                    time_of_day=period,
                    title=title,
                    description=description,
                    estimated_cost_per_person=cost,
                    needs_verification=True,
                    place_name=place.name if place else None,
                )
            )

        def visit(period):
            place = next((p for p in visits if p.name not in used), None)
            if not place:
                add(
                    period,
                    "Nghỉ tại khách sạn" if period == "afternoon" else "Dạo bộ quanh nơi ở",
                    "Dành một giờ nghỉ trước khi ra ngoài."
                    if period == "afternoon"
                    else "Đi bộ 30 phút rồi quay lại khách sạn lấy hành lý."
                    if last
                    else "Dành 30 phút đi bộ quanh khu phố trước bữa trưa.",
                )
                return
            used.add(place.name)
            note = _VISITS.get(
                place.name,
                f"Dành khoảng 90 phút tại {place.name}, chừa 30 phút di chuyển đến điểm tiếp theo.",
            )
            add(
                period,
                f"Tham quan {place.name}",
                note,
                0
                if place.price_level == "Miễn phí" or place.category in ("Chợ", "Cầu", "Chùa")
                else 100_000,
                place,
            )

        def meal(period, label, cost):
            add(
                period,
                label,
                "Chọn quán phù hợp với yêu cầu ăn uống và kiểm tra thực đơn trước khi đi.",
                cost,
            )

        last = index == request.duration_days - 1
        if index == 0:
            add(
                "flexible",
                f"Đến {request.destination} và gửi hành lý",
                (
                    "Từ sân bay về khách sạn. Nếu chưa đến giờ nhận phòng, hỏi lễ "
                    "tân về chỗ gửi hành lý."
                ),
            )
        meal("morning", "Ăn sáng", 70_000)
        if index:
            visit("morning")
        if last:
            add(
                "flexible",
                "Trả phòng và gửi hành lý",
                "Kiểm tra đồ cá nhân và gửi hành lý tại lễ tân trước bữa trưa.",
            )
        meal("afternoon", "Ăn trưa", 120_000)
        if not last:
            visit("afternoon")
        meal("evening", "Ăn tối", 160_000)
        if last:
            add(
                "flexible",
                "Lấy hành lý và ra sân bay",
                (
                    "Tính thêm thời gian đi từ khách sạn để có mặt tại sân bay ít "
                    "nhất hai giờ trước chuyến về."
                ),
            )
        else:
            add(
                "evening",
                "Về khách sạn",
                "Sau bữa tối, về nhận phòng và nghỉ ngơi."
                if not index
                else "Về nghỉ và chuẩn bị đồ dùng cho sáng mai.",
            )
        title = (
            " · ".join(a.place_name for a in activities if a.place_name)
            or f"Ngày {index + 1} tại {request.destination}"
        )
        days.append(
            ItineraryDay(
                day=index + 1,
                date=request.departure_date + timedelta(days=index),
                title=title,
                activities=activities,
            )
        )

    for index in range(request.duration_days):
        schedule_day(index)
    return PlanNarrative(
        itinerary=days,
        rationale="Lịch dự phòng theo giờ bay và các điểm đã tìm được."
        + (
            f" Yêu cầu chỉnh sửa cần kiểm tra: {revision_instruction}"
            if revision_instruction
            else ""
        ),
        warnings=[
            (
                "Lịch dự phòng. Chi phí là dự trù, hãy kiểm tra giờ mở cửa, thực "
                "đơn và giá trước khi đi."
            )
        ],
    )
