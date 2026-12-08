from fastapi import FastAPI

from app.errors import register_error_handlers
from app.health.router import router as health_router
from app.products.router import router as products_router

app = FastAPI()

register_error_handlers(app)

app.include_router(health_router)
app.include_router(products_router)
