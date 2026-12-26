import json

from app import schemas
from app.config import settings
from app.core.redis import get_redis
from app.main import app
from app.repositories import product_repo
from app.services import product_service
from tests.conftest import fake_redis, override_get_redis
from tests.test_cache_penetration import BrokenRedis


def test_product_detail_cache_miss_then_hit(client, db, monkeypatch):
    """第 1 次查 DB 並回填快取（MISS），第 2 次直接命中 Redis（HIT）不打 DB。"""
    created = product_service.create_new_product(
        db,
        fake_redis,
        schemas.ProductCreate(
            name="cache-test-item",
            price=1000,
            stock=5,
            description="miss hit test",
        ),
    )
    cache_key = f"product:{created.id}"

    call_count = 0
    original_get_by_id = product_repo.get_by_id

    def spy_get_by_id(session, product_id: int):
        nonlocal call_count
        call_count += 1
        return original_get_by_id(session, product_id)

    monkeypatch.setattr(product_repo, "get_by_id", spy_get_by_id)

    res1 = client.get(f"/products/{created.id}")
    assert res1.status_code == 200
    assert res1.headers["X-Cache"] == "MISS"
    assert res1.json()["price"] == 1000
    assert call_count == 1

    cached_raw = fake_redis.get(cache_key)
    assert cached_raw is not None
    assert json.loads(cached_raw)["price"] == 1000
    assert fake_redis.ttls[cache_key] == settings.REDIS_CACHE_TTL_SECONDS

    res2 = client.get(f"/products/{created.id}")
    assert res2.status_code == 200
    assert res2.headers["X-Cache"] == "HIT"
    assert res2.json()["price"] == 1000
    assert call_count == 1


def test_patch_product_invalidates_cache(client, db):
    """PATCH 更新後應刪除快取，下次查詢為 MISS 並拿到新價格。"""
    created = product_service.create_new_product(
        db,
        fake_redis,
        schemas.ProductCreate(
            name="patch-cache-item",
            price=1000,
            stock=5,
            description="before patch",
        ),
    )
    cache_key = f"product:{created.id}"

    assert client.get(f"/products/{created.id}").headers["X-Cache"] == "MISS"
    assert fake_redis.get(cache_key) is not None

    product_service.patch_existing_product(
        db,
        fake_redis,
        created.id,
        schemas.ProductPatch(price=2000),
    )
    assert fake_redis.get(cache_key) is None

    res_after = client.get(f"/products/{created.id}")
    assert res_after.status_code == 200
    assert res_after.headers["X-Cache"] == "MISS"
    assert res_after.json()["price"] == 2000


def test_put_product_invalidates_cache(client, db):
    """PUT 更新後應刪除快取，下次查詢為 MISS 並拿到更新後欄位。"""
    created = product_service.create_new_product(
        db,
        fake_redis,
        schemas.ProductCreate(
            name="put-cache-item",
            price=1200,
            stock=4,
            description="before put",
        ),
    )
    cache_key = f"product:{created.id}"

    assert client.get(f"/products/{created.id}").headers["X-Cache"] == "MISS"
    assert fake_redis.get(cache_key) is not None

    product_service.update_existing_product(
        db,
        fake_redis,
        created.name,
        schemas.ProductUpdate(
            price=2500,
            stock=8,
            description="after put",
        ),
    )
    assert fake_redis.get(cache_key) is None

    res_after = client.get(f"/products/{created.id}")
    assert res_after.status_code == 200
    assert res_after.headers["X-Cache"] == "MISS"
    assert res_after.json()["price"] == 2500
    assert res_after.json()["stock"] == 8


def test_delete_product_invalidates_cache(client, db):
    """DELETE 刪除商品後應清除快取，避免後續查詢讀到舊快取仍回 200。"""
    created = product_service.create_new_product(
        db,
        fake_redis,
        schemas.ProductCreate(
            name="delete-cache-item",
            price=900,
            stock=3,
            description="to be deleted",
        ),
    )
    cache_key = f"product:{created.id}"

    assert client.get(f"/products/{created.id}").headers["X-Cache"] == "MISS"
    assert fake_redis.get(cache_key) is not None

    product_service.delete_existing_product(db, fake_redis, str(created.id))
    assert fake_redis.get(cache_key) is None

    res_after = client.get(f"/products/{created.id}")
    assert res_after.status_code == 404
    assert res_after.headers["X-Cache"] == "MISS"


def test_product_detail_redis_down_degrades_to_db(client, db):
    """既有商品遇 Redis 斷線時，safe_get 回傳 None，應優雅降級查 DB 並回 200。"""
    created = product_service.create_new_product(
        db,
        fake_redis,
        schemas.ProductCreate(
            name="degrade-test-item",
            price=1500,
            stock=2,
            description="redis down test",
        ),
    )

    app.dependency_overrides[get_redis] = lambda: BrokenRedis()
    try:
        res = client.get(f"/products/{created.id}")
        assert res.status_code == 200
        assert res.headers["X-Cache"] == "MISS"
        assert res.json()["name"] == "degrade-test-item"
    finally:
        app.dependency_overrides[get_redis] = override_get_redis
