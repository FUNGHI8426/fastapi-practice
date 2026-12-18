from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import RefreshToken


def create_refresh_token(
    db: Session,
    user_id: int,
    token_hash: str,
    expires_at: datetime,
    commit: bool = True,
) -> RefreshToken:
    db_token = RefreshToken(
        user_id=user_id,
        token_hash=token_hash,
        expires_at=expires_at,
        is_revoked=False,
    )
    db.add(db_token)
    if commit:
        db.commit()
        db.refresh(db_token)
    else:
        db.flush()
    return db_token


def get_by_token_hash(db: Session, token_hash: str) -> RefreshToken | None:
    stmt = select(RefreshToken).where(RefreshToken.token_hash == token_hash)
    return db.scalars(stmt).first()


def revoke_token(
    db: Session,
    record: RefreshToken,
    commit: bool = True,
) -> RefreshToken:
    record.is_revoked = True
    if commit:
        db.commit()
        db.refresh(record)
    else:
        db.flush()
    return record
