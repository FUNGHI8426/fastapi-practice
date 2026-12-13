from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload, selectinload

from app.models import Order, OrderStatus


def create_order_draft(
    db: Session,
    product_id: int,
    qty: int,
    total_price: int,
    user_id: int,
) -> Order:
    new_order = Order(
        product_id=product_id,
        qty=qty,
        total_price=total_price,
        status=OrderStatus.pending,
        user_id=user_id,
    )
    db.add(new_order)
    db.flush()
    return new_order


def get_order_by_id(db: Session, order_id: int) -> Order | None:
    stmt = select(Order).options(joinedload(Order.product)).where(Order.id == order_id)
    return db.scalars(stmt).first()


def get_orders_by_user(db: Session, user_id: int) -> list[Order]:
    stmt = (
        select(Order)
        .options(joinedload(Order.product))
        .where(Order.user_id == user_id)
        .order_by(Order.id.desc())
    )
    return list(db.scalars(stmt).all())


def get_orders_by_cursor(
    db: Session,
    user_id: int,
    cursor: int | None = None,
    limit: int = 10,
    min_amount: int | None = None,
) -> list[Order]:
    stmt = (
        select(Order)
        .options(selectinload(Order.product))
        .where(Order.user_id == user_id)
    )

    if min_amount is not None:
        stmt = stmt.where(Order.total_price >= min_amount)

    if cursor is not None:
        stmt = stmt.where(Order.id < cursor)

    stmt = stmt.order_by(Order.id.desc()).limit(limit + 1)
    return list(db.scalars(stmt).all())


def get_all_orders(db: Session) -> list[Order]:
    stmt = select(Order).options(selectinload(Order.product)).order_by(Order.id.desc())
    return list(db.scalars(stmt).all())
