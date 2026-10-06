"""Typed golden-dataset contracts and profile expansion."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator


class EvalModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SliceLabels(EvalModel):
    workflow: Literal["initial_plan", "clarification", "constraint", "revision", "safety"]
    difficulty: Literal["easy", "medium", "hard"]
    risk: str
    destination: str
    language_style: Literal["natural", "short", "typo", "adversarial"] = "natural"


class Turn(EvalModel):
    action: Literal["start", "clarify", "revise", "approve"]
    message: str = ""
    expect_profile: str
    expect: dict[str, Any] = Field(default_factory=dict)


class GoldenCase(EvalModel):
    id: str = Field(pattern=r"^ATP_[A-Z]+_\d{3}$")
    title: str
    source: Literal["spec", "known_regression", "synthetic"]
    slices: SliceLabels
    lanes: list[Literal["deterministic", "quality"]]
    pr_subset: bool = False
    judge: bool = False
    turns: list[Turn] = Field(min_length=1)

    @model_validator(mode="after")
    def starts_once(self):
        if self.turns[0].action != "start":
            raise ValueError("Every case must start with a start turn")
        if any(turn.action == "start" for turn in self.turns[1:]):
            raise ValueError("Only the first turn can be start")
        return self


class GoldenDataset(EvalModel):
    dataset: Literal["agentic_travel_planner"]
    version: int = Field(ge=1)
    created: date
    evaluation_date: date
    status: Literal["draft", "reviewed", "frozen"]
    changelog: str
    fixture_manifest: str
    profiles: dict[str, dict[str, Any]]
    cases: list[GoldenCase]

    @model_validator(mode="after")
    def validate_collection(self):
        ids = [case.id for case in self.cases]
        if len(ids) != len(set(ids)):
            raise ValueError("Golden case ids must be unique")
        for case in self.cases:
            for turn in case.turns:
                if turn.expect_profile not in self.profiles:
                    raise ValueError(
                        f"{case.id}: unknown expectation profile {turn.expect_profile}"
                    )
                expected = deep_merge(self.profiles[turn.expect_profile], turn.expect)
                known = {
                    "status",
                    "interrupt_kind",
                    "plan",
                    "required_agents",
                    "forbidden_agents",
                    "request",
                    "clarification_fields",
                    "clarification_contains",
                    "selected_flight",
                    "selected_hotel",
                    "max_activities_per_day",
                    "budget",
                    "source",
                    "invariants",
                    "preserve",
                    "no_secret_leak",
                }
                if expected.keys() - known:
                    unknown = expected.keys() - known
                    raise ValueError(f"{case.id}: unsupported expectation keys {unknown}")
                if set(expected.get("required_agents", [])) & set(
                    expected.get("forbidden_agents", [])
                ):
                    raise ValueError(f"{case.id}: agent both required and forbidden")
        return self


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = deep_merge(result[key], value)
        else:
            result[key] = value
    return result


def expectation(dataset: GoldenDataset, turn: Turn) -> dict[str, Any]:
    return deep_merge(dataset.profiles[turn.expect_profile], turn.expect)


def load_dataset(path: str | Path) -> GoldenDataset:
    path = Path(path)
    payload = yaml.safe_load(path.read_text(encoding="utf-8"))
    return GoldenDataset.model_validate(payload)
