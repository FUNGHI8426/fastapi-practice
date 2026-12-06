from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.repositories import user_repo
from app.schemas import UserCreate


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
    return {
        "access_token": access_token,
        "token_type": "bearer",
    }
