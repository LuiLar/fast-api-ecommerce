from collections.abc import Sequence
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import Row
from sqlalchemy.orm import Session

from app.orders import repository
from app.orders.models import Order, OrderItem
from app.orders.schemas import OrderIn
from app.products.schemas import MAX_PRICE


def create_order(db: Session, user_id: int, data: OrderIn) -> Order:
    items = sorted(data.items, key=lambda item: item.product_id)

    try:
        products = repository.get_products(db, [item.product_id for item in items])

        if len(products) != len(items):
            raise HTTPException(404, "All or some products not found")

        total = Decimal(0)
        order_items = []

        for item in items:
            if not repository.decrement_stock(db, item.product_id, item.quantity):
                raise HTTPException(409, "Out of stock")

            product = products[item.product_id]
            total += product.price * item.quantity
            order_items.append(
                OrderItem(
                    product=product, quantity=item.quantity, unit_price=product.price
                )
            )

        if total > MAX_PRICE:
            raise HTTPException(400, f"Order total must not exceed {MAX_PRICE}")

        order = Order(user_id=user_id, total=total, items=order_items)
        db.add(order)
        db.commit()
    except Exception:
        db.rollback()
        raise

    return order


def list_orders(db: Session, user_id: int) -> Sequence[Order]:
    return repository.list_orders(db, user_id)


def product_stats(db: Session) -> Sequence[Row[int, str, int, Decimal]]:
    return repository.product_stats(db)
