"""Evaluation-only clock and prompt overrides; production defaults stay untouched."""

from contextlib import ExitStack, contextmanager
from datetime import date
from unittest.mock import patch


@contextmanager
def evaluation_runtime(
    as_of: date, planner_version: int | None = None, gemini=None, inject_fault: bool = False
):
    from app.prompts.registry import PromptRegistry

    class EvaluationDate(date):
        @classmethod
        def today(cls):
            return as_of

        @classmethod
        def fromisoformat(cls, value):
            # Keep checkpoint values as builtin dates, not a local subclass.
            return date.fromisoformat(value)

    original_local = PromptRegistry.local

    def local(registry, name, version=None, label="production"):
        if name == "itinerary_planner" and planner_version is not None:
            version = planner_version
        return original_local(registry, name, version, label)

    with ExitStack() as stack:
        stack.enter_context(patch("app.services.validation.date", EvaluationDate))
        stack.enter_context(patch("app.services.llm.date", EvaluationDate))
        stack.enter_context(patch.object(PromptRegistry, "local", local))
        if inject_fault:
            stack.enter_context(
                patch(
                    "app.agents.specialists.rank_flights",
                    side_effect=lambda options, request: sorted(
                        options, key=lambda o: o.total_price
                    ),
                )
            )
        if gemini is not None:
            stack.enter_context(patch("app.services.llm._managed_parse", gemini.parse))
            stack.enter_context(patch("app.services.llm.live_model_available", return_value=True))
            stack.enter_context(
                patch(
                    "app.services.llm._client",
                    side_effect=RuntimeError("OpenAI disabled in Gemini eval"),
                )
            )
            stack.callback(gemini.close)
        yield
