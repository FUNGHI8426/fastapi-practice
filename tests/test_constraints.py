import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Product


def test_product_negative_stock_insert_raises_integrity_error(db):
    product = Product(name="Negative Stock Item", price=100, stock=-1)
    db.add(product)

    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    db.rollback()

    assert "ck_products_stock_non_negative" in str(exc_info.value)


def test_product_negative_stock_update_raises_integrity_error(db):
    product = Product(name="Valid Stock Item", price=30000, stock=5)
    db.add(product)
    db.commit()
    db.refresh(product)
    product_id = product.id

    product.stock = -1
    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    db.rollback()

    assert "ck_products_stock_non_negative" in str(exc_info.value)
    saved = db.get(Product, product_id)
    assert saved is not None
    assert saved.stock == 5


def test_product_negative_price_raises_integrity_error(db):
    product = Product(name="Negative Price Item", price=-100, stock=5)
    db.add(product)

    with pytest.raises(IntegrityError) as exc_info:
        db.flush()
    db.rollback()

    assert "ck_products_price_non_negative" in str(exc_info.value)


def test_product_zero_price_and_stock_allowed(db):
    product = Product(name="Free Sample", price=0, stock=0)
    db.add(product)
    db.commit()
    db.refresh(product)

    assert product.id is not None
    assert product.price == 0
    assert product.stock == 0
