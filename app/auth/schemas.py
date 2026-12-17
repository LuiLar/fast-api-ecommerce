import re
from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

from app.schemas import CamelModel, Email
from app.users.models import Role

PASSWORD_RULES = [
    (r".{8,}", "Password must be at least 8 characters long"),
    (r"[A-Z]", "Password must contain at least one uppercase letter"),
    (r"[a-z]", "Password must contain at least one lowercase letter"),
    (r"[0-9]", "Password must contain at least one number"),
    (r"[!@#$%^&*()_+]", "Password must contain at least one special character"),
]


def _check_password(value: str) -> str:
    problems = [
        message
        for pattern, message in PASSWORD_RULES
        if re.search(pattern, value) is None
    ]
    if problems:
        raise ValueError("; ".join(problems))
    return value


class RegisterIn(BaseModel):
    email: Email
    password: Annotated[str, AfterValidator(_check_password)]


class LoginIn(BaseModel):
    email: Email
    password: Annotated[str, Field(min_length=1)]


class UserOut(CamelModel):
    id: int
    email: str
    role: Role


class TokenOut(BaseModel):
    token: str
