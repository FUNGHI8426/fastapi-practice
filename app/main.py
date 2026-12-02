from contextlib import asynccontextmanager
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from app import models  # 確保 SQLAlchemy 載入所有資料表定義
from app.config import settings
from app.database import Base, engine, get_db
from app.repositories import product_repo, order_repo
from app.schemas import (
    OrderCreate,
    OrderResponse,
    ProductCreate,
    ProductResponse,
    ProductUpdate,
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # 啟動時自動在 flash_sale_db 建立尚未存在的資料表
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title=settings.app_name, lifespan=lifespan)


@app.get("/")
def read_root():
    return {"store": settings.app_name, "status": "營業中"}


@app.get("/products", response_model=list[ProductResponse])
def get_products(
    max_price: int = 999999,
    min_stock: int = 0,
    db: Session = Depends(get_db),
):
    return product_repo.get_products(db, max_price=max_price, min_stock=min_stock)


# 靜態路徑必須排在 /products/{product_name} 之前，避免被當成商品名稱攔截
@app.get("/products/low-stock")
def get_low_stock(db: Session = Depends(get_db)):
    low_items = product_repo.get_low_stock_products(db, threshold=3)
    return {
        "count": len(low_items),
        "items": [ProductResponse.model_validate(item) for item in low_items],
    }


@app.get("/products/summary")
def get_products_summary(db: Session = Depends(get_db)):
    items = product_repo.get_all_products(db)
    return {
        "total_products": len(items),
        "total_stock_units": sum(item.stock for item in items),
        "total_inventory_value": sum(item.price * item.stock for item in items),
    }


@app.get("/products/{product_name}", response_model=ProductResponse)
def get_product_by_name(product_name: str, db: Session = Depends(get_db)):
    item = product_repo.get_product_by_name(db, product_name)
    if item is None:
        raise HTTPException(status_code=404, detail="查無此商品")
    return item


@app.get("/products/{product_name}/quote")
def get_product_quote(
    product_name: str,
    qty: int = 1,
    db: Session = Depends(get_db),
):
    target_item = product_repo.get_product_by_name(db, product_name)
    if target_item is None:
        raise HTTPException(status_code=404, detail="查無此商品")
    if qty <= 0:
        raise HTTPException(status_code=400, detail="購買數量必須大於0")
    if qty > target_item.stock:
        raise HTTPException(status_code=400, detail="庫存不足")

    return {
        "product": target_item.name,
        "unit_price": target_item.price,
        "qty": qty,
        "total_price": target_item.price * qty,
    }


@app.post("/products", status_code=201)
def create_product(new_product: ProductCreate, db: Session = Depends(get_db)):
    existing = product_repo.get_product_by_name(db, new_product.name)
    if existing is not None:
        raise HTTPException(status_code=400, detail="商品已存在，請勿重複新增")

    created = product_repo.create_product(db, new_product)
    return {
        "message": "商品新增成功",
        "product": ProductResponse.model_validate(created),
    }


@app.put("/products/{product_name}")
def update_product(
    product_name: str,
    updated_product: ProductUpdate,
    db: Session = Depends(get_db),
):
    item = product_repo.get_product_by_name(db, product_name)
    if item is None:
        raise HTTPException(status_code=404, detail="查無此商品無法更新")

    updated = product_repo.update_product(db, item, updated_product)
    return {
        "message": "商品更新成功",
        "product": ProductResponse.model_validate(updated),
    }


@app.delete("/products/{product_name}")
def delete_product(product_name: str, db: Session = Depends(get_db)):
    item = product_repo.get_product_by_name(db, product_name)
    if item is None:
        raise HTTPException(status_code=404, detail="查無此商品無法刪除")

    product_repo.delete_product(db, item)
    return {"message": f"商品 {product_name} 已成功下架刪除"}


@app.post("/orders", status_code=201)
def create_order(order_req: OrderCreate, db: Session = Depends(get_db)):
    item = product_repo.get_product_by_name(db, order_req.product_name)
    if item is None:
        raise HTTPException(status_code=404, detail="查無此商品")
    if item.stock < order_req.qty:
        raise HTTPException(
            status_code=400,
            detail=f"庫存不足，目前僅剩{item.stock}件",
        )

    new_order = product_repo.create_order_and_deduct_stock(db, item, order_req.qty)
    return {
        "message": "下單成功",
        "order": OrderResponse.model_validate(new_order),
        "remaining_stock": item.stock,
    }


@app.get("/orders", response_model=list[OrderResponse])
def get_orders(product_name: str = "", db: Session = Depends(get_db)):
    return product_repo.get_orders(db, product_name=product_name)