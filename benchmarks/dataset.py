"""Versioned synthetic workload: 140 seeds + 40 exact + 20 paraphrases."""

import copy
import json
from datetime import date, timedelta

from app.config import settings
from app.services.response_cache import canonical, digest

VERSION = "cost-cache-replay-v1"


def replay():
    rows = []

    def add(feature, variables, kind="seed", reference=None, user=None):
        rows.append(
            {
                "id": f"B{len(rows):03}",
                "feature": feature,
                "variables": variables,
                "kind": kind,
                "reference": reference,
                "user_id": user or f"benchmark-user-{len(rows) % 5}",
            }
        )

    for i in range(80):
        start = date(2099, 10, 1) + timedelta(days=i)
        text = (
            f"Từ TP.HCM đến Đà Nẵng từ {start} đến {start + timedelta(days=3)}, "
            f"{i % 8 + 1} người, ngân sách {20 + i} triệu, thích biển, lịch chill."
        )
        add("trip_intake", {"today": "2026-09-17", "current_request": "{}", "user_message": text})
    current = canonical(
        {
            "origin": "TP.HCM",
            "destination": "Đà Nẵng",
            "departure_date": "2099-10-15",
            "travelers": 2,
        }
    )
    for i in range(20):
        add(
            "revision_router",
            {
                "current_request": current,
                "user_message": f"Đổi khách sạn dưới {i + 1} triệu/đêm, giữ nguyên chuyến bay.",
            },
        )
    fixture = json.loads((settings.project_root / "evals/planner_case.json").read_text("utf-8"))
    for i in range(20):
        variables = copy.deepcopy(fixture["variables"])
        variables["hotel"] = canonical({"name": f"Demo Hotel {i}", "source": "mock"})
        add("itinerary_planner", variables)
    for destination in ("Đà Nẵng", "Hà Nội", "Phú Quốc", "Tokyo"):
        for interest in ("biển", "ăn uống", "văn hóa", "mua sắm", "biển và ăn uống"):
            add(
                "trip_intake",
                {
                    "today": "2026-09-17",
                    "current_request": "{}",
                    "user_message": f"Mình muốn đi từ TP.HCM đến {destination}, "
                    f"thích {interest}, lịch chill.",
                },
            )
    for index in list(range(20)) + list(range(80, 90)) + list(range(100, 110)):
        source = rows[index]
        add(
            source["feature"],
            copy.deepcopy(source["variables"]),
            "exact_repeat",
            source["id"],
            source["user_id"],
        )
    for index in range(120, 140):
        source = rows[index]
        variables = copy.deepcopy(source["variables"])
        text = variables["user_message"]
        route, rest = text.split(", thích ")
        interest = rest.removesuffix(", lịch chill.")
        variables["user_message"] = (
            route.replace("Mình muốn", "Xin giúp mình") + f", lịch chill, thích {interest}."
        )
        add(source["feature"], variables, "near_repeat", source["id"], source["user_id"])
    return {
        "version": VERSION,
        "evaluation_date": "2026-09-17",
        "requests": rows,
        "sha256": digest(rows),
        "distribution": {"seed": 140, "exact_repeat": 40, "near_repeat": 20},
    }
