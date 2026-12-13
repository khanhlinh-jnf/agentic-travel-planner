from copy import deepcopy
from datetime import date, time
from pathlib import Path

import pytest

from evals.aggregate import aggregate, markdown_report
from evals.baseline import build_baseline
from evals.fixtures import validate_fixture_manifest
from evals.gate import evaluate_gate
from evals.runtime import evaluation_runtime
from evals.schema import load_dataset
from evals.scorers import score_turn

ROOT = Path(__file__).resolve().parent.parent
DATASET = ROOT / "evals" / "datasets" / "travel_planner_v1.yaml"


def test_explicit_openai_evaluation_overrides_app_gemini_default(monkeypatch, tmp_path):
    import os

    from evals.runner import _configure

    # Restore every environment variable changed by the CLI after this test.
    monkeypatch.setattr(os, "environ", os.environ.copy())
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_MODEL", "gemini-3.5-flash-lite")
    monkeypatch.setenv("OPENAI_API_KEYS", "fake-test-key")
    _configure("quality", True, str(tmp_path), str(tmp_path / "memory.json"), "openai")
    assert os.environ["LLM_PROVIDER"] == "openai"
    assert os.environ["LLM_MODEL"] == "gpt-5.4-mini"


def test_golden_dataset_has_50_unique_cases_and_required_slices() -> None:
    dataset = load_dataset(DATASET)
    assert len(dataset.cases) == 50
    assert len({case.id for case in dataset.cases}) == 50
    assert dataset.status == "draft"
    assert sum(case.pr_subset for case in dataset.cases) >= 20
    assert {case.slices.workflow for case in dataset.cases} == {
        "initial_plan",
        "clarification",
        "constraint",
        "revision",
        "safety",
    }


def test_frozen_fixture_hashes_are_current() -> None:
    validate_fixture_manifest(ROOT, ROOT / "evals" / "fixtures" / "v1" / "manifest.yaml")
    validate_fixture_manifest(ROOT, ROOT / load_dataset(DATASET).fixture_manifest)


def test_rule_scorer_checks_workflow_and_budget_math() -> None:
    response = {
        "status": "awaiting_input",
        "interrupt": {"kind": "plan_review"},
        "state": {
            "trace": [{"actor": "planner_agent"}],
            "trip_request": {"duration_days": 2, "total_budget": 1000},
            "trip_plan": {
                "selected_flight_id": "F1",
                "selected_hotel_id": "H1",
                "recommended_flight": {"source": "mock"},
                "recommended_hotel": {"source": "mock", "nights": 1},
                "places": [],
                "itinerary": [
                    {"day": 1, "date": "2026-10-01", "activities": []},
                    {"day": 2, "date": "2026-10-02", "activities": []},
                ],
                "budget": {
                    "flight": 300,
                    "hotel": 200,
                    "activities": 100,
                    "food": 100,
                    "local_transport": 100,
                    "buffer": 10,
                    "estimated_total": 810,
                    "total_budget": 1000,
                    "remaining_budget": 190,
                    "is_over_budget": False,
                    "line_items": [{"total": 810}],
                },
            },
        },
    }
    rules = score_turn(
        response,
        {
            "status": "awaiting_input",
            "interrupt_kind": "plan_review",
            "plan": "present",
            "required_agents": ["planner_agent"],
            "invariants": ["consecutive_dates", "budget_math", "hotel_nights"],
            "source": "mock",
        },
    )
    assert rules
    assert all(rule["passed"] for rule in rules), rules


def test_aggregate_and_gate_detect_regression() -> None:
    cases = [
        {
            "id": "A",
            "passed": True,
            "judge": {"mean_score": 4.2},
            "slices": {
                "workflow": "initial_plan",
                "difficulty": "easy",
                "risk": "core",
                "destination": "DAD",
                "language_style": "natural",
            },
        },
        {
            "id": "B",
            "passed": False,
            "judge": None,
            "slices": {
                "workflow": "safety",
                "difficulty": "hard",
                "risk": "grounding",
                "destination": "DAD",
                "language_style": "adversarial",
            },
        },
    ]
    report = {"summary": aggregate(cases)}
    passed, failures = evaluate_gate(report)
    assert not passed
    assert any("critical slice" in failure for failure in failures)


def test_constraints_do_not_pass_when_output_or_evidence_is_missing():
    rules = score_turn({"state": {}}, {"selected_flight": {"departure_after": "18:00:00"}})
    assert any(not rule["passed"] for rule in rules)
    response = {
        "state": {
            "trip_plan": {
                "places": [{"name": "Actual destination venue"}],
                "itinerary": [{"activities": [{"place_name": "Venue from another city"}]}],
            }
        }
    }
    rules = score_turn(
        response, {"invariants": ["grounded_places"]}, allowed_places={"Venue from another city"}
    )
    assert not all(rule["passed"] for rule in rules)


def test_clock_is_pinned_without_serializing_local_date_classes():
    from app.services import llm, validation

    original = llm.date
    with evaluation_runtime(date(2026, 9, 17), planner_version=2):
        assert validation.date.today() == date(2026, 9, 17)
        assert llm.date.today() == date(2026, 9, 17)
        patch = llm.heuristic_trip_patch("2026-10-01")
        assert type(patch.departure_date) is date
        from app.prompts import registry

        assert registry().get("itinerary_planner").version == 2
    assert llm.date is original


def test_flight_constraints_reject_unavailable_or_unknown_departures(monkeypatch):
    from app.agents.specialists import rank_flights
    from app.config import settings
    from app.mcp.providers import mock
    from app.schemas import FlightPreferences, TripRequest

    mock._flight_templates.cache_clear()
    monkeypatch.setattr(settings, "mock_travel_data_dir", "")
    options = mock.search_flights_mock(
        origin="SGN",
        destination="DAD",
        departure_date=date(2026, 10, 15),
        return_date=None,
        adults=2,
    ).results
    request = TripRequest(flight_preferences=FlightPreferences(departure_after=time(18)))
    assert rank_flights(options, request) == []
    unknown = options[0].model_copy(update={"departure_time": None})
    assert rank_flights([unknown], request) == []
    late = options[0].model_copy(update={"departure_time": time(19, 20)})
    assert rank_flights([*options, late], request) == [late]
    mock._flight_templates.cache_clear()


def test_late_flight_initial_and_revision_through_api(monkeypatch, tmp_path):
    from fastapi.testclient import TestClient

    from app.config import settings
    from app.main import app
    from app.mcp.client import reset_cache

    monkeypatch.setattr(settings, "mock_travel_data_dir", str(ROOT / "evals/fixtures/v2"))
    monkeypatch.setattr(settings, "user_memory_path", str(tmp_path / "memory.json"))
    dataset = load_dataset(DATASET)
    reset_cache()
    try:
        with evaluation_runtime(dataset.evaluation_date), TestClient(app) as client:
            for case_id in ("ATP_PLAN_007", "ATP_REVISION_002"):
                case = next(c for c in dataset.cases if c.id == case_id)
                started = client.post("/api/trips/start", json={"message": case.turns[0].message})
                assert started.status_code == 200
                body = started.json()
                assert body["status"] == "awaiting_input"
                if len(case.turns) > 1:
                    original_hotel = body["state"]["trip_plan"]["selected_hotel_id"]
                    result = client.post(
                        f"/api/trips/{body['thread_id']}/resume",
                        json={"action": "revise", "message": case.turns[1].message},
                    )
                    assert result.status_code == 200
                    body = result.json()
                    assert body["state"]["trip_plan"]["selected_hotel_id"] == original_hotel
                assert (
                    body["state"]["trip_plan"]["recommended_flight"]["departure_time"] >= "18:00:00"
                )
    finally:
        reset_cache()


def _baseline_report():
    case = {
        "id": "A",
        "passed": True,
        "judge": None,
        "slices": {
            "workflow": "initial_plan",
            "difficulty": "easy",
            "risk": "core",
            "destination": "DAD",
            "language_style": "natural",
        },
    }
    return {
        "metadata": {
            "created_at": "2026-10-06",
            "case_ids": ["A"],
            "dataset_sha256": "hash",
            "lane": "deterministic",
        },
        "cases": [case],
        "summary": aggregate([case]),
    }


def test_baseline_gate_rejects_missing_slice_and_incompatible_dataset():
    report = _baseline_report()
    baseline = build_baseline([report, deepcopy(report), deepcopy(report)])
    assert evaluate_gate(report, baseline)[0]
    candidate = deepcopy(report)
    candidate["summary"]["by_slice"].pop("risk:core")
    assert not evaluate_gate(candidate, baseline)[0]
    candidate = deepcopy(report)
    candidate["metadata"]["dataset_sha256"] = "changed"
    assert not evaluate_gate(candidate, baseline)[0]
    with pytest.raises(ValueError, match="three"):
        build_baseline([report])


def test_quality_baseline_cannot_measure_noise_from_cached_judgments():
    report = _baseline_report()
    report["metadata"].update(judge_model="gemini", judge_cache=True)
    with pytest.raises(ValueError, match="cache"):
        build_baseline([report, deepcopy(report), deepcopy(report)])


def test_failed_report_contains_actual_output_and_rule_reason():
    report = _baseline_report()
    report["cases"][0].update(
        passed=False,
        title="Late departure",
        turns=[
            {
                "turn": 1,
                "action": "start",
                "rules": [{"name": "departure", "passed": False, "detail": "got=11:10:00"}],
                "actual": {"departure_time": "11:10:00"},
            }
        ],
    )
    report["summary"] = aggregate(report["cases"])
    report["metadata"].update(
        dataset="agentic_travel_planner", dataset_version=1, dataset_status="draft"
    )
    markdown = markdown_report(report)
    assert "got=11:10:00" in markdown
    assert '"departure_time": "11:10:00"' in markdown
