"""Isolated, explicitly offline-model/travel backend for React browser tests."""

import os
import sys
from pathlib import Path

import uvicorn

root = Path(__file__).resolve().parents[1]
os.chdir(root)
sys.path.insert(0, str(root))
os.environ.update(
    DATABASE_URL="",
    DATABASE_REQUIRED="false",
    PUBLIC_DEMO="false",
    USE_MOCK_LLM="true",
    USE_MOCK_TRAVEL_DATA="true",
    LANGFUSE_ENABLED="false",
    PROMPT_BACKEND="local",
    PROMPT_AB_ENABLED="false",
    RESPONSE_CACHE_ENABLED="false",
    COST_BUDGET_ENABLED="false",
    LOG_LEVEL="WARNING",
    USER_MEMORY_PATH=".cache/react-browser-test-memory.json",
)

if __name__ == "__main__":
    uvicorn.run("app.main:app", host="127.0.0.1", port=8002)
