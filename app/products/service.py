from collections.abc import Sequence
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.products import repository
from app.products.models import Product
from app.products.schemas import ProductIn


def list_products(db: Session, max_price: Decimal | None) -> Sequence[Product]:
    return repository.list_products(db, max_price)


def get_product(db: Session, product_id: int) -> Product:
    product = repository.get_product(db, product_id)
    if product is None:
        raise HTTPException(404, "Product not found")
    return product


def create_product(db: Session, data: ProductIn) -> Product:
    return repository.create_product(db, data.name, data.price)
