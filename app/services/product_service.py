import json
import math

import redis
from fastapi import HTTPException
from sqlalchemy.orm import Session

from app import schemas
from app.config import settings
from app.core.cache import NULL_SENTINEL, safe_delete, safe_get, safe_set
from app.repositories import product_repo


def list_products(
    db: Session,
    page: int = 1,
    size: int = 10,
    search: str | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    min_stock: int | None = None,
    sort_by: schemas.ProductSortBy = schemas.ProductSortBy.id,
    order: schemas.SortOrder = schemas.SortOrder.asc,
) -> dict:
    skip = (page - 1) * size
    items, total = product_repo.get_products(
        db,
        search=search,
        min_price=min_price,
        max_price=max_price,
        min_stock=min_stock,
        sort_by=sort_by,
        order=order,
        skip=skip,
        limit=size,
    )
    total_pages = math.ceil(total / size) if total > 0 else 1
    return {
        "total": total,
        "page": page,
        "size": size,
        "total_pages": total_pages,
        "items": items,
    }


def get_product_detail(db: Session, product_name: str):
    product = product_repo.get_product_by_name(db, product_name)
    if not product:
        raise HTTPException(status_code=404, detail=f"找不到商品：{product_name}")
    return product


def get_product_by_id(
    db: Session,
    redis_client: redis.Redis,
    product_id: int,
) -> tuple[schemas.ProductResponse, str]:
    cache_key = f"product:{product_id}"

    # 1. 先查 Redis（Redis 斷線或 key 不存在時，safe_get 回傳 None）
    cached_raw = safe_get(redis_client, cache_key)
    if cached_raw == NULL_SENTINEL:
        raise HTTPException(
            status_code=404,
            detail=f"找不到商品 ID：{product_id}",
            headers={"X-Cache": "HIT-NULL"},
        )
    if cached_raw is not None:
        product_data = json.loads(cached_raw)
        return schemas.ProductResponse.model_validate(product_data), "HIT"

    # 2. Cache Miss 才查 PostgreSQL；查無資料先寫短 TTL 空標記再回 404
    product = product_repo.get_by_id(db, product_id)
    if not product:
        safe_set(
            redis_client,
            cache_key,
            NULL_SENTINEL,
            ttl=settings.REDIS_NULL_CACHE_TTL_SECONDS,
        )
        raise HTTPException(
            status_code=404,
            detail=f"找不到商品 ID：{product_id}",
            headers={"X-Cache": "MISS"},
        )

    # 3. 轉成 Pydantic Schema 後序列化寫入 Redis 並帶入 TTL
    product_schema = schemas.ProductResponse.model_validate(product)
    safe_set(
        redis_client,
        cache_key,
        product_schema.model_dump_json(),
        ttl=settings.REDIS_CACHE_TTL_SECONDS,
    )
    return product_schema, "MISS"


def create_new_product(
    db: Session,
    redis_client: redis.Redis,
    product_in: schemas.ProductCreate,
):
    existing = product_repo.get_product_by_name(db, product_in.name)
    if existing:
        raise HTTPException(
            status_code=400, detail=f"商品名稱 '{product_in.name}' 已存在"
        )

    try:
        product = product_repo.create_product(
            db,
            name=product_in.name,
            price=product_in.price,
            stock=product_in.stock,
            description=product_in.description,
        )
    except Exception:
        db.rollback()
        raise

    # DB commit 成功後清除可能殘留的 __NULL__ 空標記
    safe_delete(redis_client, f"product:{product.id}")
    return product


def update_existing_product(
    db: Session,
    redis_client: redis.Redis,
    product_name: str,
    product_in: schemas.ProductUpdate,
):
    product = product_repo.get_product_by_name(db, product_name)
    if not product:
        raise HTTPException(status_code=404, detail=f"找不到商品：{product_name}")

    try:
        if product_in.price is not None:
            product.price = product_in.price
        if product_in.stock is not None:
            product.stock = product_in.stock
        if product_in.description is not None:
            product.description = product_in.description
        db.commit()
        db.refresh(product)
    except Exception:
        db.rollback()
        raise

    # DB commit 成功後再刪快取
    safe_delete(redis_client, f"product:{product.id}")
    return product


def patch_existing_product(
    db: Session,
    redis_client: redis.Redis,
    product_id: int,
    product_in: schemas.ProductPatch,
):
    product = product_repo.get_by_id(db, product_id)
    if not product:
        raise HTTPException(status_code=404, detail=f"找不到商品 ID：{product_id}")

    try:
        if product_in.name is not None:
            normalized_name = product_in.name.lower()
            existing = product_repo.get_by_name(db, normalized_name)
            if existing and existing.id != product.id:
                raise HTTPException(
                    status_code=400, detail=f"商品名稱 '{product_in.name}' 已存在"
                )
            product.name = normalized_name
        if product_in.price is not None:
            product.price = product_in.price
        if product_in.stock is not None:
            product.stock = product_in.stock
        if product_in.description is not None:
            product.description = product_in.description

        db.commit()
        db.refresh(product)
    except Exception:
        db.rollback()
        raise

    # DB commit 成功後再刪快取
    safe_delete(redis_client, f"product:{product.id}")
    return product


def delete_existing_product(
    db: Session,
    redis_client: redis.Redis,
    product_identifier: str,
):
    product = (
        product_repo.get_by_id(db, int(product_identifier))
        if product_identifier.isdigit()
        else product_repo.get_product_by_name(db, product_identifier)
    )
    if not product:
        raise HTTPException(status_code=404, detail=f"找不到商品：{product_identifier}")

    product_id = product.id
    product_name = product.name

    try:
        product_repo.delete_product(db, product)
    except Exception:
        db.rollback()
        raise

    # DB 刪除成功後再刪快取
    safe_delete(redis_client, f"product:{product_id}")
    return {"message": f"商品 '{product_name}' 已刪除"}


def get_inventory_summary(db: Session):
    products = product_repo.get_all_products(db)
    total_items = len(products)
    total_stock = sum(p.stock for p in products)
    total_value = sum(p.price * p.stock for p in products)
    return {
        "total_products": total_items,
        "total_stock": total_stock,
        "total_inventory_value": total_value,
    }
