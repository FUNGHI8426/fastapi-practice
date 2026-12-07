from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product


def get_products(
    db: Session,
    max_price: int | None = None,
    min_stock: int | None = None,
) -> list[Product]:
    stmt = select(Product)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    if min_stock is not None:
        stmt = stmt.where(Product.stock >= min_stock)
    return list(db.scalars(stmt.order_by(Product.id.asc())).all())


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
    return get_products(db)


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