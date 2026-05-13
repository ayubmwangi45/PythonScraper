from __future__ import annotations

import pytest

from meta_ads_scraper.exceptions import BlockedError, RateLimitedError
from meta_ads_scraper.retry import with_retries


def test_returns_value_on_first_success():
    calls = {"n": 0}

    @with_retries(max_retries=3, base_delay=0)
    def ok():
        calls["n"] += 1
        return "done"

    assert ok() == "done"
    assert calls["n"] == 1


def test_retries_then_succeeds(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _s: None)
    calls = {"n": 0}

    @with_retries(max_retries=3, base_delay=0)
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RateLimitedError("slow down")
        return "ok"

    assert flaky() == "ok"
    assert calls["n"] == 3


def test_gives_up_after_max_retries(monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _s: None)

    @with_retries(max_retries=2, base_delay=0)
    def always_fails():
        raise RateLimitedError("nope")

    with pytest.raises(RateLimitedError):
        always_fails()


def test_blocked_error_is_never_retried():
    calls = {"n": 0}

    @with_retries(max_retries=5, base_delay=0)
    def blocked():
        calls["n"] += 1
        raise BlockedError("checkpoint")

    with pytest.raises(BlockedError):
        blocked()
    assert calls["n"] == 1


def test_non_retryable_exception_propagates():
    @with_retries(max_retries=3, base_delay=0, retry_on=(RateLimitedError,))
    def boom():
        raise ValueError("nope")

    with pytest.raises(ValueError):
        boom()
