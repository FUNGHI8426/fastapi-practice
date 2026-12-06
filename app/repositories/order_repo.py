from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Order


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
        user_id=user_id,
    )
    db.add(new_order)
    db.flush()
    return new_order


def get_orders_by_user(db: Session, user_id: int) -> list[Order]:
    stmt = (
        select(Order)
        .options(joinedload(Order.product))
        .where(Order.user_id == user_id)
        .order_by(Order.id.desc())
    )
    return list(db.scalars(stmt).all())
