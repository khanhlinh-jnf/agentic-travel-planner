from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from app.services.gemini_keys import KeyPool, configured_keys
from app.services.llm_errors import LLMProviderError


def test_key_configuration_merges_legacy_and_plural_without_duplicates():
    config = SimpleNamespace(gemini_api_key="first", gemini_api_keys="second, first,third,,")
    assert configured_keys(config) == ("second", "first", "third")


def test_rotation_is_thread_safe_and_balances_calls():
    pool = KeyPool(("first", "second", "third"))
    with ThreadPoolExecutor(max_workers=8) as workers:
        keys = list(workers.map(lambda _: pool.acquire(), range(30)))
    assert {key: keys.count(key) for key in pool.keys} == {
        "first": 10, "second": 10, "third": 10,
    }


def test_cooldown_is_bounded_and_exhaustion_does_not_expose_keys():
    now = [100.0]
    pool = KeyPool(("secret-first", "secret-second"), clock=lambda: now[0])
    first = pool.acquire()
    pool.cool_down(first, 60)
    second = pool.acquire()
    pool.cool_down(second, 60)
    with pytest.raises(LLMProviderError) as error:
        pool.acquire()
    assert error.value.status_code == 429
    assert "secret" not in str(error.value)
    now[0] += 61
    assert pool.acquire() == first
