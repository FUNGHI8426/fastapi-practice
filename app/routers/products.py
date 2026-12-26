import redis
from fastapi import APIRouter, Depends, Query, Response
from sqlalchemy.orm import Session

from app import schemas
from app.core.deps import require_admin
from app.core.rate_limit import (
    product_detail_rate_limiter,
    products_list_rate_limiter,
)
from app.core.redis import get_redis
from app.database import get_db
from app.services import product_service

router = APIRouter(prefix="/products", tags=["Products"])


@router.get(
    "/",
    response_model=schemas.PaginatedProductResponse,
    dependencies=[Depends(products_list_rate_limiter)],
)
def read_products(
    search: str | None = Query(default=None, description="商品名稱關鍵字模糊比對"),
    min_price: int | None = Query(default=None, ge=0, description="最低價格篩選"),
    max_price: int | None = Query(default=None, ge=0, description="最高價格篩選"),
    min_stock: int = Query(default=0, ge=0, description="最低庫存篩選"),
    sort_by: schemas.ProductSortBy = Query(
        default=schemas.ProductSortBy.id, description="排序欄位（id / price / stock）"
    ),
    order: schemas.SortOrder = Query(
        default=schemas.SortOrder.asc, description="排序方向（asc / desc）"
    ),
    page: int = Query(default=1, ge=1, description="頁碼（從 1 開始）"),
    size: int = Query(default=10, ge=1, le=100, description="每頁筆數（1~100）"),
    db: Session = Depends(get_db),
):
    return product_service.list_products(
        db,
        page=page,
        size=size,
        search=search,
        min_price=min_price,
        max_price=max_price,
        min_stock=min_stock,
        sort_by=sort_by,
        order=order,
    )


# 注意：/summary 必須放在 /{product_identifier} 上方，否則會被當成商品識別碼查詢
@router.get("/summary")
def read_inventory_summary(db: Session = Depends(get_db)):
    return product_service.get_inventory_summary(db)


@router.get(
    "/{product_identifier}",
    response_model=schemas.ProductResponse,
    dependencies=[Depends(product_detail_rate_limiter)],
)
def read_product(
    product_identifier: str,
    response: Response,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    if product_identifier.isdigit():
        product, cache_status = product_service.get_product_by_id(
            db,
            redis_client,
            int(product_identifier),
        )
        response.headers["X-Cache"] = cache_status
        return product

    return product_service.get_product_detail(db, product_identifier)


@router.post(
    "/",
    status_code=201,
    dependencies=[Depends(require_admin)],
)
def create_product(
    product_in: schemas.ProductCreate,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    return product_service.create_new_product(db, redis_client, product_in)


@router.patch(
    "/{product_id}",
    response_model=schemas.ProductResponse,
    dependencies=[Depends(require_admin)],
)
def patch_product(
    product_id: int,
    product_in: schemas.ProductPatch,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    return product_service.patch_existing_product(
        db, redis_client, product_id, product_in
    )


@router.put(
    "/{product_name}",
    dependencies=[Depends(require_admin)],
)
def update_product(
    product_name: str,
    product_in: schemas.ProductUpdate,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    return product_service.update_existing_product(
        db, redis_client, product_name, product_in
    )


@router.delete(
    "/{product_identifier}",
    dependencies=[Depends(require_admin)],
)
def delete_product(
    product_identifier: str,
    db: Session = Depends(get_db),
    redis_client: redis.Redis = Depends(get_redis),
):
    return product_service.delete_existing_product(db, redis_client, product_identifier)
