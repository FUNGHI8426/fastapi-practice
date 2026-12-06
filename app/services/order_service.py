from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.models import Order
from app.repositories import order_repo, product_repo


def place_order(
    db: Session,
    product_name: str,
    qty: int,
    user_id: int,
) -> Order:
    # 若你的 product_repo 裡函式名稱不同，請保留你原本已跑通的那一行查詢呼叫
    product = product_repo.get_by_name(db, product_name)
    if product is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"找不到商品：{product_name}",
        )
    if product.stock < qty:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"庫存不足，目前僅剩 {product.stock} 件",
        )

    try:
        product.stock -= qty
        total_price = product.price * qty

        new_order = order_repo.create_order_draft(
            db=db,
            product_id=product.id,
            qty=qty,
            total_price=total_price,
            user_id=user_id,
        )

        db.commit()
        db.refresh(new_order)
        return new_order

    except Exception:
        db.rollback()
        raise


def get_my_orders(db: Session, user_id: int) -> list[Order]:
    return order_repo.get_orders_by_user(db, user_id)
