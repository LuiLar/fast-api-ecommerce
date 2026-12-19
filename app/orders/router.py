from typing import Annotated

from fastapi import APIRouter, Depends

from app.auth.dependencies import require_admin, require_customer
from app.db import DbDep
from app.dependencies import require_json
from app.orders import service
from app.orders.models import Order
from app.orders.schemas import OrderIn, OrderOut, ProductStatsOut
from app.users.models import User

router = APIRouter(prefix="/orders", tags=["orders"])

CustomerDep = Annotated[User, Depends(require_customer)]


@router.post(
    "", status_code=201, response_model=OrderOut, dependencies=[Depends(require_json)]
)
def create_order(db: DbDep, customer: CustomerDep, data: OrderIn) -> Order:
    return service.create_order(db, customer.id, data)


@router.get("", response_model=list[OrderOut])
def list_orders(db: DbDep, customer: CustomerDep):
    return service.list_orders(db, customer.id)


@router.get(
    "/stats",
    response_model=list[ProductStatsOut],
    dependencies=[Depends(require_admin)],
)
def product_stats(db: DbDep):
    return service.product_stats(db)
