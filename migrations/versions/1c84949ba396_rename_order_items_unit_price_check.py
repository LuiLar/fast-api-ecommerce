"""rename order_items unit_price check

Revision ID: 1c84949ba396
Revises: a749f1bf0240
Create Date: 2026-12-08 11:30:33.499194

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "1c84949ba396"
down_revision: Union[str, Sequence[str], None] = "a749f1bf0240"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "ALTER TABLE order_items RENAME CONSTRAINT "
        "orders_items_unit_price_positive TO order_items_unit_price_positive"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "ALTER TABLE order_items RENAME CONSTRAINT "
        "order_items_unit_price_positive TO orders_items_unit_price_positive"
    )
