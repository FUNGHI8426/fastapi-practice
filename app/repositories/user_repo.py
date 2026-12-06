from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User


# 依 username 查詢使用者（找不到會回傳 None）
def get_by_username(db: Session, username: str) -> User | None:
    stmt = select(User).where(User.username == username)
    return db.scalars(stmt).first()


# 將雜湊後的帳號資料寫入 users 資料表
def create_user(db: Session, username: str, hashed_password: str) -> User:
    new_user = User(username=username, hashed_password=hashed_password)
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user
