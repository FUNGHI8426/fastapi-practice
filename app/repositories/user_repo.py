from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import User, UserRole


def get_by_username(db: Session, username: str) -> User | None:
    stmt = select(User).where(User.username == username)
    return db.scalars(stmt).first()


def get_by_id(db: Session, user_id: int) -> User | None:
    stmt = select(User).where(User.id == user_id)
    return db.scalars(stmt).first()


def create_user(db: Session, username: str, hashed_password: str) -> User:
    new_user = User(
        username=username,
        hashed_password=hashed_password,
        role=UserRole.user,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)
    return new_user
