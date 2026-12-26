import redis
from fastapi import Depends, HTTPException, Request, status

from app.config import settings
from app.core.deps import get_current_user
from app.core.redis import check_rate_limit, get_redis
from app.models import User


class _BaseRateLimiter:
    """固定視窗限流共用基底，負責接收配額參數與執行檢查。"""

    def __init__(self, scope: str, limit: int, window_seconds: int) -> None:
        self.scope = scope
        self.limit = limit
        self.window_seconds = window_seconds

    def _enforce(self, redis_client: redis.Redis, identifier: str) -> None:
        key = f"rate:{self.scope}:{identifier}"
        allowed, retry_after = check_rate_limit(
            redis_client,
            key,
            max_requests=self.limit,
            window_seconds=self.window_seconds,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="請求過於頻繁，請稍後再試",
                headers={"Retry-After": str(retry_after)},
            )


class RateLimiter(_BaseRateLimiter):
    """IP 維度的固定視窗限流依賴（適合公開或未登入端點）。"""

    def __call__(
        self,
        request: Request,
        redis_client: redis.Redis = Depends(get_redis),
    ) -> None:
        # 尚未掛載反向代理前，直接取 TCP 連線來源 IP（避免盲信可偽造的 X-Forwarded-For）
        client_ip = request.client.host if request.client else "unknown"
        self._enforce(redis_client, f"ip:{client_ip}")


class UserRateLimiter(_BaseRateLimiter):
    """會員 ID 維度的固定視窗限流依賴（適合需登入端點，避免共用 IP 誤傷）。"""

    def __call__(
        self,
        current_user: User = Depends(get_current_user),
        redis_client: redis.Redis = Depends(get_redis),
    ) -> None:
        self._enforce(redis_client, f"user:{current_user.id}")


# 各端點共用的限流實例
login_rate_limiter = RateLimiter(scope="login", limit=5, window_seconds=60)
orders_rate_limiter = UserRateLimiter(scope="orders", limit=10, window_seconds=60)
products_list_rate_limiter = RateLimiter(scope="products", limit=60, window_seconds=60)
product_detail_rate_limiter = RateLimiter(
    scope="product_detail",
    limit=settings.REDIS_RATE_LIMIT_REQUESTS,
    window_seconds=settings.REDIS_RATE_LIMIT_WINDOW_SECONDS,
)
