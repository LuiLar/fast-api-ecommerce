import re
from decimal import ROUND_FLOOR, Decimal, InvalidOperation
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

from app.db import DbDep
from app.dependencies import require_json
from app.products import service
from app.products.models import Product
from app.products.schemas import MAX_PRICE, ProductIn, ProductOut
from app.auth.dependencies import require_admin

router = APIRouter(prefix="/products", tags=["products"])

MAX_INT = 2147483647


def parse_max_price(
    max_price: Annotated[str | None, Query(alias="maxPrice")] = None,
) -> Decimal | None:
    if max_price is None or max_price == "":
        return None

    try:
        value = Decimal(max_price)
    except InvalidOperation:
        raise HTTPException(400, "maxPrice has to be a number") from None
    if not value.is_finite():
        raise HTTPException(400, "maxPrice has to be a number")

    value = min(max(value, Decimal(0)), MAX_PRICE)
    return value.quantize(Decimal("0.01"), rounding=ROUND_FLOOR)


def parse_product_id(product_id: str) -> int:
    if re.fullmatch(r"[0-9]+", product_id) is None:
        raise HTTPException(400, "Invalid ID")
    value = int(product_id)
    if not 1 <= value <= MAX_INT:
        raise HTTPException(400, "Invalid ID")
    return value


MaxPriceDep = Annotated[Decimal | None, Depends(parse_max_price)]
ProductIdDep = Annotated[int, Depends(parse_product_id)]


@router.get("", response_model=list[ProductOut])
def list_products(db: DbDep, max_price: MaxPriceDep):
    return service.list_products(db, max_price)


@router.get("/{product_id}", response_model=ProductOut)
def get_product(db: DbDep, product_id: ProductIdDep) -> Product:
    return service.get_product(db, product_id)


@router.post(
    "",
    status_code=201,
    response_model=ProductOut,
    dependencies=[Depends(require_json), Depends(require_admin)],
)
def create_product(db: DbDep, data: ProductIn) -> Product:
    return service.create_product(db, data)
