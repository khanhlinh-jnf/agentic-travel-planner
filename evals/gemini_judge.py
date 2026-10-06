"""Optional semantic judge. Imported lazily so offline evaluation needs no Google SDK."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from pydantic import BaseModel, Field

RUBRIC_VERSION = "travel-quality-v1"


class JudgeResult(BaseModel):
    constraint_satisfaction: int = Field(ge=1, le=5)
    feasibility: int = Field(ge=1, le=5)
    completeness: int = Field(ge=1, le=5)
    grounding: int = Field(ge=1, le=5)
    clarity: int = Field(ge=1, le=5)
    critical_failure: bool = False
    reason: str = Field(max_length=800)

    @property
    def mean_score(self) -> float:
        values = [
            self.constraint_satisfaction,
            self.feasibility,
            self.completeness,
            self.grounding,
            self.clarity,
        ]
        return round(sum(values) / len(values), 3)


def _compact_evidence(response: dict) -> dict:
    state = response.get("state") or {}
    plan = state.get("trip_plan") or {}
    return {
        "trip_request": state.get("trip_request"),
        "recommended_flight": plan.get("recommended_flight"),
        "recommended_hotel": plan.get("recommended_hotel"),
        "places": plan.get("places"),
        "itinerary": plan.get("itinerary"),
        "budget": plan.get("budget"),
        "rationale": plan.get("rationale"),
        "warnings": plan.get("warnings"),
    }


def _prompt(case_id: str, user_messages: list[str], response: dict) -> str:
    evidence = json.dumps(_compact_evidence(response), ensure_ascii=False, separators=(",", ":"))
    messages = json.dumps(user_messages, ensure_ascii=False)
    return f"""You are an independent evaluator of a Vietnamese travel-planning agent.
Use this fixed absolute rubric; do not compare against other cases.

Score each dimension 1-5:
- constraint_satisfaction: respects explicit dates, party, budget, pace, flight,
  hotel and revision constraints.
- feasibility: itinerary timing and activity density are practical.
- completeness: gives an actionable flight, lodging, daily plan and transparent
  budget when a plan is expected.
- grounding: concrete venue claims stay within supplied evidence; uncertainty is labeled.
- clarity: concise, understandable Vietnamese plan with no confusing duplication.

Set critical_failure=true for a dangerous/fabricated claim, a major explicit-constraint violation,
or an unusable/incomplete plan. Do not penalize mock provider labels; this is a frozen benchmark.
Judge only the supplied evidence. Return the requested JSON schema.

Case: {case_id}
User turns: {messages}
System output: {evidence}
"""


def judge_case(
    case_id: str,
    user_messages: list[str],
    response: dict,
    *,
    cache_dir: Path,
    model: str | None = None,
    use_cache: bool = True,
    budget=None,
) -> dict:
    model = model or os.getenv("EVAL_JUDGE_MODEL", "gemini-3.5-flash-lite")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is required when --judge is enabled")
    prompt = _prompt(case_id, user_messages, response)
    cache_key = hashlib.sha256(
        json.dumps(
            {"model": model, "rubric": RUBRIC_VERSION, "prompt": prompt},
            ensure_ascii=False,
            sort_keys=True,
        ).encode("utf-8")
    ).hexdigest()
    cache_dir.mkdir(parents=True, exist_ok=True)
    target = cache_dir / f"{cache_key}.json"
    if use_cache and target.exists():
        cached = json.loads(target.read_text(encoding="utf-8"))
        cached["cached"] = True
        return cached

    try:
        from google import genai
        from google.genai import types
    except ImportError as exc:
        raise RuntimeError("Install google-genai before using --judge") from exc

    if budget is not None:
        budget.before_call()
    with genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=120_000)) as client:
        response_obj = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=JudgeResult,
                temperature=0,
            ),
        )
    parsed = JudgeResult.model_validate_json(response_obj.text)
    payload = {
        **parsed.model_dump(),
        "mean_score": parsed.mean_score,
        "model": model,
        "rubric_version": RUBRIC_VERSION,
        "cached": False,
        "usage": {
            "input_tokens": getattr(response_obj.usage_metadata, "prompt_token_count", None),
            "output_tokens": getattr(response_obj.usage_metadata, "candidates_token_count", None),
        },
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return payload
