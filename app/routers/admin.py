from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.deps import RoleChecker
from app.database import get_db
from app.models import UserRole
from app.schemas import OrderResponse
from app.services import order_service

router = APIRouter(
    prefix="/admin",
    tags=["Admin"],
    dependencies=[Depends(RoleChecker([UserRole.admin]))],
)


@router.get("/orders", response_model=list[OrderResponse])
def list_all_orders(db: Session = Depends(get_db)):
    return order_service.get_all_orders(db)
