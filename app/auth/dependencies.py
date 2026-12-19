from collections.abc import Callable
from typing import Annotated

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth import repository, security
from app.db import DbDep
from app.users.models import Role, User

bearer = HTTPBearer(auto_error=False)
CHALLENGE = {"WWW-Authenticate": "Bearer"}


def get_current_user(
    db: DbDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    if credentials is None:
        raise HTTPException(401, "Authentication token required", headers=CHALLENGE)

    try:
        user_id = security.decode_access_token(credentials.credentials)
    except jwt.InvalidTokenError:
        raise HTTPException(
            401, "Invalid or expired token", headers=CHALLENGE
        ) from None

    user = repository.get_by_id(db, user_id)

    if user is None:
        raise HTTPException(401, "Invalid or expired token", headers=CHALLENGE)

    return user


CurrentUserDep = Annotated[User, Depends(get_current_user)]


def require_role(*roles: Role) -> Callable[[User], User]:
    def check_role(user: CurrentUserDep) -> User:
        if user.role not in roles:
            raise HTTPException(403, "User does not have enough permissions")

        return user

    return check_role


require_admin = require_role(Role.ADMIN)
require_customer = require_role(Role.CUSTOMER)
