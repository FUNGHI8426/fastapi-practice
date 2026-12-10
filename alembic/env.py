import sys
from logging.config import fileConfig
from pathlib import Path

from sqlalchemy import engine_from_config, pool

from alembic import context

# 確保從任何位置執行 alembic 都能正確匯入 app 套件
ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import app.models  # noqa: E402, F401
from app.config import settings  # noqa: E402
from app.database import Base  # noqa: E402

# Alembic Config 物件，對應 alembic.ini 設定
config = context.config

# 從 .env 動態注入資料庫連線字串（將 % 跳脫為 %% 避免 configparser 解析錯誤）
config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))

# 設定 Python logging
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 指定自動比對的模型藍圖
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """離線模式：不實際連線資料庫，只輸出 SQL 腳本。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """連線模式：連上 PostgreSQL 執行比對與遷移。"""
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(connection=connection, target_metadata=target_metadata)

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
