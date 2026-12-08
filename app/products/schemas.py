from datetime import datetime
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.schemas import CamelModel, Money

MAX_PRICE = Decimal("99999999.99")


class ProductIn(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    price: Annotated[Decimal, Field(gt=0, le=MAX_PRICE, decimal_places=2)]


class ProductOut(CamelModel):
    id: int
    name: str
    price: Money
    created_at: datetime
    updated_at: datetime
