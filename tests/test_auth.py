import base64
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor

import jwt
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.users.models import Role, User

PASSWORD = "Secreta123!"


def decode_part(token, index):
    part = token.split(".")[index]
    return json.loads(base64.urlsafe_b64decode(part + "=" * (-len(part) % 4)))


def register(client, email, password=PASSWORD, **extra):
    return client.post("/auth/register", json={"email": email, "password": password, **extra})


def login(client, email, password=PASSWORD):
    return client.post("/auth/login", json={"email": email, "password": password})


def sign(payload, secret=None):
    return jwt.encode(payload, secret or os.environ["JWT_SECRET"], algorithm="HS256")


# --- POST /auth/register ---------------------------------------------------

def test_register_returns_201_with_exactly_id_email_and_role(client):
    res = register(client, "ana@mail.com")

    assert res.status_code == 201
    body = res.json()
    assert body == {"id": body["id"], "email": "ana@mail.com", "role": "customer"}
    assert isinstance(body["id"], int)


def test_register_stores_an_argon2id_hash_never_the_password(client, db):
    register(client, "ana@mail.com")

    stored = db.query(User).filter_by(email="ana@mail.com").one()
    assert stored.hashed_pass.startswith("$argon2id$")
    assert PASSWORD not in stored.hashed_pass


def test_register_stores_the_email_trimmed_and_in_lower_case(client):
    res = register(client, "  Bruno@Mail.COM ")

    assert res.status_code == 201
    assert res.json()["email"] == "bruno@mail.com"


def test_register_returns_409_for_the_same_email_ignoring_case_and_spaces(client):
    assert register(client, "dup@mail.com").status_code == 201

    res = register(client, "  DUP@Mail.com ")

    assert res.status_code == 409
    assert res.json() == {"message": "Email already registered"}


def test_register_ignores_a_role_sent_in_the_body(client):
    res = register(client, "hacker@mail.com", role="admin")

    assert res.status_code == 201
    assert res.json()["role"] == "customer"


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({}, ["email", "password"]),
        ({"email": "nope", "password": PASSWORD}, ["email"]),
        ({"email": "   ", "password": PASSWORD}, ["email"]),
        ({"email": 123, "password": PASSWORD}, ["email"]),
    ],
)
def test_register_returns_400_with_one_entry_per_invalid_field(client, body, fields):
    res = client.post("/auth/register", json=body)

    assert res.status_code == 400
    assert [e["field"] for e in res.json()] == fields


def test_register_lists_every_broken_password_rule_in_one_message(client):
    res = register(client, "weak@mail.com", password="abc")

    assert res.status_code == 400
    [error] = res.json()
    assert error["field"] == "password"
    for rule in ["at least 8 characters", "uppercase", "number", "special character"]:
        assert rule in error["message"]
    assert "lowercase" not in error["message"]  # "abc" sí tiene minúsculas


@pytest.mark.parametrize(
    ("password", "rule"),
    [
        ("Secre1!", "at least 8 characters"),
        ("secreta123!", "uppercase"),
        ("SECRETA123!", "lowercase"),
        ("Secretaaa!", "number"),
        ("Secreta1234", "special character"),
    ],
)
def test_register_rejects_a_password_missing_one_rule(client, password, rule):
    res = register(client, "weak@mail.com", password=password)

    assert res.status_code == 400
    [error] = res.json()
    assert error["field"] == "password"
    assert rule in error["message"]


def test_only_one_of_two_simultaneous_registrations_with_the_same_email_succeeds(db):
    def attempt(_):
        with TestClient(app) as client:
            return register(client, "race@mail.com").status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        statuses = sorted(pool.map(attempt, range(2)))

    assert statuses == [201, 409]


def test_register_returns_415_when_the_body_is_not_json(client):
    res = client.post("/auth/register", content=b"", headers={"Content-Type": "text/plain"})

    assert res.status_code == 415
    assert res.json() == {"message": '"Content-Type" must be "application/json"'}


# --- POST /auth/login ------------------------------------------------------

@pytest.fixture
def user(client, db):
    assert register(client, "login@mail.com").status_code == 201
    return db.query(User).filter_by(email="login@mail.com").one()


def test_login_returns_200_with_only_a_token(client, user):
    res = login(client, "login@mail.com")

    assert res.status_code == 200
    assert set(res.json()) == {"token"}


def test_login_token_is_hs256_with_only_sub_iat_exp_valid_for_15_minutes(client, user):
    token = login(client, "login@mail.com").json()["token"]

    assert decode_part(token, 0)["alg"] == "HS256"
    payload = jwt.decode(token, os.environ["JWT_SECRET"], algorithms=["HS256"])
    assert set(payload) == {"sub", "iat", "exp"}
    assert payload["exp"] - payload["iat"] == 15 * 60
    assert payload["sub"] == str(user.id)  # RFC 7519: sub es un string


def test_login_returns_401_when_the_password_is_wrong(client, user):
    res = login(client, "login@mail.com", password="wrongPass1!")

    assert res.status_code == 401
    assert res.json() == {"message": "Invalid credentials"}


def test_login_returns_the_same_401_when_the_email_does_not_exist(client, user):
    res = login(client, "nobody@mail.com")

    assert res.status_code == 401
    assert res.json() == {"message": "Invalid credentials"}


def test_login_verifies_a_dummy_hash_when_the_email_does_not_exist(client, user, monkeypatch):
    from app.auth import security

    calls = []
    real_verify = security.verify_password

    def spy(password_hash, password):
        calls.append(password_hash)
        return real_verify(password_hash, password)

    monkeypatch.setattr(security, "verify_password", spy)

    login(client, "nobody@mail.com")

    assert calls == [security.DUMMY_HASH]  # mismo costo que un email existente


def test_login_accepts_the_email_with_other_case_and_spaces(client, user):
    assert login(client, "  LOGIN@Mail.com ").status_code == 200


@pytest.mark.parametrize(
    ("body", "fields"),
    [
        ({"email": "login@mail.com", "password": ""}, ["password"]),
        ({"email": "nope", "password": PASSWORD}, ["email"]),
        ({}, ["email", "password"]),
    ],
)
def test_login_returns_400_for_an_invalid_body(client, body, fields):
    res = client.post("/auth/login", json=body)

    assert res.status_code == 400
    assert [e["field"] for e in res.json()] == fields


def test_login_returns_415_when_the_body_is_not_json(client):
    res = client.post("/auth/login", content=b"", headers={"Content-Type": "text/plain"})

    assert res.status_code == 415
    assert res.json() == {"message": '"Content-Type" must be "application/json"'}


# --- get_current_user (sobre POST /products) -------------------------------

def post_product(client, headers=None, **kwargs):
    kwargs.setdefault("json", {"name": "Sin token", "price": 1})
    return client.post("/products", headers=headers or {}, **kwargs)


@pytest.mark.parametrize("header", [None, "Basic abc", "Bearer", "Bearer "])
def test_returns_401_token_required_without_a_bearer_token(client, header):
    res = post_product(client, {"Authorization": header} if header else {})

    assert res.status_code == 401
    assert res.json() == {"message": "Authentication token required"}
    assert res.headers["WWW-Authenticate"] == "Bearer"


def test_accepts_the_bearer_scheme_in_any_case(client, admin_headers):
    token = admin_headers["Authorization"].split(" ")[1]

    assert post_product(client, {"Authorization": f"bearer {token}"}).status_code == 201


def bad_tokens(user_id):
    """Tokens que solo fallan por el token: el usuario `user_id` existe."""
    now = int(time.time())
    sub = str(user_id)
    return {
        "not-a-jwt": "not-a-jwt",
        "other-secret": sign({"sub": sub, "iat": now, "exp": now + 60}, secret="another-secret-also-32-bytes-long!!"),
        "expired": sign({"sub": sub, "iat": now - 120, "exp": now - 60}),
        "no-exp": sign({"sub": sub, "iat": now}),
        "no-sub": sign({"iat": now, "exp": now + 60}),
        "alg-none": jwt.encode({"sub": sub, "iat": now, "exp": now + 60}, key=None, algorithm="none"),
    }


@pytest.mark.parametrize("case", list(bad_tokens(1)))
def test_returns_401_invalid_token(client, db, admin_headers, case):
    admin = db.query(User).filter_by(email="admin@mail.com").one()
    token = bad_tokens(admin.id)[case]

    res = post_product(client, {"Authorization": f"Bearer {token}"})

    assert res.status_code == 401
    assert res.json() == {"message": "Invalid or expired token"}


def test_returns_401_for_a_valid_token_whose_user_no_longer_exists(client, db, admin_headers):
    db.query(User).delete()
    db.commit()

    res = post_product(client, admin_headers)

    assert res.status_code == 401
    assert res.json() == {"message": "Invalid or expired token"}


def test_checks_the_token_before_the_body(client):
    res = post_product(client, json={"name": "", "price": -1})

    assert res.status_code == 401


def test_checks_the_content_type_before_the_token(client):
    res = post_product(client, json=None, content=b"taza", headers={"Content-Type": "text/plain"})

    assert res.status_code == 415


def test_get_products_stays_public(client):
    assert client.get("/products").status_code == 200


# --- require_role (sobre POST /products) -----------------------------------

def test_returns_403_for_a_customer_and_does_not_create_the_product(client, customer_headers):
    res = post_product(client, customer_headers, json={"name": "Customer product", "price": 1})

    assert res.status_code == 403
    assert res.json() == {"message": "User does not have enough permissions"}
    assert client.get("/products").json() == []


def test_checks_the_role_before_the_body(client, customer_headers):
    res = post_product(client, customer_headers, json={"name": "", "price": -1})

    assert res.status_code == 403


def test_an_admin_can_create_a_product(client, admin_headers):
    assert post_product(client, admin_headers).status_code == 201


def test_a_registered_user_is_a_customer_end_to_end(client):
    register(client, "ana@mail.com")
    token = login(client, "ana@mail.com").json()["token"]

    res = post_product(client, {"Authorization": f"Bearer {token}"})

    assert res.status_code == 403
