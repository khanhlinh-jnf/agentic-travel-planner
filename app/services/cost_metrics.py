"""Input breakdown estimates; provider usage remains the source of billed tokens."""

import base64
import json
import math
from functools import lru_cache
from pathlib import Path

from app.config import settings


@lru_cache(maxsize=4)
def tokenizer(path: str):
    file = Path(path)
    if not file.is_file():
        return None
    import tiktoken

    try:
        spec = json.loads(file.read_text(encoding="utf-8"))
        return tiktoken.Encoding(
            name=spec["name"],
            pat_str=spec["pat_str"],
            special_tokens=spec["special_tokens"],
            mergeable_ranks={
                base64.b64decode(token): rank for token, rank in spec["mergeable_ranks"]
            },
        )
    except (OSError, ValueError, KeyError, TypeError):
        # Auxiliary estimates cannot turn a successful generation into failure.
        return None


def count_tokens(text: str) -> int:
    enc = tokenizer(str(settings.resolve_path(settings.cost_tokenizer_path)))
    return (
        len(enc.encode(text, disallowed_special=())) if enc else math.ceil(len(text.encode()) / 4)
    )


def tokenizer_name() -> str:
    enc = tokenizer(str(settings.resolve_path(settings.cost_tokenizer_path)))
    return enc.name if enc else "utf8_bytes_div4_estimate"


def input_breakdown(prompt, variables: dict, schema) -> dict:
    compiled = prompt.compile(**variables)
    estimates = {
        "system": sum(count_tokens(m["content"]) for m in compiled if m["role"] == "system"),
        "template": sum(
            count_tokens(m["content"]) for m in prompt.messages if m["role"] != "system"
        ),
        "context": 0,
        "history": 0,
        "question": 0,
        "schema": count_tokens(json.dumps(schema.model_json_schema(), ensure_ascii=False)),
    }
    for name, value in variables.items():
        category = (
            "question"
            if name in {"user_message", "revision_instruction"}
            else "history"
            if name in {"current_request", "current_plan"}
            else "context"
        )
        estimates[category] += count_tokens(str(value))
    return {
        "tokenizer": tokenizer_name(),
        "estimated": True,
        "parts": estimates,
        "compiled_input_tokens": sum(count_tokens(m["content"]) for m in compiled),
        "note": "Parts are estimates, not an exact partition of provider billing.",
    }
