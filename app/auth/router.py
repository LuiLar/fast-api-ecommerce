from fastapi import APIRouter, Depends

from app.auth import service
from app.auth.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from app.db import DbDep
from app.dependencies import require_json
from app.users.models import User

router = APIRouter(prefix="/auth", tags=["auth"], dependencies=[Depends(require_json)])


@router.post("/register", status_code=201, response_model=UserOut)
def register(db: DbDep, data: RegisterIn) -> User:
    return service.register(db, data)


@router.post("/login")
def login(db: DbDep, data: LoginIn) -> TokenOut:
    return TokenOut(token=service.login(db, data))
