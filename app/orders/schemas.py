from datetime import datetime
from typing import Annotated

from pydantic import AfterValidator, Field

from app.orders.models import OrderStatus
from app.schemas import CamelModel, Money

MAX_INT = 2147483647  # Postgres max INTEGER


class OrderItemIn(CamelModel):
    product_id: Annotated[int, Field(strict=True, ge=1, le=MAX_INT)]
    quantity: Annotated[int, Field(strict=True, ge=1, le=100)]


def _no_repeated_products(items: list[OrderItemIn]) -> list[OrderItemIn]:
    if len({item.product_id for item in items}) != len(items):
        raise ValueError("Products must not repeat")

    return items


class OrderIn(CamelModel):
    items: Annotated[
        list[OrderItemIn], Field(min_length=1), AfterValidator(_no_repeated_products)
    ]


class OrderItemOut(CamelModel):
    product_id: int
    name: str
    quantity: int
    unit_price: Money


class OrderOut(CamelModel):
    id: int
    status: OrderStatus
    total: Money
    created_at: datetime
    items: list[OrderItemOut]


class ProductStatsOut(CamelModel):
    product_id: int
    name: str
    units_sold: int
    revenue: Money
