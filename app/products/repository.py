from collections.abc import Sequence
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.products.models import Product

UNIQUE_VIOLATION = "23505"


def list_products(db: Session, max_price: Decimal | None) -> Sequence[Product]:
    stmt = select(Product).order_by(Product.id)
    if max_price is not None:
        stmt = stmt.where(Product.price <= max_price)
    return db.scalars(stmt).all()


def get_product(db: Session, product_id: int) -> Product | None:
    return db.get(Product, product_id)


def create_product(db: Session, name: str, price: Decimal) -> Product:
    product = Product(name=name, price=price)
    db.add(product)
    try:
        db.commit()
    except IntegrityError as e:
        db.rollback()
        if e.orig is not None and getattr(e.orig, "sqlstate", None) == UNIQUE_VIOLATION:
            raise HTTPException(409, "Product already exists") from e
        raise
    return product
