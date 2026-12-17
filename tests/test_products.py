from datetime import datetime
from decimal import Decimal

import pytest

from app.products.models import Product

SEED = [
    {"name": "Remera", "price": 10.99},
    {"name": "Pantalon", "price": 10},
    {"name": "Gorra", "price": 6.5},
]
JSON = {"Content-Type": "application/json"}


@pytest.fixture
def client(client, admin_headers):
    """En este archivo el cliente es un admin: POST /products necesita token desde el paso 4.
    Los casos sin token o con otro rol están en test_auth.py."""
    client.headers.update(admin_headers)
    return client


@pytest.fixture
def seeded(db):
    """Los productos de SEED en la base, en ese orden. Devuelve sus ids."""
    products = [Product(name=p["name"], price=Decimal(str(p["price"]))) for p in SEED]
    db.add_all(products)
    db.commit()
    return [p.id for p in products]


def name_and_price(product):
    return {"name": product["name"], "price": product["price"]}


def assert_iso_datetime(value):
    assert isinstance(value, str)
    assert datetime.fromisoformat(value).tzinfo is not None


# --- GET /products ---------------------------------------------------------

def test_list_returns_products_ordered_by_id(client, seeded):
    res = client.get("/products")

    assert res.status_code == 200
    assert [name_and_price(p) for p in res.json()] == SEED


def test_list_returns_exactly_id_name_price_and_dates(client, seeded):
    first = client.get("/products").json()[0]

    assert set(first) == {"id", "name", "price", "createdAt", "updatedAt"}
    assert first["id"] == seeded[0]
    assert first["name"] == "Remera"
    assert first["price"] == 10.99  # number, no string
    assert_iso_datetime(first["createdAt"])
    assert_iso_datetime(first["updatedAt"])


def test_list_is_empty_without_products(client):
    res = client.get("/products")

    assert res.status_code == 200
    assert res.json() == []


@pytest.mark.parametrize(
    ("max_price", "expected"),
    [
        ("10", ["Pantalon", "Gorra"]),  # inclusivo
        ("10.99", ["Remera", "Pantalon", "Gorra"]),
        ("10.989", ["Pantalon", "Gorra"]),  # 10.99 > 10.989
        ("0", []),  # 0 es un filtro, no "sin filtro"
        ("-5", []),
        ("1e400", ["Remera", "Pantalon", "Gorra"]),  # gigante: no rompe Postgres
        ("", ["Remera", "Pantalon", "Gorra"]),  # vacío = sin filtro
    ],
)
def test_list_filters_by_max_price(client, seeded, max_price, expected):
    res = client.get("/products", params={"maxPrice": max_price})

    assert res.status_code == 200
    assert [p["name"] for p in res.json()] == expected


@pytest.mark.parametrize("max_price", ["abc", "NaN", "Infinity", "10,5"])
def test_list_rejects_a_max_price_that_is_not_a_number(client, max_price):
    res = client.get("/products", params={"maxPrice": max_price})

    assert res.status_code == 400
    assert res.json() == {"message": "maxPrice has to be a number"}


# --- GET /products/{id} ----------------------------------------------------

def test_get_returns_the_same_product_as_the_list(client, seeded):
    listed = client.get("/products").json()[0]

    res = client.get(f"/products/{seeded[0]}")

    assert res.status_code == 200
    assert res.json() == listed


def test_get_returns_404_when_the_product_does_not_exist(client, seeded):
    res = client.get(f"/products/{seeded[-1] + 1}")

    assert res.status_code == 404
    assert res.json() == {"message": "Product not found"}


def test_get_returns_404_for_the_max_int_id(client):
    assert client.get("/products/2147483647").status_code == 404


@pytest.mark.parametrize("product_id", ["abc", "1.5", "0", "-1", "2147483648", "99999999999", "1e2"])
def test_get_returns_400_for_an_invalid_id(client, product_id):
    res = client.get(f"/products/{product_id}")

    assert res.status_code == 400
    assert res.json() == {"message": "Invalid ID"}


# --- POST /products --------------------------------------------------------

def test_create_returns_201_with_the_product_and_it_can_be_fetched(client):
    res = client.post("/products", json={"name": "Taza", "price": 5})

    assert res.status_code == 201
    body = res.json()
    assert set(body) == {"id", "name", "price", "createdAt", "updatedAt"}
    assert isinstance(body["id"], int)
    assert body["name"] == "Taza"
    assert body["price"] == 5
    assert_iso_datetime(body["createdAt"])
    assert_iso_datetime(body["updatedAt"])
    assert client.get(f"/products/{body['id']}").json() == body


def test_create_trims_the_name(client):
    res = client.post("/products", json={"name": "  Vaso  ", "price": 3})

    assert res.status_code == 201
    assert res.json()["name"] == "Vaso"


def test_create_accepts_the_max_price_of_numeric_10_2(client):
    res = client.post("/products", json={"name": "Max price", "price": 99999999.99})

    assert res.status_code == 201
    assert res.json()["price"] == 99999999.99


def test_create_returns_400_with_one_field_and_message_per_problem(client):
    res = client.post("/products", json={"name": "", "price": -1})

    assert res.status_code == 400
    body = res.json()
    assert [e["field"] for e in body] == ["name", "price"]
    assert all(isinstance(e["message"], str) and e["message"] for e in body)
    assert all(set(e) == {"field", "message"} for e in body)


@pytest.mark.parametrize(
    "body",
    [
        {"name": "   ", "price": 1},  # solo espacios: vacío después del trim
        {"price": 1},  # falta name
        {"name": 123, "price": 1},  # name no es string
    ],
)
def test_create_rejects_an_invalid_name(client, body):
    res = client.post("/products", json=body)

    assert res.status_code == 400
    assert [e["field"] for e in res.json()] == ["name"]


@pytest.mark.parametrize(
    "price",
    [0, -1, 100000000, 1.001, None, True, "abc"],
)
def test_create_rejects_an_invalid_price(client, price):
    res = client.post("/products", json={"name": "X", "price": price})

    assert res.status_code == 400
    assert [e["field"] for e in res.json()] == ["price"]


def test_create_returns_400_when_the_body_is_not_valid_json(client):
    res = client.post("/products", content=b'{"name": "X",', headers=JSON)

    assert res.status_code == 400
    assert res.json() == {"message": "Invalid JSON body"}


def test_create_returns_400_when_the_body_is_not_an_object(client):
    res = client.post("/products", json=["Taza", 5])

    assert res.status_code == 400
    assert isinstance(res.json(), list)


@pytest.mark.parametrize(
    "headers",
    [{"Content-Type": "text/plain"}, {}],  # otro tipo, o sin Content-Type
)
def test_create_returns_415_when_the_body_is_not_json(client, headers):
    res = client.post("/products", content=b'{"name": "Taza", "price": 5}', headers=headers)

    assert res.status_code == 415
    assert res.json() == {"message": '"Content-Type" must be "application/json"'}


def test_create_accepts_json_with_a_charset(client):
    res = client.post(
        "/products",
        content=b'{"name": "Taza", "price": 5}',
        headers={"Content-Type": "application/json; charset=utf-8"},
    )

    assert res.status_code == 201


@pytest.mark.parametrize("second_name", ["Temp", "  Temp  "])
def test_create_returns_409_when_the_name_already_exists(client, second_name):
    assert client.post("/products", json={"name": "Temp", "price": 43.84}).status_code == 201

    res = client.post("/products", json={"name": second_name, "price": 1})

    assert res.status_code == 409
    assert res.json() == {"message": "Product already exists"}


def test_a_failed_create_does_not_leave_a_product(client, db):
    client.post("/products", json={"name": "", "price": 5})

    assert client.get("/products").json() == []


# --- Formato de error ----------------------------------------------------

def test_unknown_route_returns_404_with_only_a_message(client):
    res = client.get("/nope")

    assert res.status_code == 404
    assert set(res.json()) == {"message"}


def test_wrong_method_returns_405_with_only_a_message(client):
    res = client.delete("/products")

    assert res.status_code == 405
    assert set(res.json()) == {"message"}


def test_unexpected_error_returns_500_without_details(db, monkeypatch):
    from fastapi.testclient import TestClient

    from app.main import app
    from app.products import service

    def boom(*args, **kwargs):
        raise RuntimeError("secret detail: connection string")

    monkeypatch.setattr(service, "list_products", boom)
    client = TestClient(app, raise_server_exceptions=False)

    res = client.get("/products")

    assert res.status_code == 500
    assert res.json() == {"message": "Internal server error"}
