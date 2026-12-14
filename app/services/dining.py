"""Dated editorial suggestions. No opening hours, prices or ratings inferred."""

import re
from urllib.parse import quote_plus

from app.schemas import PlaceOption, TripRequest

_GUIDE = "https://guide.michelin.com/vn/en/da-nang-region/da-nang_2984390/restaurant/"
# Preferred period, restaurant, address, suggested order, MICHELIN Guide page.
_DANANG = [
    (
        "morning",
        "Bún Chả Cá Hờn",
        "113/03 Nguyễn Chí Thanh",
        "bún chả cá đặc biệt với chả chiên và chả hấp",
        "bun-cha-ca-hon",
    ),
    (
        "morning",
        "Bún Bò Huế Bà Thương",
        "23 Trần Quốc Toản",
        "bún bò Huế với thịt bò thái lát",
        "bun-bo-hue-ba-thuong",
    ),
    ("morning", "Bà Đông", "145 Huỳnh Thúc Kháng", "bún mắm heo quay", "ba-%C4%91ong"),
    ("afternoon", "Quê Xưa (Hòa Cường)", "165–167 Núi Thành", "mì Quảng đặc biệt", "que-xua"),
    ("afternoon", "Ăn Thôi", "114 Bạch Đằng", "bánh xèo nhân tôm, mực và thịt heo", "an-thoi"),
    (
        "afternoon",
        "Nam Hìn",
        "46 Phan Thanh",
        "bánh tráng cuốn thịt heo chấm mắm nêm",
        "nam-hien-phan-thanh-street",
    ),
    (
        "afternoon",
        "Ngọc Chi",
        "202 Hoàng Diệu",
        "canh chua rau củ và hoành thánh chiên",
        "ngoc-chi",
    ),
    ("evening", "Bé Ni 2", "228 Võ Nguyên Giáp", "tôm nướng", "be-ni-2"),
    ("evening", "Phú Hồng", "19 Yên Bái", "bún thịt nướng", "phu-hong"),
    ("evening", "Bánh Xèo 76", "85A Lê Văn Hưu", "bánh xèo và chả ram bắp", "banh-xeo-76"),
]


_ORDER_TIPS = {
    "Bún Chả Cá Hờn": (
        "Thử cả hai loại chả trong tô đặc biệt. Nếu thích cá nguyên miếng, hỏi thêm cá thu."
    ),
    "Bún Bò Huế Bà Thương": (
        "Nếm nước dùng thơm sả trước khi thêm ớt. Có thể gọi thêm giò heo hoặc bò viên."
    ),
    "Bà Đông": (
        "Trộn bún với rau và heo quay ngay trước khi ăn để giữ phần da "
        "giòn. Xin mắm riêng nếu thích vị nhẹ."
    ),
    "Quê Xưa (Hòa Cường)": (
        "Chọn tô đặc biệt để thử nhiều loại nhân. Nếu đi cùng nhóm, gọi "
        "thêm bánh tráng thịt heo để chia nhau."
    ),
    "Ăn Thôi": "Cuốn bánh khi vỏ còn giòn. Ăn xong có thể đi bộ dọc Bạch Đằng ngắm sông Hàn.",
    "Nam Hìn": "Cuốn thịt ba chỉ cùng bánh ướt và rau thơm. Chấm ít mắm nêm trước để thử độ đậm.",
    "Ngọc Chi": "Bắt đầu với canh chua rau củ, rồi chia một đĩa hoành thánh chiên khi còn nóng.",
    "Bé Ni 2": (
        "Hỏi giá theo cân và tiền chế biến trước khi chọn tôm. Nhờ quán cân phần vừa đủ cho nhóm."
    ),
    "Phú Hồng": "Thử thịt nướng ăn cùng bún hoặc gọi thêm nem lụi để cuốn rau sống.",
    "Bánh Xèo 76": "Gọi bánh theo từng lượt để ăn nóng. Chia thêm một phần ram bắp chiên giòn.",
}


def order_tip(place: PlaceOption) -> str:
    if place.source == "michelin" and place.name in _ORDER_TIPS:
        return _ORDER_TIPS[place.name]
    return f"Ghé {place.name}, dành khoảng 45 phút cho bữa ăn."


def dining_options(request: TripRequest, places: list[PlaceOption]) -> list[PlaceOption]:
    if (request.destination or "").strip().casefold() not in {
        "đà nẵng",
        "da nang",
        "danang",
        "dad",
    }:
        return places
    options = list(places)
    names = {p.name.casefold() for p in options}
    for period, name, street, dish, slug in _DANANG:
        if name.casefold() in names:
            continue
        address = f"{street}, Đà Nẵng"
        options.append(
            PlaceOption(
                id=f"guide-{period}-{slug}",
                name=name,
                category="Nhà hàng",
                address=address,
                suggested_dish=dish,
                source="michelin",
                guide_url=_GUIDE + slug,
                source_url="https://www.google.com/maps/search/?api=1&query="
                + quote_plus(f"{name} {address}"),
            )
        )
    return options


def food_place(place: PlaceOption) -> bool:
    return bool(
        re.search(
            (
                r"\b(?:restaurant|cafe|café|coffee|food|nhà hàng|quán|ẩm thực|"
                r"hải sản|bún|phở|m[ìỳ] quảng|bánh xèo|sushi|ramen|pizza|noodles?|"
                r"seafood|izakaya|bistro)\b"
            ),
            f"{place.category or ''} {place.name}".casefold(),
        )
    )


def dish_for(place: PlaceOption) -> str | None:
    if place.suggested_dish:
        return place.suggested_dish
    # A cuisine or venue type alone doesn't establish any particular menu item.
    match = re.search(
        (
            r"\b(?:bún chả cá|bún bò huế|bún thịt nướng|bún đậu|bún chả|"
            r"bún mắm|bún riêu|bún quậy|bánh mì|bánh xèo|bánh cuốn|cơm gà|"
            r"cơm tấm|m[ìỳ] quảng|mì cay|phở|cao lầu|sushi|ramen|pizza|lẩu cá|"
            r"lẩu hải sản|mì udon|soba)\b"
        ),
        f"{place.name} {place.category or ''}".casefold(),
    )
    return match.group().replace("quảng", "Quảng").replace("huế", "Huế") if match else None


def choose_meal(places: list[PlaceOption], period: str, used: set[str], today: set[str]):
    choices = [
        p
        for p in places
        if food_place(p)
        and p.name not in today
        and not p.name.startswith("Quán ăn địa phương")
        and (p.source != "michelin" or p.id.startswith(f"guide-{period}-"))
    ]
    return min(
        choices,
        key=lambda p: (
            p.name in used,
            not dish_for(p),
            p.source == "mock",
            period == "morning" and "hải sản" in p.name.casefold(),
        ),
        default=None,
    )
