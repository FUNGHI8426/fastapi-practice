from typing import Annotated

import redis
from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from redis.exceptions import RedisError
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app import models
from app.core.redis import get_redis
from app.database import engine, get_db
from app.routers import admin, auth, orders, products

models.Base.metadata.create_all(bind=engine)

app = FastAPI(title="線上購物與限時搶購後端 API")

app.include_router(auth.router)
app.include_router(products.router)
app.include_router(orders.router)
app.include_router(admin.router)


def check_db(db: Session) -> bool:
    try:
        db.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        return False


def check_redis(r: redis.Redis) -> bool:
    try:
        return bool(r.ping())
    except RedisError:
        return False


@app.get("/")
def root():
    return {"status": "ok", "message": "Router-Service-Repository 三層架構啟動成功"}


@app.get("/health")
def health_check(
    db: Annotated[Session, Depends(get_db)],
    r: Annotated[redis.Redis, Depends(get_redis)],
) -> JSONResponse:
    db_up = check_db(db)
    redis_up = check_redis(r)

    if not db_up:
        overall_status = "error"
        http_status = status.HTTP_503_SERVICE_UNAVAILABLE
    elif not redis_up:
        overall_status = "degraded"
        http_status = status.HTTP_200_OK
    else:
        overall_status = "ok"
        http_status = status.HTTP_200_OK

    return JSONResponse(
        status_code=http_status,
        content={
            "status": overall_status,
            "database": "up" if db_up else "down",
            "redis": "up" if redis_up else "down",
        },
    )
