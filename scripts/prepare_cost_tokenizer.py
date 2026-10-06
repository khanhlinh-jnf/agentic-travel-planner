"""Explicit one-time public vocabulary download; never called by the server."""

import base64
import json
import os
from pathlib import Path

import tiktoken

root = Path(__file__).resolve().parents[1] / ".cache/tokenizer"
root.mkdir(parents=True, exist_ok=True)
os.environ["TIKTOKEN_CACHE_DIR"] = str(root)
encoding = tiktoken.get_encoding("cl100k_base")
spec = {
    "name": encoding.name,
    "pat_str": encoding._pat_str,
    "special_tokens": encoding._special_tokens,
    "mergeable_ranks": [
        [base64.b64encode(token).decode(), rank]
        for token, rank in encoding._mergeable_ranks.items()
    ],
}
target = root / "cl100k_base.json"
target.write_text(json.dumps(spec), encoding="utf-8")
print(target)
