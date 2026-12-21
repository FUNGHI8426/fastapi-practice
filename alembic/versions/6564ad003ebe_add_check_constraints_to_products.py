"""add check constraints to products

Revision ID: 6564ad003ebe
Revises: 47ed40d60584
Create Date: 2026-12-21 21:05:57.072329

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6564ad003ebe'
down_revision: Union[str, Sequence[str], None] = '47ed40d60584'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 先移除早期手動建表遺留的舊約束；使用 IF EXISTS 確保未來在全新空資料庫跑遷移也不會失敗
    op.execute("ALTER TABLE products DROP CONSTRAINT IF EXISTS products_stock_check")
    op.execute("ALTER TABLE products DROP CONSTRAINT IF EXISTS products_price_check")

    op.create_check_constraint(
        "ck_products_stock_non_negative",
        "products",
        "stock >= 0",
    )
    op.create_check_constraint(
        "ck_products_price_non_negative",
        "products",
        "price >= 0",
    )


def downgrade() -> None:
    op.drop_constraint("ck_products_price_non_negative", "products", type_="check")
    op.drop_constraint("ck_products_stock_non_negative", "products", type_="check")

    # 還原回 47ed40d60584 之前的資料庫狀態（注意：若升版後插入過 price = 0 的資料，這條會失敗）
    op.create_check_constraint(
        "products_stock_check",
        "products",
        "stock >= 0",
    )
    op.create_check_constraint(
        "products_price_check",
        "products",
        "price > 0",
    )
