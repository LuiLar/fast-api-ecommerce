from decimal import Decimal

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, IntegrityError

from app.db import engine, get_db
from app.orders.models import Order, OrderItem, OrderStatus
from app.products.models import Product
from app.users.models import Role, User

UNIQUE_VIOLATION = "23505"
FOREIGN_KEY_VIOLATION = "23503"
CHECK_VIOLATION = "23514"
INVALID_TEXT = "22P02"


def sql(db, statement, **params):
    return db.execute(text(statement), params)


def seed_order(db):
    """Un usuario, un producto y una orden con un item. Devuelve (user_id, product_id, order_id)."""
    user_id = sql(db, "INSERT INTO users (email, hashed_pass) VALUES ('a@b.com', 'h') RETURNING id").scalar_one()
    product_id = sql(db, "INSERT INTO products (name, price, stock) VALUES ('Mouse', 10, 5) RETURNING id").scalar_one()
    order_id = sql(db, "INSERT INTO orders (user_id, total) VALUES (:u, 10) RETURNING id", u=user_id).scalar_one()
    sql(
        db,
        "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (:o, :p, 1, 10)",
        o=order_id,
        p=product_id,
    )
    return user_id, product_id, order_id


# --- Migraciones -----------------------------------------------------------

def test_models_match_migrations(migrated_db):
    from alembic import command
    from alembic.config import Config

    command.check(Config("alembic.ini"))  # lanza si los modelos cambiaron sin migración


def test_all_tables_exist(migrated_db):
    tables = set(inspect(engine).get_table_names())
    assert {"users", "products", "orders", "order_items", "alembic_version"} <= tables


def test_foreign_keys_are_indexed(migrated_db):
    inspector = inspect(engine)
    orders_indexes = [i["column_names"] for i in inspector.get_indexes("orders")]
    items_indexes = [i["column_names"] for i in inspector.get_indexes("order_items")]
    items_uniques = [u["column_names"] for u in inspector.get_unique_constraints("order_items")]

    assert ["user_id"] in orders_indexes
    assert ["product_id"] in items_indexes
    # order_id está cubierto por el UNIQUE (order_id, product_id): es la primera columna.
    assert ["order_id", "product_id"] in items_uniques


# --- Defaults ------------------------------------------------------------

def test_orm_defaults_and_types(db):
    user = User(email="a@b.com", hashed_pass="h")
    product = Product(name="Mouse", price=Decimal("10.50"))
    db.add_all([user, product])
    db.flush()
    order = Order(user_id=user.id, total=Decimal("10.50"))
    db.add(order)
    db.commit()
    db.refresh(user)
    db.refresh(product)
    db.refresh(order)

    assert user.role is Role.CUSTOMER
    assert product.stock == 0
    assert product.price == Decimal("10.50")
    assert isinstance(product.price, Decimal)
    assert order.status is OrderStatus.PENDING
    for row in (user, product, order):
        assert row.created_at is not None
        assert row.created_at.tzinfo is not None
        assert row.updated_at is not None


def test_updated_at_changes_on_orm_update(db):
    product = Product(name="Mouse", price=Decimal("10.00"))
    db.add(product)
    db.commit()
    before = product.updated_at

    product.stock = 3
    db.commit()
    db.refresh(product)

    assert product.updated_at > before


# --- CHECK ---------------------------------------------------------------

@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        ("INSERT INTO products (name, price) VALUES ('X', 0)", "products_price_positive"),
        ("INSERT INTO products (name, price) VALUES ('X', -1)", "products_price_positive"),
        ("INSERT INTO products (name, price, stock) VALUES ('X', 1, -1)", "products_stock_non_negative"),
    ],
)
def test_product_checks(db, statement, constraint):
    with pytest.raises(IntegrityError) as exc:
        sql(db, statement)
    assert exc.value.orig.sqlstate == CHECK_VIOLATION
    assert exc.value.orig.diag.constraint_name == constraint


def test_stock_zero_is_allowed(db):
    sql(db, "INSERT INTO products (name, price, stock) VALUES ('X', 1, 0)")


@pytest.mark.parametrize(
    ("statement", "constraint"),
    [
        ("UPDATE orders SET total = 0 WHERE id = :o", "orders_total_positive"),
        ("UPDATE order_items SET quantity = 0 WHERE order_id = :o", "order_items_quantity_positive"),
        ("UPDATE order_items SET unit_price = 0 WHERE order_id = :o", "order_items_unit_price_positive"),
    ],
)
def test_order_checks(db, statement, constraint):
    _, _, order_id = seed_order(db)
    with pytest.raises(IntegrityError) as exc:
        sql(db, statement, o=order_id)
    assert exc.value.orig.sqlstate == CHECK_VIOLATION
    assert exc.value.orig.diag.constraint_name == constraint


# --- UNIQUE --------------------------------------------------------------

@pytest.mark.parametrize(
    "statement",
    [
        "INSERT INTO users (email, hashed_pass) VALUES ('a@b.com', 'h')",
        "INSERT INTO products (name, price) VALUES ('Mouse', 1)",
    ],
)
def test_unique_columns(db, statement):
    seed_order(db)
    with pytest.raises(IntegrityError) as exc:
        sql(db, statement)
    assert exc.value.orig.sqlstate == UNIQUE_VIOLATION


def test_same_product_twice_in_an_order_is_rejected(db):
    _, product_id, order_id = seed_order(db)
    with pytest.raises(IntegrityError) as exc:
        sql(
            db,
            "INSERT INTO order_items (order_id, product_id, quantity, unit_price) VALUES (:o, :p, 1, 10)",
            o=order_id,
            p=product_id,
        )
    assert exc.value.orig.sqlstate == UNIQUE_VIOLATION


# --- Foreign keys --------------------------------------------------------

def test_order_requires_existing_user(db):
    with pytest.raises(IntegrityError) as exc:
        sql(db, "INSERT INTO orders (user_id, total) VALUES (999, 10)")
    assert exc.value.orig.sqlstate == FOREIGN_KEY_VIOLATION


def test_product_in_an_order_cannot_be_deleted(db):
    _, product_id, _ = seed_order(db)
    with pytest.raises(IntegrityError) as exc:
        sql(db, "DELETE FROM products WHERE id = :p", p=product_id)
    assert exc.value.orig.sqlstate == FOREIGN_KEY_VIOLATION


def test_user_with_orders_cannot_be_deleted(db):
    user_id, _, _ = seed_order(db)
    with pytest.raises(IntegrityError) as exc:
        sql(db, "DELETE FROM users WHERE id = :u", u=user_id)
    assert exc.value.orig.sqlstate == FOREIGN_KEY_VIOLATION


def test_deleting_an_order_deletes_its_items(db):
    _, _, order_id = seed_order(db)
    sql(db, "DELETE FROM orders WHERE id = :o", o=order_id)
    assert sql(db, "SELECT count(*) FROM order_items").scalar_one() == 0


# --- ENUM ----------------------------------------------------------------

def test_role_rejects_values_outside_the_enum(db):
    with pytest.raises(DBAPIError) as exc:
        sql(db, "INSERT INTO users (email, hashed_pass, role) VALUES ('a@b.com', 'h', 'costumer')")
    assert exc.value.orig.sqlstate == INVALID_TEXT


def test_enum_values_are_lowercase_strings():
    assert [r.value for r in Role] == ["admin", "customer"]
    assert [s.value for s in OrderStatus] == ["pending", "paid", "cancelled"]


# --- get_db --------------------------------------------------------------

def test_get_db_yields_a_working_session_and_closes_it(migrated_db):
    gen = get_db()
    session = next(gen)
    assert session.execute(text("SELECT 1")).scalar_one() == 1
    with pytest.raises(StopIteration):
        next(gen)  # termina el `with`: la sesión se cierra
