"""Redis connection helpers (queue, cache, pub/sub)."""
from arq.connections import RedisSettings

from app.core.config import get_settings


def redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(get_settings().redis_url)


def household_channel(household_id) -> str:
    """Pub/sub channel feeding the per-household SSE live-update stream."""
    return f"household:{household_id}"
