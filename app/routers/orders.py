from typing import Annotated

import redis
from fastapi import APIRouter, Depends, Path, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.rate_limit import orders_rate_limiter
from app.core.redis import get_redis
from app.database import get_db
from app.models import User
from app.schemas import CursorOrderResponse, OrderCreate, OrderResponse
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post(
    "",
    response_model=OrderResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(orders_rate_limiter)],
)
def create_order(
    order_in: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    redis_client: redis.Redis = Depends(get_redis),
):
    return order_service.place_order(
        db=db,
        redis_client=redis_client,
        product_name=order_in.product_name,
        qty=order_in.qty,
        user_id=current_user.id,
    )


@router.get("", response_model=list[OrderResponse])
def list_my_orders(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return order_service.get_my_orders(db=db, user_id=current_user.id)


@router.get("/me", response_model=CursorOrderResponse)
def list_my_orders_cursor(
    cursor: Annotated[
        int | None, Query(ge=1, description="上一頁最後一筆訂單 ID")
    ] = None,
    limit: Annotated[int, Query(ge=1, le=50, description="每頁筆數（1 到 50）")] = 10,
    min_amount: Annotated[int | None, Query(ge=0, description="最低訂單總金額")] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return order_service.get_my_orders_cursor(
        db=db,
        user_id=current_user.id,
        cursor=cursor,
        limit=limit,
        min_amount=min_amount,
    )


@router.get("/{order_id}", response_model=OrderResponse)
def get_order(
    order_id: Annotated[int, Path(ge=1, description="訂單編號")],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return order_service.get_order_detail(
        db=db,
        order_id=order_id,
        current_user=current_user,
    )


@router.post("/{order_id}/cancel", response_model=OrderResponse)
def cancel_order(
    order_id: Annotated[int, Path(ge=1, description="訂單編號")],
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    redis_client: redis.Redis = Depends(get_redis),
):
    return order_service.cancel_order(
        db=db,
        redis_client=redis_client,
        order_id=order_id,
        current_user=current_user,
    )
