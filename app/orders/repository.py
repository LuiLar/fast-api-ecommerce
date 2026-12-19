from collections.abc import Sequence
from decimal import Decimal
from typing import Any, cast

from sqlalchemy import CursorResult, Row, func, select, update
from sqlalchemy.orm import Session, selectinload

from app.orders.models import Order, OrderItem, OrderStatus
from app.products.models import Product


def get_products(db: Session, product_ids: list[int]) -> dict[int, Product]:
    products = db.scalars(select(Product).where(Product.id.in_(product_ids)))
    return {product.id: product for product in products}


def decrement_stock(db: Session, product_id: int, quantity: int) -> bool:
    result = cast(
        "CursorResult[Any]",
        db.execute(
            update(Product)
            .where(Product.id == product_id, Product.stock >= quantity)
            .values(stock=Product.stock - quantity)
        ),
    )

    return result.rowcount == 1


def list_orders(db: Session, user_id: int) -> Sequence[Order]:
    stmt = (
        select(Order)
        .where(Order.user_id == user_id)
        .order_by(Order.created_at.desc(), Order.id.desc())
        .options(selectinload(Order.items).selectinload(OrderItem.product))
    )

    return db.scalars(stmt).all()


def product_stats(db: Session) -> Sequence[Row[int, str, int, Decimal]]:
    sold = (
        select(OrderItem.product_id, OrderItem.quantity, OrderItem.unit_price)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.status != OrderStatus.CANCELLED)
        .subquery()
    )

    revenue = func.coalesce(func.sum(sold.c.quantity * sold.c.unit_price), 0)

    stmt = (
        select(
            Product.id.label("product_id"),
            Product.name,
            func.coalesce(func.sum(sold.c.quantity), 0).label("units_sold"),
            revenue.label("revenue"),
        )
        .outerjoin(sold, sold.c.product_id == Product.id)
        .group_by(Product.id)
        .order_by(revenue.desc(), Product.id)
    )

    return db.execute(stmt).all()
