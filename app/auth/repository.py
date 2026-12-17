from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.users.models import Role, User

UNIQUE_VIOLATION = "23505"


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalars(select(User).where(User.email == email)).one_or_none()


def get_by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def create_user(db: Session, email: str, hashed_pass: str, role: Role) -> User:
    user = User(email=email, hashed_pass=hashed_pass, role=role)
    db.add(user)

    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if e.orig is not None and getattr(e.orig, "sqlstate", None) == UNIQUE_VIOLATION:
            raise HTTPException(409, "Email already registered") from e
        raise

    return user
