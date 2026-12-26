import math
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.redis import get_redis
from app.database import Base, get_db
from app.main import app

# 1. 建立測試專用的 SQLite 資料庫引擎，不污染正式 PostgreSQL
SQLALCHEMY_DATABASE_URL = "sqlite:///./test.db"

test_engine = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
)

TestingSessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=test_engine,
)


class FakePipeline:
    """模擬 redis-py 的 pipeline() context manager，支援排隊指令與一次 execute()。"""

    def __init__(self, fake_redis: "FakeRedis") -> None:
        self.fake_redis = fake_redis
        self._commands: list[tuple[str, tuple]] = []

    def __enter__(self) -> "FakePipeline":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._commands.clear()

    def incr(self, key: str, amount: int = 1) -> "FakePipeline":
        self._commands.append(("incr", (key, amount)))
        return self

    def ttl(self, key: str) -> "FakePipeline":
        self._commands.append(("ttl", (key,)))
        return self

    def execute(self) -> list:
        results = []
        for cmd, args in self._commands:
            results.append(getattr(self.fake_redis, cmd)(*args))
        self._commands.clear()
        return results


# 記憶體版 FakeRedis，讓 pytest 在沒有啟動 Redis 容器時也能獨立執行
class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}
        # 保留原始 TTL 秒數，相容既有的快取測試斷言
        self.ttls: dict[str, int | None] = {}
        self.expires_at: dict[str, float] = {}

    def _purge_if_expired(self, key: str) -> None:
        deadline = self.expires_at.get(key)
        if deadline is not None and time.monotonic() >= deadline:
            self.store.pop(key, None)
            self.ttls.pop(key, None)
            self.expires_at.pop(key, None)

    def get(self, key: str) -> str | None:
        self._purge_if_expired(key)
        return self.store.get(key)

    def set(self, key: str, value: str, ex: int | None = None) -> bool:
        self.store[key] = value
        self.ttls[key] = ex
        if ex is not None:
            self.expires_at[key] = time.monotonic() + ex
        else:
            self.expires_at.pop(key, None)
        return True

    def delete(self, key: str) -> int:
        self._purge_if_expired(key)
        existed = key in self.store
        self.store.pop(key, None)
        self.ttls.pop(key, None)
        self.expires_at.pop(key, None)
        return 1 if existed else 0

    def incr(self, key: str, amount: int = 1) -> int:
        self._purge_if_expired(key)
        current = self.store.get(key)
        if current is None:
            new_value = amount
            self.ttls[key] = None
        else:
            new_value = int(current) + amount
        self.store[key] = str(new_value)
        return new_value

    def expire(self, key: str, time_seconds: int) -> bool:
        self._purge_if_expired(key)
        if key not in self.store:
            return False
        self.ttls[key] = time_seconds
        self.expires_at[key] = time.monotonic() + time_seconds
        return True

    def ttl(self, key: str) -> int:
        self._purge_if_expired(key)
        if key not in self.store:
            return -2
        deadline = self.expires_at.get(key)
        if deadline is None:
            return -1
        remaining = deadline - time.monotonic()
        return max(math.ceil(remaining), 1)

    def pipeline(self) -> FakePipeline:
        return FakePipeline(self)

    def ping(self) -> bool:
        return True

    def clear(self) -> None:
        self.store.clear()
        self.ttls.clear()
        self.expires_at.clear()


fake_redis = FakeRedis()


# 2. 依賴覆寫函式：把 get_db 導向 test.db，把 get_redis 導向 FakeRedis
def override_get_db():
    db = TestingSessionLocal()
    try:
        yield db
    finally:
        db.close()


def override_get_redis() -> FakeRedis:
    return fake_redis


# 3. 自動建表、清表與清空假快取，確保每個測試函式彼此隔離
@pytest.fixture(autouse=True)
def setup_test_db():
    Base.metadata.create_all(bind=test_engine)
    fake_redis.clear()
    yield
    fake_redis.clear()
    Base.metadata.drop_all(bind=test_engine)


# 4. 測試資料庫 Session 夾具：供測試程式直接寫入或授權測試帳號（例如設定 role="admin"）
@pytest.fixture
def db():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


# 5. 測試客戶端夾具：啟用 dependency_overrides 並在測試結束後復原
@pytest.fixture
def client():
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_redis] = override_get_redis
    yield TestClient(app)
    app.dependency_overrides.clear()
