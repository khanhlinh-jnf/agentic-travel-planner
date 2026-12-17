"""Central configuration. This is the only module that reads environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = Field(default="Agentic Travel Planner", alias="APP_NAME")
    log_level: str = Field(default="INFO", alias="LOG_LEVEL")
    api_base_url: str = Field(default="http://127.0.0.1:8000", alias="API_BASE_URL")
    database_url: str = Field(default="", alias="DATABASE_URL", repr=False)
    database_required: bool = Field(default=False, alias="DATABASE_REQUIRED")
    cors_origins: str = Field(
        default="http://localhost:5173,http://127.0.0.1:5173,http://localhost:8501,http://127.0.0.1:8501",
        alias="CORS_ORIGINS",
    )
    public_demo: bool = Field(default=False, alias="PUBLIC_DEMO")
    demo_daily_action_limit: int = Field(default=60, ge=1, alias="DEMO_DAILY_ACTION_LIMIT")
    demo_concurrent_actions: int = Field(default=1, ge=1, le=4, alias="DEMO_CONCURRENT_ACTIONS")

    openai_base_url: Literal["https://api.openai.com/v1", "https://modelapi.vn/v1"] = Field(
        default="https://api.openai.com/v1", alias="OPENAI_BASE_URL"
    )
    openai_api_keys: str = Field(default="", alias="OPENAI_API_KEYS")
    openai_api_key: str = Field(default="", alias="OPENAI_API_KEY")
    llm_provider: Literal["gemini", "openai"] = Field(default="openai", alias="LLM_PROVIDER")
    llm_model: str = Field(default="gpt-6-luna", alias="LLM_MODEL")
    llm_max_completion_tokens: int = Field(default=3200, alias="LLM_MAX_COMPLETION_TOKENS")
    use_mock_llm: bool = Field(default=False, alias="USE_MOCK_LLM")

    use_mock_travel_data: bool = Field(default=False, alias="USE_MOCK_TRAVEL_DATA")
    mock_travel_data_dir: str = Field(default="", alias="MOCK_TRAVEL_DATA_DIR")
    travel_search_max_results: int = Field(default=5, alias="TRAVEL_SEARCH_MAX_RESULTS")
    hotel_search_cache_ttl: int = Field(default=300, ge=0, le=3600, alias="HOTEL_SEARCH_CACHE_TTL")
    serpapi_api_key: str = Field(default="", alias="SERPAPI_API_KEY")
    serpapi_mcp_url: str = Field(default="https://mcp.serpapi.com/mcp", alias="SERPAPI_MCP_URL")
    booking_mcp_url: str = Field(
        default="https://hotels.flightpowers.com/mcp", alias="BOOKING_MCP_URL"
    )
    rapidapi_key: str = Field(default="", alias="RAPIDAPI_KEY")

    max_revisions: int = Field(default=3, alias="MAX_REVISIONS")
    max_external_search_calls_per_plan: int = Field(
        default=6, alias="MAX_EXTERNAL_SEARCH_CALLS_PER_PLAN"
    )
    user_memory_path: str = Field(default="./data/user_memory.json", alias="USER_MEMORY_PATH")

    prompt_backend: str = Field(default="local", alias="PROMPT_BACKEND")
    prompt_label: str = Field(default="production", alias="PROMPT_LABEL")
    prompt_cache_ttl: int = Field(default=60, ge=0, alias="PROMPT_CACHE_TTL")
    response_cache_enabled: bool = Field(default=False, alias="RESPONSE_CACHE_ENABLED")
    response_cache_backend: str = Field(default="sqlite", alias="RESPONSE_CACHE_BACKEND")
    response_cache_path: str = Field(
        default=".cache/responses.sqlite3", alias="RESPONSE_CACHE_PATH"
    )
    response_cache_redis_url: str = Field(
        default="redis://127.0.0.1:6379/0", alias="RESPONSE_CACHE_REDIS_URL"
    )
    response_cache_ttl: int = Field(default=86400, ge=1, alias="RESPONSE_CACHE_TTL")
    semantic_cache_enabled: bool = Field(default=False, alias="SEMANTIC_CACHE_ENABLED")
    semantic_cache_threshold: float = Field(
        default=0.93, ge=0.9, le=1, alias="SEMANTIC_CACHE_THRESHOLD"
    )
    semantic_embedding_model: str = Field(
        default="gemini-embedding-001", alias="SEMANTIC_EMBEDDING_MODEL"
    )
    gemini_api_key: str = Field(default="", alias="GEMINI_API_KEY", repr=False)
    gemini_api_keys: str = Field(default="", alias="GEMINI_API_KEYS", repr=False)
    cost_budget_enabled: bool = Field(default=False, alias="COST_BUDGET_ENABLED")
    cost_ledger_path: str = Field(default=".cache/spend.sqlite3", alias="COST_LEDGER_PATH")
    cost_daily_cap_usd: float = Field(default=2.0, gt=0, alias="COST_DAILY_CAP_USD")
    cost_monthly_budget_usd: float = Field(default=100.0, gt=0, alias="COST_MONTHLY_BUDGET_USD")
    cost_timezone: str = Field(default="Asia/Bangkok", alias="COST_TIMEZONE")
    cost_tokenizer_path: str = Field(
        default=".cache/tokenizer/cl100k_base.json", alias="COST_TOKENIZER_PATH"
    )
    langfuse_enabled: bool = Field(default=False, alias="LANGFUSE_ENABLED")
    langfuse_public_key: str = Field(default="", alias="LANGFUSE_PUBLIC_KEY")
    langfuse_secret_key: str = Field(default="", alias="LANGFUSE_SECRET_KEY")
    langfuse_base_url: str = Field(default="https://cloud.langfuse.com", alias="LANGFUSE_BASE_URL")
    telemetry_capture_content: bool = Field(default=False, alias="TELEMETRY_CAPTURE_CONTENT")
    app_release: str = Field(default="dev", alias="APP_RELEASE")
    # model -> USD per million input/cached_input/output tokens; unknown prices stay null.
    llm_prices_json: str = Field(default="{}", alias="LLM_PRICES_JSON")
    prompt_ab_enabled: bool = Field(default=False, alias="PROMPT_AB_ENABLED")
    prompt_ab_treatment_pct: int = Field(default=10, ge=0, le=100, alias="PROMPT_AB_TREATMENT_PCT")

    @property
    def openai_gateway(self) -> str:
        return "ModelAPI.vn" if self.openai_base_url == "https://modelapi.vn/v1" else "OpenAI"

    @property
    def api_keys(self) -> list[str]:
        combined = self.openai_api_keys or self.openai_api_key
        return [value.strip() for value in combined.split(",") if value.strip()]

    @property
    def primary_api_key(self) -> str:
        return self.api_keys[0] if self.api_keys else ""

    @property
    def project_root(self) -> Path:
        return Path(__file__).resolve().parent.parent

    @property
    def memory_file(self) -> Path:
        path = Path(self.user_memory_path)
        return path if path.is_absolute() else self.project_root / path

    @property
    def mock_data_dir(self) -> Path:
        path = Path(self.mock_travel_data_dir or "data")
        return path if path.is_absolute() else self.project_root / path

    def resolve_path(self, value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else self.project_root / path


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
