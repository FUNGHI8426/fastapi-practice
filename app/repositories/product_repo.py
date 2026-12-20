from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Product
from app.schemas import ProductSortBy, SortOrder

SORT_COLUMN_MAP = {
    ProductSortBy.id: Product.id,
    ProductSortBy.price: Product.price,
    ProductSortBy.stock: Product.stock,
}


def get_products(
    db: Session,
    search: str | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    min_stock: int | None = None,
    sort_by: ProductSortBy = ProductSortBy.id,
    order: SortOrder = SortOrder.asc,
    skip: int = 0,
    limit: int = 10,
) -> tuple[list[Product], int]:
    base_query = select(Product)
    if search:
        base_query = base_query.where(Product.name.ilike(f"%{search}%"))
    if min_price is not None:
        base_query = base_query.where(Product.price >= min_price)
    if max_price is not None:
        base_query = base_query.where(Product.price <= max_price)
    if min_stock is not None:
        base_query = base_query.where(Product.stock >= min_stock)

    total = db.scalar(select(func.count()).select_from(base_query.subquery())) or 0

    sort_col = SORT_COLUMN_MAP[sort_by]
    order_expr = sort_col.asc() if order == SortOrder.asc else sort_col.desc()

    items = list(
        db.scalars(base_query.order_by(order_expr).offset(skip).limit(limit)).all()
    )
    return items, total


def get_by_id(db: Session, product_id: int) -> Product | None:
    return db.scalars(select(Product).where(Product.id == product_id)).first()


def get_by_name(db: Session, name: str) -> Product | None:
    return db.scalars(select(Product).where(Product.name == name.lower())).first()


def get_by_id_for_update(db: Session, product_id: int) -> Product | None:
    stmt = select(Product).where(Product.id == product_id).with_for_update()
    return db.execute(stmt).scalar_one_or_none()


def get_by_name_for_update(db: Session, name: str) -> Product | None:
    stmt = select(Product).where(Product.name == name.lower()).with_for_update()
    return db.execute(stmt).scalar_one_or_none()


def get_by_ids_for_update(db: Session, product_ids: list[int]) -> list[Product]:
    if not product_ids:
        return []
    sorted_ids = sorted(set(product_ids))
    stmt = (
        select(Product)
        .where(Product.id.in_(sorted_ids))
        .order_by(Product.id.asc())
        .with_for_update()
    )
    return list(db.execute(stmt).scalars().all())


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
