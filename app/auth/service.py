from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.auth import repository, security
from app.auth.schemas import LoginIn, RegisterIn
from app.users.models import Role, User


def register(db: Session, data: RegisterIn) -> User:
    hashed_pass = security.hash_password(data.password)
    return repository.create_user(db, data.email, hashed_pass, Role.CUSTOMER)


def login(db: Session, data: LoginIn) -> str:
    user = repository.get_by_email(db, data.email)

    if user is None:
        security.verify_password(security.DUMMY_HASH, data.password)
        raise HTTPException(401, "Invalid credentials")
    if not security.verify_password(user.hashed_pass, data.password):
        raise HTTPException(401, "Invalid credentials")

    return security.create_access_token(user.id)


def create_admin(db: Session, email: str, password_hash: str) -> None:
    """Idempotent: do nothing if admin already exists. Fails if email has another role already."""
    existing = repository.get_by_email(db, email)

    if existing is not None:
        if existing.role is Role.ADMIN:
            return
        raise RuntimeError("ADMIN_EMAIL belongs to a non-admin user")

    repository.create_user(db, email, password_hash, Role.ADMIN)
