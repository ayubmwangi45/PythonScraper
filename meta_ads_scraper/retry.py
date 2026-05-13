from __future__ import annotations

import logging
import random
import time
from functools import wraps
from typing import Callable, TypeVar

from .exceptions import BlockedError, RateLimitedError

log = logging.getLogger(__name__)

T = TypeVar("T")


def with_retries(
    *,
    max_retries: int = 3,
    base_delay: float = 1.0,
    max_delay: float = 30.0,
    retry_on: tuple[type[BaseException], ...] = (RateLimitedError, TimeoutError),
) -> Callable[[Callable[..., T]], Callable[..., T]]:
    """Retry a callable with exponential backoff + jitter.

    BlockedError is never retried — surfacing it lets the caller stop cleanly.
    """

    def decorator(fn: Callable[..., T]) -> Callable[..., T]:
        @wraps(fn)
        def wrapper(*args, **kwargs) -> T:
            attempt = 0
            while True:
                try:
                    return fn(*args, **kwargs)
                except BlockedError:
                    raise
                except retry_on as exc:
                    attempt += 1
                    if attempt > max_retries:
                        log.error(
                            "Giving up after %d attempts: %s", attempt, exc
                        )
                        raise
                    delay = min(max_delay, base_delay * (2 ** (attempt - 1)))
                    delay += random.uniform(0, delay * 0.25)
                    log.warning(
                        "Attempt %d/%d failed (%s) — sleeping %.2fs",
                        attempt,
                        max_retries,
                        exc,
                        delay,
                    )
                    time.sleep(delay)

        return wrapper

    return decorator
