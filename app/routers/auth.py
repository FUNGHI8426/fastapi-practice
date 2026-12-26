from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.core.deps import get_current_user
from app.core.rate_limit import login_rate_limiter
from app.database import get_db
from app.models import User
from app.schemas import (
    MessageResponse,
    RefreshRequest,
    Token,
    UserCreate,
    UserResponse,
)
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post("/register", response_model=UserResponse, status_code=201)
def register(user_req: UserCreate, db: Session = Depends(get_db)):
    return auth_service.register_user(db, user_req)


@router.post(
    "/login",
    response_model=Token,
    dependencies=[Depends(login_rate_limiter)],
)
def login(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    return auth_service.login_user(
        db=db,
        username=form_data.username,
        password=form_data.password,
    )


@router.post("/refresh", response_model=Token)
def refresh_token(
    refresh_req: RefreshRequest,
    db: Session = Depends(get_db),
):
    return auth_service.refresh_access_token(
        db=db,
        raw_refresh_token=refresh_req.refresh_token,
    )


@router.post("/logout", response_model=MessageResponse)
def logout(
    refresh_req: RefreshRequest,
    db: Session = Depends(get_db),
):
    return auth_service.logout_user(
        db=db,
        raw_refresh_token=refresh_req.refresh_token,
    )


@router.get("/me", response_model=UserResponse)
def read_user_me(current_user: User = Depends(get_current_user)):
    return current_user
