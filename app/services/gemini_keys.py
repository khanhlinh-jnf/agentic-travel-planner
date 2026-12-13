"""Thread-safe key selection. One provider attempt per model call, never a quota retry loop."""

from functools import lru_cache
from threading import Lock
from time import monotonic

from app.services.llm_errors import LLMConfigurationError, LLMProviderError


def configured_keys(config) -> tuple[str, ...]:
    values = (getattr(config, "gemini_api_keys", "") + "," + config.gemini_api_key).split(",")
    return tuple(dict.fromkeys(value.strip() for value in values if value.strip()))


class KeyPool:
    def __init__(self, keys, *, clock=monotonic):
        self.keys = tuple(keys)
        self.clock = clock
        self.index = 0
        self.until = {}
        self.lock = Lock()

    def acquire(self):
        if not self.keys:
            raise LLMConfigurationError("Chưa có GEMINI_API_KEY hoặc GEMINI_API_KEYS trong .env.")
        with self.lock:
            for _ in self.keys:
                key = self.keys[self.index]
                self.index = (self.index + 1) % len(self.keys)
                if self.until.get(key, 0) <= self.clock():
                    return key
        raise LLMProviderError(
            "Các key Gemini đang tạm nghỉ do giới hạn hoặc lỗi xác thực. Hãy thử lại sau.",
            status_code=429,
        )

    def cool_down(self, key, seconds=60):
        with self.lock:
            self.until[key] = self.clock() + max(1, min(seconds, 86400))


@lru_cache(maxsize=4)
def key_pool(keys):
    return KeyPool(keys)
