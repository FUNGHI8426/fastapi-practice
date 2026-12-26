from redis.exceptions import ConnectionError as RedisConnectionError
from sqlalchemy.exc import SQLAlchemyError

from app.core.redis import get_redis
from app.database import get_db
from app.main import app


class BrokenSession:
    def execute(self, *args, **kwargs):
        raise SQLAlchemyError("simulated database connection failure")


class BrokenRedis:
    def ping(self) -> bool:
        raise RedisConnectionError("simulated redis connection failure")


def override_broken_db():
    yield BrokenSession()


def override_broken_redis() -> BrokenRedis:
    return BrokenRedis()


def test_health_ok(client):
    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {
        "status": "ok",
        "database": "up",
        "redis": "up",
    }


def test_health_redis_down_degraded(client):
    app.dependency_overrides[get_redis] = override_broken_redis

    res = client.get("/health")
    assert res.status_code == 200
    assert res.json() == {
        "status": "degraded",
        "database": "up",
        "redis": "down",
    }


def test_health_db_down_returns_503(client):
    app.dependency_overrides[get_db] = override_broken_db

    res = client.get("/health")
    assert res.status_code == 503
    assert res.json() == {
        "status": "error",
        "database": "down",
        "redis": "up",
    }


def test_health_both_down_returns_503(client):
    app.dependency_overrides[get_db] = override_broken_db
    app.dependency_overrides[get_redis] = override_broken_redis

    res = client.get("/health")
    assert res.status_code == 503
    assert res.json() == {
        "status": "error",
        "database": "down",
        "redis": "down",
    }
