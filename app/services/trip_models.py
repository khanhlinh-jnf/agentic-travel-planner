"""Model selection belongs to one graph invocation and its worker threads."""

from contextlib import contextmanager
from contextvars import ContextVar
from typing import Literal, get_args

from app.services.gemini_keys import configured_keys

TripModel = Literal["gpt-6-luna", "gpt-6.1-terra", "gemini-3.5-flash-lite"]
MODELS = get_args(TripModel)
selected_model: ContextVar[str | None] = ContextVar("trip_model", default=None)


def default_model(config) -> str:
    return config.llm_model if config.llm_model in MODELS else "gpt-6-luna"


def provider_for(model: str) -> str:
    return "gemini" if model.startswith("gemini-") else "openai"


def available_models(config) -> list[str]:
    if config.use_mock_llm:
        return []
    return [
        model for model in MODELS
        if (configured_keys(config) if provider_for(model) == "gemini" else config.primary_api_key)
    ]


@contextmanager
def model_scope(model: str):
    if model not in MODELS:
        raise ValueError("Unsupported trip model")
    token = selected_model.set(model)
    try:
        yield
    finally:
        selected_model.reset(token)
