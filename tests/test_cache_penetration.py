from redis.exceptions import RedisError

from app import schemas
from app.config import settings
from app.core.cache import NULL_SENTINEL
from app.core.redis import get_redis
from app.main import app
from app.repositories import product_repo
from app.services import product_service
from tests.conftest import fake_redis, override_get_redis


class BrokenRedis:
    """模擬 Redis 斷線，所有操作皆拋出 RedisError。"""

    def get(self, key: str):
        raise RedisError("Connection refused")

    def set(self, key: str, value: str, ex: int | None = None):
        raise RedisError("Connection refused")

    def delete(self, key: str):
        raise RedisError("Connection refused")

    def incr(self, key: str, amount: int = 1):
        raise RedisError("Connection refused")

    def expire(self, key: str, time_seconds: int):
        raise RedisError("Connection refused")

    def ttl(self, key: str):
        raise RedisError("Connection refused")

    def pipeline(self):
        raise RedisError("Connection refused")


def test_nonexistent_product_id_caches_null_sentinel(client, monkeypatch):
    """查無商品 ID：第 1 次寫入 __NULL__ 回 MISS，第 2 次直接回 HIT-NULL 不打 DB。"""
    call_count = 0
    original_get_by_id = product_repo.get_by_id

    def spy_get_by_id(db, product_id: int):
        nonlocal call_count
        call_count += 1
        return original_get_by_id(db, product_id)

    monkeypatch.setattr(product_repo, "get_by_id", spy_get_by_id)

    # 第 1 次：Cache Miss -> 查 DB -> 寫入 __NULL__（短 TTL）-> 回 404 + X-Cache: MISS
    res1 = client.get("/products/999999")
    assert res1.status_code == 404
    assert res1.headers["X-Cache"] == "MISS"
    assert call_count == 1
    assert fake_redis.get("product:999999") == NULL_SENTINEL
    assert fake_redis.ttls["product:999999"] == settings.REDIS_NULL_CACHE_TTL_SECONDS

    # 第 2 次：命中 __NULL__ -> 回 404 + X-Cache: HIT-NULL，DB 查詢次數不增加
    res2 = client.get("/products/999999")
    assert res2.status_code == 404
    assert res2.headers["X-Cache"] == "HIT-NULL"
    assert call_count == 1


def test_create_product_clears_existing_null_sentinel(client, db):
    """若先查過尚未存在的 ID 寫入 __NULL__，建立商品後應清掉空標記避免誤回 404。"""
    # 空資料表建立的第一筆商品 ID 會是 1，先故意打一次寫入 __NULL__
    res_miss = client.get("/products/1")
    assert res_miss.status_code == 404
    assert res_miss.headers["X-Cache"] == "MISS"
    assert fake_redis.get("product:1") == NULL_SENTINEL

    created = product_service.create_new_product(
        db,
        fake_redis,
        schemas.ProductCreate(
            name="rtx-test-item",
            price=1000,
            stock=5,
            description="null sentinel invalidation test",
        ),
    )
    assert created.id == 1
    assert fake_redis.get("product:1") is None

    res_after_create = client.get("/products/1")
    assert res_after_create.status_code == 200
    assert res_after_create.headers["X-Cache"] == "MISS"


def test_redis_error_does_not_trigger_hit_null(client):
    """Redis 斷線時 safe_get 回傳 None，應降級查 DB 回 MISS，不可誤判為 HIT-NULL。"""
    app.dependency_overrides[get_redis] = lambda: BrokenRedis()
    try:
        res = client.get("/products/999999")
        assert res.status_code == 404
        assert res.headers["X-Cache"] == "MISS"
    finally:
        app.dependency_overrides[get_redis] = override_get_redis
