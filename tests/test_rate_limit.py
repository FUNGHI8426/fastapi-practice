import time
from types import SimpleNamespace

from redis.exceptions import ConnectionError as RedisConnectionError

from app.config import settings
from app.core.deps import get_current_user
from app.core.redis import check_rate_limit, get_redis
from app.main import app
from tests.conftest import fake_redis, override_get_redis


class BrokenRedis:
    """模擬 Redis 斷線或逾時，驗證限流與端點 Fail-Open 容錯。"""

    def get(self, key: str) -> str | None:
        raise RedisConnectionError("redis down")

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        raise RedisConnectionError("redis down")

    def delete(self, key: str) -> int:
        raise RedisConnectionError("redis down")

    def incr(self, key: str, amount: int = 1) -> int:
        raise RedisConnectionError("redis down")

    def expire(self, key: str, time_seconds: int) -> bool:
        raise RedisConnectionError("redis down")

    def ttl(self, key: str) -> int:
        raise RedisConnectionError("redis down")
    
    def pipeline(self):
        raise RedisConnectionError("redis down")

def test_product_detail_rate_limit_blocks_after_quota(client):
    limit = settings.REDIS_RATE_LIMIT_REQUESTS

    # 用不存在的商品 ID 避開 DB 預填資料，404 代表已通過限流進入查詢層
    for _ in range(limit):
        resp = client.get("/products/99999")
        assert resp.status_code == 404

    blocked = client.get("/products/99999")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) >= 1


def test_product_detail_rate_limit_resets_after_window(client):
    limit = settings.REDIS_RATE_LIMIT_REQUESTS

    for _ in range(limit):
        assert client.get("/products/99999").status_code == 404

    assert client.get("/products/99999").status_code == 429

    rl_keys = [k for k in fake_redis.store if k.startswith("rate:product_detail:")]
    assert len(rl_keys) == 1

    # 直接將過期時間撥到過去，模擬視窗到期而不必 sleep
    fake_redis.expires_at[rl_keys[0]] = time.monotonic() - 1

    recovered = client.get("/products/99999")
    assert recovered.status_code == 404


def test_check_rate_limit_recovers_missing_ttl():
    key = "rate:missing_ttl:test"
    fake_redis.incr(key)  # 模擬上次 INCR 後崩潰，TTL 為 -1
    assert fake_redis.ttl(key) == -1

    allowed, retry_after = check_rate_limit(
        fake_redis,
        key,
        max_requests=5,
        window_seconds=30,
    )
    assert allowed is True
    assert retry_after == 0
    assert 1 <= fake_redis.ttl(key) <= 30


def test_check_rate_limit_fail_open_on_redis_error():
    broken = BrokenRedis()

    allowed, retry_after = check_rate_limit(
        broken,
        "rate:fail_open:test",
        max_requests=5,
        window_seconds=60,
    )
    assert allowed is True
    assert retry_after == 0


def test_product_detail_endpoint_fail_open_when_redis_down(client):
    app.dependency_overrides[get_redis] = lambda: BrokenRedis()
    try:
        for _ in range(settings.REDIS_RATE_LIMIT_REQUESTS + 2):
            resp = client.get("/products/99999")
            # Fail-Open：既不會變 429 也不會炸 500，正常退回 DB 回傳 404
            assert resp.status_code == 404
    finally:
        app.dependency_overrides[get_redis] = override_get_redis


def test_login_rate_limit_blocks_after_five(client):
    creds = {"username": "no_such_user", "password": "wrong"}

    # 第 1～5 次即便帳密錯誤也應放行進入驗證流程，而不是被限流擋下
    for _ in range(5):
        resp = client.post("/auth/login", data=creds)
        assert resp.status_code in (400, 401)

    blocked = client.post("/auth/login", data=creds)
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers
    assert int(blocked.headers["Retry-After"]) >= 1


def test_login_and_products_scopes_are_independent(client):
    creds = {"username": "no_such_user", "password": "wrong"}

    for _ in range(5):
        client.post("/auth/login", data=creds)
    assert client.post("/auth/login", data=creds).status_code == 429

    # 打爆 login 配額後，同一個來源 IP 存取公開商品列表仍應正常放行
    products_resp = client.get("/products/")
    assert products_resp.status_code == 200


def test_orders_rate_limit_isolates_by_user_id(client):
    payload = {"product_name": "__rl_missing__", "qty": 1}
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=101)
    try:
        for _ in range(10):
            resp = client.post("/orders", json=payload)
            assert resp.status_code not in (422, 429, 500)

        blocked = client.post("/orders", json=payload)
        assert blocked.status_code == 429
        assert "Retry-After" in blocked.headers
        assert int(blocked.headers["Retry-After"]) >= 1

        # 模擬同一個來源 IP 下的另一位已登入會員，應使用獨立的 user:102 計數
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=102)
        other_user_resp = client.post("/orders", json=payload)
        assert other_user_resp.status_code not in (422, 429, 500)

        assert "rate:orders:user:101" in fake_redis.store
        assert "rate:orders:user:102" in fake_redis.store
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_login_endpoint_fail_open_when_redis_down(client):
    creds = {"username": "no_such_user", "password": "wrong"}
    app.dependency_overrides[get_redis] = lambda: BrokenRedis()
    try:
        for _ in range(7):
            resp = client.post("/auth/login", data=creds)
            assert resp.status_code in (400, 401)
    finally:
        app.dependency_overrides[get_redis] = override_get_redis
