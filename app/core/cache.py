import logging

import redis
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)

NULL_SENTINEL = "__NULL__"


def safe_get(redis_client: redis.Redis, key: str) -> str | None:
    try:
        return redis_client.get(key)
    except RedisError as exc:
        logger.warning("Redis GET skipped for %s: %s", key, exc)
        return None


def safe_set(
    redis_client: redis.Redis,
    key: str,
    value: str,
    ttl: int,
) -> None:
    try:
        redis_client.set(key, value, ex=ttl)
    except RedisError as exc:
        logger.warning("Redis SET skipped for %s: %s", key, exc)


def safe_delete(redis_client: redis.Redis, key: str) -> None:
    try:
        redis_client.delete(key)
    except RedisError as exc:
        logger.warning("Redis DELETE skipped for %s: %s", key, exc)
