from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.database import get_db
from app.models import User
from app.schemas import CursorOrderResponse, OrderCreate, OrderResponse
from app.services import order_service

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.post("", response_model=OrderResponse, status_code=status.HTTP_201_CREATED)
def create_order(
    order_in: OrderCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return order_service.place_order(
        db=db,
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
