from typing import Annotated

import jwt
import redis
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jwt.exceptions import InvalidTokenError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.redis import check_rate_limit, get_redis
from app.database import get_db
from app.models import User, UserRole
from app.repositories import user_repo

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="無法驗證身份憑證，請重新登入",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
        username: str | None = payload.get("sub")
        if username is None:
            raise credentials_exception
    except InvalidTokenError:
        raise credentials_exception from None

    user = user_repo.get_by_username(db, username)
    if user is None:
        raise credentials_exception

    return user


class RoleChecker:
    def __init__(self, allowed_roles: list[UserRole | str]) -> None:
        self.allowed_roles = allowed_roles

    def __call__(
        self,
        current_user: Annotated[User, Depends(get_current_user)],
    ) -> User:
        if current_user.role not in self.allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="權限不足，無法執行此操作",
            )
        return current_user


class RateLimiter:
    def __init__(
        self,
        max_requests: int,
        window_seconds: int,
        scope: str = "global",
    ) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.scope = scope

    def __call__(
        self,
        request: Request,
        redis_client: redis.Redis = Depends(get_redis),
    ) -> None:
        # 尚未掛載反向代理前，直接取 TCP 連線來源 IP（避免盲信可偽造的 X-Forwarded-For）
        client_ip = request.client.host if request.client else "unknown"
        key = f"ratelimit:{self.scope}:{client_ip}"
        allowed, retry_after = check_rate_limit(
            redis_client,
            key,
            max_requests=self.max_requests,
            window_seconds=self.window_seconds,
        )
        if not allowed:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="請求過於頻繁，請稍後再試",
                headers={"Retry-After": str(retry_after)},
            )


require_admin = RoleChecker([UserRole.admin])
product_detail_rate_limiter = RateLimiter(
    max_requests=settings.REDIS_RATE_LIMIT_REQUESTS,
    window_seconds=settings.REDIS_RATE_LIMIT_WINDOW_SECONDS,
    scope="product_detail",
)
