import redis
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.cache import safe_delete
from app.models import Order, OrderStatus, User, UserRole
from app.repositories import order_repo, product_repo


def _get_authorized_order(
    db: Session,
    order_id: int,
    current_user: User,
) -> Order:
    order = order_repo.get_order_by_id(db, order_id)
    if order is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"找不到訂單 ID：{order_id}",
        )

    if order.user_id != current_user.id and current_user.role != UserRole.admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="無權限存取此訂單",
        )

    return order


def place_order(
    db: Session,
    redis_client: redis.Redis,
    product_name: str,
    qty: int,
    user_id: int,
) -> Order:
    try:
        product = product_repo.get_by_name_for_update(db, product_name)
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

        product_id = product.id
        product.stock -= qty
        total_price = product.price * qty

        new_order = order_repo.create_order_draft(
            db=db,
            product_id=product_id,
            qty=qty,
            total_price=total_price,
            user_id=user_id,
        )

        db.commit()
        db.refresh(new_order)
    except Exception:
        db.rollback()
        raise

    # DB commit 成功後再刪快取，避免詳情頁顯示舊庫存
    safe_delete(redis_client, f"product:{product_id}")
    return new_order


def get_order_detail(
    db: Session,
    order_id: int,
    current_user: User,
) -> Order:
    return _get_authorized_order(db, order_id, current_user)


def cancel_order(
    db: Session,
    redis_client: redis.Redis,
    order_id: int,
    current_user: User,
) -> Order:
    order = _get_authorized_order(db, order_id, current_user)

    if order.status != OrderStatus.pending:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"目前訂單狀態為 {order.status}，無法取消",
        )

    product_id = order.product.id if order.product is not None else None

    try:
        order.status = OrderStatus.cancelled
        if order.product is not None:
            order.product.stock += order.qty

        db.commit()
        db.refresh(order)
    except Exception:
        db.rollback()
        raise

    # DB commit 成功後再刪快取，讓回補後的庫存生效
    if product_id is not None:
        safe_delete(redis_client, f"product:{product_id}")
    return order


def get_my_orders(db: Session, user_id: int) -> list[Order]:
    return order_repo.get_orders_by_user(db, user_id)


def get_my_orders_cursor(
    db: Session,
    user_id: int,
    cursor: int | None = None,
    limit: int = 10,
    min_amount: int | None = None,
) -> dict:
    orders = order_repo.get_orders_by_cursor(
        db=db,
        user_id=user_id,
        cursor=cursor,
        limit=limit,
        min_amount=min_amount,
    )

    has_more = len(orders) > limit
    items = orders[:limit]
    next_cursor = items[-1].id if (has_more and items) else None

    return {
        "items": items,
        "next_cursor": next_cursor,
        "has_more": has_more,
    }


def get_all_orders(db: Session) -> list[Order]:
    return order_repo.get_all_orders(db)
