from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app import schemas
from app.database import get_db
from app.services import product_service

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("/", response_model=schemas.PaginatedProductResponse)
def read_products(
    search: str | None = Query(default=None, description="商品名稱關鍵字模糊搜尋"),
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


# 注意：/summary 必須放在 /{product_name} 上方，否則會被當成商品名稱查詢
@router.get("/summary")
def read_inventory_summary(db: Session = Depends(get_db)):
    return product_service.get_inventory_summary(db)


@router.get("/{product_name}")
def read_product_by_name(product_name: str, db: Session = Depends(get_db)):
    return product_service.get_product_detail(db, product_name)


@router.post("/", status_code=201)
def create_product(product_in: schemas.ProductCreate, db: Session = Depends(get_db)):
    return product_service.create_new_product(db, product_in)


@router.put("/{product_name}")
def update_product(
    product_name: str,
    product_in: schemas.ProductUpdate,
    db: Session = Depends(get_db),
):
    return product_service.update_existing_product(db, product_name, product_in)


@router.delete("/{product_name}")
def delete_product(product_name: str, db: Session = Depends(get_db)):
    return product_service.delete_existing_product(db, product_name)
