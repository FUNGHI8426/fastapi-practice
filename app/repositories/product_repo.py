from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Product


def get_products(
    db: Session,
    max_price: int | None = None,
    min_stock: int | None = None,
    skip: int = 0,
    limit: int = 10,
) -> tuple[list[Product], int]:
    base_query = select(Product)
    if max_price is not None:
        base_query = base_query.where(Product.price <= max_price)
    if min_stock is not None:
        base_query = base_query.where(Product.stock >= min_stock)

    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0
    items = list(
        db.scalars(
            base_query.order_by(Product.id.asc()).offset(skip).limit(limit)
        ).all()
    )
    return items, total


def get_by_name(db: Session, name: str) -> Product | None:
    return db.scalars(select(Product).where(Product.name == name.lower())).first()


def create_product(
    db: Session,
    name: str,
    price: int,
    stock: int,
    description: str | None = None,
) -> Product:
    item = Product(
        name=name.lower(),
        price=price,
        stock=stock,
        description=description,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def get_all_products(db: Session) -> list[Product]:
    return list(db.scalars(select(Product).order_by(Product.id.asc())).all())


def get_product_by_name(db: Session, name: str) -> Product | None:
    return get_by_name(db, name)


def update_product(
    db: Session,
    item: Product,
    price: int,
    stock: int,
    description: str | None = None,
) -> Product:
    item.price = price
    item.stock = stock
    if description is not None:
        item.description = description
    db.commit()
    db.refresh(item)
    return item


def delete_product(db: Session, item: Product) -> None:
    db.delete(item)
    db.commit()