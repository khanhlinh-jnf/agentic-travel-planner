"""Versioned standard text-token price estimates, never a provider billing statement."""

import json
import math

from app.config import settings

# USD / 1M tokens; verified 2026-10-06.
# https://developers.openai.com/api/docs/models/gpt-5.4-mini
# https://developers.openai.com/api/docs/models/text-embedding-3-small
DEFAULT_PRICES = {
    # Standard, short context: https://developers.openai.com/api/docs/pricing
    "gpt-6-luna": {"input": 0.10, "cached_input": 0.01, "output": 0.50},
    "gpt-6.1-terra": {"input": 1.00, "cached_input": 0.05, "output": 5.00},
    # Standard paid-tier token estimate; actual Google free/paid billing is account-specific.
    # Verified 2026-12-13: https://aistudio.google.com/docs/models/gemini-3.5-flash-lite
    "gemini-3.5-flash-lite": {"input": 0.30, "cached_input": 0.03, "output": 2.50},
    "gpt-5.4-mini": {"input": 0.75, "cached_input": 0.075, "output": 4.50},
    "gpt-5.4-mini-2026-03-17": {"input": 0.75, "cached_input": 0.075, "output": 4.50},
    "text-embedding-3-small": {"input": 0.02, "cached_input": 0.02, "output": 0.0},
}


def model_price(model):
    try:
        overrides = json.loads(settings.llm_prices_json)
        if not isinstance(overrides, dict):
            return None
        if model.startswith("gpt-") and settings.openai_gateway != "OpenAI":
            # Reseller prices are unknown unless explicitly configured by the operator.
            price = overrides.get(model)
        else:
            price = overrides.get(model, DEFAULT_PRICES.get(model))
        if not isinstance(price, dict):
            return None
        rates = {key: float(price[key]) for key in ("input", "cached_input", "output")}
        return rates if all(math.isfinite(rate) and rate >= 0 for rate in rates.values()) else None
    except (ValueError, TypeError, KeyError):
        return None
