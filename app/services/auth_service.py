from datetime import UTC, datetime, timedelta

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import (
    create_access_token,
    generate_refresh_token,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.repositories import refresh_token_repo, user_repo
from app.schemas import UserCreate


def _normalize_utc(dt: datetime) -> datetime:
    """SQLite 讀回的 datetime 可能遺失 tzinfo；統一補齊/轉換為 UTC aware"""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def register_user(db: Session, user_req: UserCreate):
    # 1. 檢查帳號是否已被註冊
    existing_user = user_repo.get_by_username(db, user_req.username)
    if existing_user:
        raise HTTPException(status_code=400, detail="帳號已被註冊")

    # 2. 將明文密碼轉成單向雜湊亂碼
    hashed_pw = hash_password(user_req.password)

    # 3. 寫入資料庫並回傳新建的 User 物件
    return user_repo.create_user(
        db=db,
        username=user_req.username,
        hashed_password=hashed_pw,
    )


def login_user(db: Session, username: str, password: str) -> dict:
    user = user_repo.get_by_username(db, username)

    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="帳號或密碼錯誤",
            headers={"WWW-Authenticate": "Bearer"},
        )

    access_token = create_access_token(data={"sub": user.username})
    raw_refresh_token, token_hash = generate_refresh_token()
    expires_at = datetime.now(UTC) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

    refresh_token_repo.create_refresh_token(
        db=db,
        user_id=user.id,
        token_hash=token_hash,
        expires_at=expires_at,
    )

    return {
        "access_token": access_token,
        "refresh_token": raw_refresh_token,
        "token_type": "bearer",
    }


def refresh_access_token(db: Session, raw_refresh_token: str) -> dict:
    token_hash = hash_refresh_token(raw_refresh_token)
    record = refresh_token_repo.get_by_token_hash(db, token_hash)
    now = datetime.now(UTC)

    invalid_exc = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="無效或已過期的 Refresh Token",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if record is None or record.is_revoked or _normalize_utc(record.expires_at) <= now:
        raise invalid_exc

    user = user_repo.get_by_id(db, record.user_id)
    if user is None:
        raise invalid_exc

    try:
        # 舊卡作廢與新卡寫入都在同一個 Transaction，避免只廢不發
        refresh_token_repo.revoke_token(db, record, commit=False)

        access_token = create_access_token(data={"sub": user.username})
        new_raw_refresh_token, new_token_hash = generate_refresh_token()
        expires_at = now + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)

        refresh_token_repo.create_refresh_token(
            db=db,
            user_id=user.id,
            token_hash=new_token_hash,
            expires_at=expires_at,
            commit=False,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise

    return {
        "access_token": access_token,
        "refresh_token": new_raw_refresh_token,
        "token_type": "bearer",
    }


def logout_user(db: Session, raw_refresh_token: str) -> dict:
    token_hash = hash_refresh_token(raw_refresh_token)
    record = refresh_token_repo.get_by_token_hash(db, token_hash)

    # 即使查無紀錄或已撤銷也平滑回傳成功，避免前端登出卡住
    if record is not None and not record.is_revoked:
        refresh_token_repo.revoke_token(db, record, commit=True)

    return {"message": "Logged out successfully"}
