from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.auth.router import router as auth_router
from app.auth.service import create_admin
from app.config import get_settings
from app.db import SessionLocal
from app.errors import register_error_handlers
from app.health.router import router as health_router
from app.orders.router import router as orders_router
from app.products.router import router as products_router


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    if settings.admin_email is not None and settings.admin_password_hash is not None:
        with SessionLocal() as db:
            create_admin(db, settings.admin_email, settings.admin_password_hash)

    yield


app = FastAPI(lifespan=lifespan)

register_error_handlers(app)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(products_router)
app.include_router(orders_router)
