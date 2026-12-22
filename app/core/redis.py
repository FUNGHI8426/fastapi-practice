import logging

import redis
from redis.exceptions import RedisError

from app.config import settings

logger = logging.getLogger(__name__)

# 對齊專案現有的同步 def 路由與 SQLAlchemy Session，並由底層管理連線池
# decode_responses=True 讓 r.get() 直接回傳 str，免去手動 .decode("utf-8")
# 顯式設定 1 秒超時，避免 Redis 無回應時長時間卡住 API 請求
redis_client = redis.from_url(
    settings.REDIS_URL,
    decode_responses=True,
    socket_connect_timeout=1,
    socket_timeout=1,
)


def get_redis() -> redis.Redis:
    return redis_client


def check_rate_limit(
    redis_client: redis.Redis,
    key: str,
    max_requests: int,
    window_seconds: int,
) -> tuple[bool, int]:
    """固定視窗限流檢查，回傳 (是否放行, Retry-After 秒數)。

    - 允許通過時回傳 (True, 0)
    - 超過上限時回傳 (False, max(ttl, 1))
    - Redis 異常時採 Fail-Open 放行，回傳 (True, 0)
    """
    try:
        count = redis_client.incr(key)
        if count == 1:
            redis_client.expire(key, window_seconds)
            ttl = window_seconds
        else:
            ttl = redis_client.ttl(key)
            # 防呆：若 key 存在但漏設過期時間（TTL 回傳 -1），補設一次避免永久鎖死
            if ttl == -1:
                redis_client.expire(key, window_seconds)
                ttl = window_seconds

        if count > max_requests:
            return False, max(ttl, 1)

        return True, 0
    except RedisError as exc:
        logger.warning("Redis rate limit failed (key=%s), fail-open: %s", key, exc)
        return True, 0
