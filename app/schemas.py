from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, PlainSerializer
from pydantic.alias_generators import to_camel

Money = Annotated[Decimal, PlainSerializer(float, return_type=float)]


class CamelModel(BaseModel):
    """JSON as camelCase (createdAt), Python attributes in snake_case (created_at)."""

    model_config = ConfigDict(
        alias_generator=to_camel, validate_by_name=True, from_attributes=True
    )
