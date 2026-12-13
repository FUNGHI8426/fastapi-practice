import math

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app import schemas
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


def create_new_product(db: Session, product_in: schemas.ProductCreate):
    existing = product_repo.get_product_by_name(db, product_in.name)
    if existing:
        raise HTTPException(
            status_code=400, detail=f"商品名稱 '{product_in.name}' 已存在"
        )

    try:
        return product_repo.create_product(
            db,
            name=product_in.name,
            price=product_in.price,
            stock=product_in.stock,
            description=product_in.description,
        )
    except Exception:
        db.rollback()
        raise


def update_existing_product(
    db: Session, product_name: str, product_in: schemas.ProductUpdate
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
        return product
    except Exception:
        db.rollback()
        raise


def patch_existing_product(
    db: Session, product_id: int, product_in: schemas.ProductPatch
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
        return product
    except Exception:
        db.rollback()
        raise


def delete_existing_product(db: Session, product_identifier: str):
    product = (
        product_repo.get_by_id(db, int(product_identifier))
        if product_identifier.isdigit()
        else product_repo.get_product_by_name(db, product_identifier)
    )
    if not product:
        raise HTTPException(status_code=404, detail=f"找不到商品：{product_identifier}")

    try:
        product_repo.delete_product(db, product)
        return {"message": f"商品 '{product.name}' 已刪除"}
    except Exception:
        db.rollback()
        raise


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
