from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.auth.security import create_access_token
from app.main import app
from app.orders.models import Order, OrderItem, OrderStatus
from app.products.models import Product
from app.users.models import Role, User


@pytest.fixture
def products(db):
    """Taza 10.99 (stock 5), Chicle 0.10 (stock 10), Ultima 20.00 (stock 1)."""
    rows = [
        Product(name="Taza", price=Decimal("10.99"), stock=5),
        Product(name="Chicle", price=Decimal("0.10"), stock=10),
        Product(name="Ultima", price=Decimal("20.00"), stock=1),
    ]
    db.add_all(rows)
    db.commit()
    return {p.name: p.id for p in rows}


@pytest.fixture
def customer_id(db, customer_headers):
    return db.query(User).filter_by(email="customer@mail.com").one().id


@pytest.fixture
def other_id(db):
    user = User(email="other@mail.com", hashed_pass="not-a-real-hash", role=Role.CUSTOMER)
    db.add(user)
    db.commit()
    return user.id


def stock_of(db, product_id):
    db.expire_all()  # leer lo que dejó la app, no la copia en memoria de esta sesión
    return db.get(Product, product_id).stock


def order_count(db):
    return db.query(Order).count()


def seed_order(db, user_id, created_at, items, status=OrderStatus.PENDING):
    """Una orden directo en la base: control total de fecha, precios y estado.
    items: [(product_id, quantity, "unit_price")]."""
    order = Order(
        user_id=user_id,
        status=status,
        created_at=datetime.fromisoformat(created_at).replace(tzinfo=UTC),
        total=sum((Decimal(price) * qty for _, qty, price in items), Decimal(0)),
        items=[OrderItem(product_id=pid, quantity=qty, unit_price=Decimal(price)) for pid, qty, price in items],
    )
    db.add(order)
    db.commit()
    return order.id


def post_order(client, headers, items):
    return client.post("/orders", json={"items": items}, headers=headers)


# --- POST /orders: acceso -------------------------------------------------

def test_create_returns_401_without_a_token(client, products):
    res = client.post("/orders", json={"items": [{"productId": products["Taza"], "quantity": 1}]})

    assert res.status_code == 401


def test_create_returns_403_for_an_admin(client, products, admin_headers):
    res = post_order(client, admin_headers, [{"productId": products["Taza"], "quantity": 1}])

    assert res.status_code == 403
    assert res.json() == {"message": "User does not have enough permissions"}


def test_create_returns_415_when_the_body_is_not_json(client, customer_headers):
    res = client.post("/orders", content=b"x", headers={**customer_headers, "Content-Type": "text/plain"})

    assert res.status_code == 415


def test_create_checks_the_content_type_before_the_token(client):
    res = client.post("/orders", content=b"x", headers={"Content-Type": "text/plain"})

    assert res.status_code == 415


# --- POST /orders: el caso feliz --------------------------------------------

def test_create_returns_201_with_prices_from_the_db_exact_total_and_names(client, products, customer_headers):
    res = post_order(
        client,
        customer_headers,
        [
            {"productId": products["Taza"], "quantity": 3, "unitPrice": 0.01},  # se ignora
            {"productId": products["Chicle"], "quantity": 3},
        ],
    )

    assert res.status_code == 201
    body = res.json()
    assert body == {
        "id": body["id"],
        "status": "pending",
        "total": 33.27,  # 3 × 10.99 + 3 × 0.10, sin error de float
        "createdAt": body["createdAt"],
        "items": [
            {"productId": products["Taza"], "name": "Taza", "quantity": 3, "unitPrice": 10.99},
            {"productId": products["Chicle"], "name": "Chicle", "quantity": 3, "unitPrice": 0.1},
        ],
    }
    assert isinstance(body["id"], int)
    assert body["createdAt"].endswith("Z")


def test_create_returns_the_items_sorted_by_product_id(client, products, customer_headers):
    res = post_order(
        client,
        customer_headers,
        [{"productId": products["Ultima"], "quantity": 1}, {"productId": products["Taza"], "quantity": 1}],
    )

    assert [i["productId"] for i in res.json()["items"]] == [products["Taza"], products["Ultima"]]


def test_create_saves_the_order_to_the_logged_in_customer(client, db, products, customer_headers, customer_id):
    res = post_order(client, customer_headers, [{"productId": products["Taza"], "quantity": 1}])

    assert db.get(Order, res.json()["id"]).user_id == customer_id


def test_create_stores_the_price_paid_in_each_item(client, db, products, customer_headers):
    res = post_order(client, customer_headers, [{"productId": products["Taza"], "quantity": 2}])

    [item] = db.query(OrderItem).filter_by(order_id=res.json()["id"]).all()
    assert item.unit_price == Decimal("10.99")
    assert db.get(Order, res.json()["id"]).total == Decimal("21.98")


def test_create_decrements_the_stock_of_each_product(client, db, products, customer_headers):
    post_order(
        client,
        customer_headers,
        [{"productId": products["Taza"], "quantity": 2}, {"productId": products["Chicle"], "quantity": 4}],
    )

    assert stock_of(db, products["Taza"]) == 3
    assert stock_of(db, products["Chicle"]) == 6


def test_create_accepts_buying_the_whole_stock(client, db, products, customer_headers):
    res = post_order(client, customer_headers, [{"productId": products["Taza"], "quantity": 5}])

    assert res.status_code == 201
    assert stock_of(db, products["Taza"]) == 0


# --- POST /orders: validación ---------------------------------------------

@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({}, ["items"]),
        ({"items": []}, ["items"]),
        ({"items": [{"productId": 1, "quantity": 0}]}, ["items.0.quantity"]),
        ({"items": [{"productId": 1, "quantity": 1.5}]}, ["items.0.quantity"]),
        ({"items": [{"productId": 1, "quantity": 101}]}, ["items.0.quantity"]),
        ({"items": [{"productId": 1, "quantity": True}]}, ["items.0.quantity"]),
        ({"items": [{"productId": 1, "quantity": "2"}]}, ["items.0.quantity"]),
        ({"items": [{"productId": 0, "quantity": 1}]}, ["items.0.productId"]),
        ({"items": [{"productId": 2147483648, "quantity": 1}]}, ["items.0.productId"]),
        ({"items": [{"quantity": 1}]}, ["items.0.productId"]),
        ({"items": [{"productId": 1, "quantity": 1}, {"productId": 1, "quantity": 2}]}, ["items"]),
        ({"items": "Taza"}, ["items"]),
    ],
)
def test_create_returns_400_with_the_field_path(client, db, products, customer_headers, body, fields):
    res = client.post("/orders", json=body, headers=customer_headers)

    assert res.status_code == 400
    assert [e["field"] for e in res.json()] == fields
    assert order_count(db) == 0


def test_create_with_repeated_products_returns_the_same_message_as_express(client, products, customer_headers):
    items = [{"productId": products["Taza"], "quantity": 1}, {"productId": products["Taza"], "quantity": 2}]

    res = post_order(client, customer_headers, items)

    assert res.status_code == 400
    assert res.json() == [{"field": "items", "message": "Value error, Products must not repeat"}]


# --- POST /orders: todo o nada ------------------------------------------------

def test_create_returns_404_when_a_product_does_not_exist_and_changes_nothing(client, db, products, customer_headers):
    res = post_order(
        client,
        customer_headers,
        [{"productId": products["Taza"], "quantity": 1}, {"productId": products["Ultima"] + 1000, "quantity": 1}],
    )

    assert res.status_code == 404
    assert res.json() == {"message": "All or some products not found"}
    assert stock_of(db, products["Taza"]) == 5
    assert order_count(db) == 0


def test_create_returns_409_when_the_stock_is_not_enough_and_rolls_back(client, db, products, customer_headers):
    # Taza se descuenta primero (id menor) y después Ultima falla: el UPDATE de Taza se deshace.
    res = post_order(
        client,
        customer_headers,
        [{"productId": products["Taza"], "quantity": 2}, {"productId": products["Ultima"], "quantity": 2}],
    )

    assert res.status_code == 409
    assert res.json() == {"message": "Out of stock"}
    assert stock_of(db, products["Taza"]) == 5
    assert stock_of(db, products["Ultima"]) == 1
    assert order_count(db) == 0


def test_a_failed_create_leaves_the_session_clean_for_the_caller(db, products, customer_id):
    """Si quien llama atrapa el error y sigue usando la sesión, no puede commitear
    por accidente el stock que se descontó antes de fallar."""
    from fastapi import HTTPException

    from app.orders import service
    from app.orders.schemas import OrderIn

    data = OrderIn.model_validate(
        {"items": [{"productId": products["Taza"], "quantity": 2}, {"productId": products["Ultima"], "quantity": 2}]}
    )
    with pytest.raises(HTTPException):
        service.create_order(db, customer_id, data)
    db.commit()  # lo que haría un caller descuidado

    assert stock_of(db, products["Taza"]) == 5


def test_create_returns_400_when_the_total_does_not_fit_numeric_10_2(client, db, customer_headers):
    product = Product(name="Caro", price=Decimal("99999999.99"), stock=2)
    db.add(product)
    db.commit()

    res = post_order(client, customer_headers, [{"productId": product.id, "quantity": 2}])

    assert res.status_code == 400
    assert set(res.json()) == {"message"}
    assert stock_of(db, product.id) == 2
    assert order_count(db) == 0


def test_two_simultaneous_orders_for_the_last_unit_one_wins(db, products, customer_headers):
    body = {"items": [{"productId": products["Ultima"], "quantity": 1}]}

    def attempt(_):
        with TestClient(app) as client:
            return client.post("/orders", json=body, headers=customer_headers).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(attempt, range(2)))

    assert statuses == [201, 409]
    assert stock_of(db, products["Ultima"]) == 0
    assert order_count(db) == 1


# --- GET /orders --------------------------------------------------------------

def test_list_returns_401_without_a_token(client):
    assert client.get("/orders").status_code == 401


def test_list_returns_403_for_an_admin(client, admin_headers):
    assert client.get("/orders", headers=admin_headers).status_code == 403


def test_list_returns_an_empty_array_when_the_customer_has_no_orders(client, db, products, customer_headers, other_id):
    seed_order(db, other_id, "2026-01-01", [(products["Taza"], 1, "10.99")])

    res = client.get("/orders", headers=customer_headers)

    assert res.status_code == 200
    assert res.json() == []


def test_list_returns_only_my_orders_newest_first_with_items_and_names(
    client, db, products, customer_headers, customer_id, other_id
):
    older = seed_order(db, customer_id, "2026-01-01", [(products["Taza"], 2, "10.99")])
    seed_order(db, other_id, "2026-01-02", [(products["Chicle"], 1, "0.10")])
    newer = seed_order(
        db, customer_id, "2026-01-03", [(products["Ultima"], 1, "20.00"), (products["Chicle"], 3, "0.10")]
    )

    res = client.get("/orders", headers=customer_headers)

    assert res.status_code == 200
    assert res.json() == [
        {
            "id": newer,
            "status": "pending",
            "total": 20.3,
            "createdAt": "2026-01-03T00:00:00Z",
            "items": [
                {"productId": products["Chicle"], "name": "Chicle", "quantity": 3, "unitPrice": 0.1},
                {"productId": products["Ultima"], "name": "Ultima", "quantity": 1, "unitPrice": 20},
            ],
        },
        {
            "id": older,
            "status": "pending",
            "total": 21.98,
            "createdAt": "2026-01-01T00:00:00Z",
            "items": [{"productId": products["Taza"], "name": "Taza", "quantity": 2, "unitPrice": 10.99}],
        },
    ]


def test_list_breaks_ties_on_created_at_by_newest_id(client, db, products, customer_headers, customer_id):
    first = seed_order(db, customer_id, "2026-01-01", [(products["Taza"], 1, "10.99")])
    second = seed_order(db, customer_id, "2026-01-01", [(products["Chicle"], 1, "0.10")])

    res = client.get("/orders", headers=customer_headers)

    assert [o["id"] for o in res.json()] == [second, first]


def test_list_keeps_the_price_paid_after_the_product_price_changes(client, db, products, customer_headers):
    post_order(client, customer_headers, [{"productId": products["Taza"], "quantity": 1}])
    db.get(Product, products["Taza"]).price = Decimal("99.99")
    db.commit()

    res = client.get("/orders", headers=customer_headers)

    assert res.json()[0]["total"] == 10.99
    assert res.json()[0]["items"][0]["unitPrice"] == 10.99


def test_list_runs_a_fixed_number_of_queries(client, db, products, customer_headers, customer_id):
    """Sin N+1: con 1 orden o con 5, la cantidad de queries es la misma."""
    from sqlalchemy import event

    from app.db import engine

    def count_queries():
        statements = []

        def track(*args):
            statements.append(args[2])

        event.listen(engine, "before_cursor_execute", track)
        try:
            client.get("/orders", headers=customer_headers)
        finally:
            event.remove(engine, "before_cursor_execute", track)
        return len(statements)

    seed_order(db, customer_id, "2026-01-01", [(products["Taza"], 1, "10.99")])
    with_one = count_queries()
    for day in range(2, 6):
        seed_order(db, customer_id, f"2026-01-0{day}", [(products["Chicle"], 1, "0.10"), (products["Ultima"], 1, "20.00")])
    with_five = count_queries()

    assert with_five == with_one


# --- GET /orders/stats ----------------------------------------------------------

def test_stats_returns_401_without_a_token(client):
    assert client.get("/orders/stats").status_code == 401


def test_stats_returns_403_for_a_customer(client, customer_headers):
    assert client.get("/orders/stats", headers=customer_headers).status_code == 403


def test_stats_lists_every_product_with_0_when_nothing_was_sold(client, products, admin_headers):
    res = client.get("/orders/stats", headers=admin_headers)

    assert res.status_code == 200
    assert res.json() == [
        {"productId": products["Taza"], "name": "Taza", "unitsSold": 0, "revenue": 0},
        {"productId": products["Chicle"], "name": "Chicle", "unitsSold": 0, "revenue": 0},
        {"productId": products["Ultima"], "name": "Ultima", "unitsSold": 0, "revenue": 0},
    ]


def test_stats_sum_across_users_ignore_cancelled_and_sort_by_revenue(
    client, db, products, admin_headers, customer_id, other_id
):
    seed_order(db, customer_id, "2026-01-01", [(products["Taza"], 2, "10.99"), (products["Chicle"], 3, "0.10")])
    seed_order(db, other_id, "2026-01-02", [(products["Taza"], 1, "10.99")], OrderStatus.PAID)
    # Cancelada: no cuenta. Ultima solo se vendió acá, así que aparece con 0.
    seed_order(
        db,
        customer_id,
        "2026-01-03",
        [(products["Chicle"], 5, "0.10"), (products["Ultima"], 1, "20.00")],
        OrderStatus.CANCELLED,
    )

    res = client.get("/orders/stats", headers=admin_headers)

    assert res.json() == [
        {"productId": products["Taza"], "name": "Taza", "unitsSold": 3, "revenue": 32.97},
        {"productId": products["Chicle"], "name": "Chicle", "unitsSold": 3, "revenue": 0.3},
        {"productId": products["Ultima"], "name": "Ultima", "unitsSold": 0, "revenue": 0},
    ]


def test_stats_use_the_price_paid_not_the_current_price(client, db, products, admin_headers, customer_id):
    seed_order(db, customer_id, "2026-01-01", [(products["Taza"], 1, "5.00")])

    res = client.get("/orders/stats", headers=admin_headers)

    assert res.json()[0] == {"productId": products["Taza"], "name": "Taza", "unitsSold": 1, "revenue": 5}
