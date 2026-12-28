"""
Rate Limiter Module
Provides a shared SlowAPI limiter instance configured from settings.
"""
from slowapi import Limiter
from slowapi.util import get_remote_address

from app.core.config import get_settings


def _build_limiter() -> Limiter:
    settings = get_settings()
    return Limiter(
        key_func=get_remote_address,
        enabled=settings.rate_limit_enabled,
    )


limiter = _build_limiter()
