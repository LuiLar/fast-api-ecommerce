import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.auth.security import hash_password
from app.auth.service import create_admin
from app.config import Settings, get_settings
from app.main import app
from app.users.models import Role, User

PASSWORD = "Admin123!"


@pytest.fixture(scope="module")
def admin_hash():
    return hash_password(PASSWORD)


def count(db, email):
    return db.query(User).filter_by(email=email).count()


def test_creates_an_admin_who_can_log_in(client, db, admin_hash):
    create_admin(db, "boss@mail.com", admin_hash)

    assert db.query(User).filter_by(email="boss@mail.com").one().role is Role.ADMIN
    res = client.post("/auth/login", json={"email": "boss@mail.com", "password": PASSWORD})
    assert res.status_code == 200


def test_is_idempotent(db, admin_hash):
    for _ in range(3):
        create_admin(db, "boss@mail.com", admin_hash)

    assert count(db, "boss@mail.com") == 1


def test_fails_when_the_email_belongs_to_a_customer_and_does_not_promote_them(client, db, admin_hash):
    client.post("/auth/register", json={"email": "taken@mail.com", "password": "Secreta123!"})

    with pytest.raises(RuntimeError, match="ADMIN_EMAIL belongs to a non-admin user"):
        create_admin(db, "taken@mail.com", admin_hash)

    db.expire_all()
    assert db.query(User).filter_by(email="taken@mail.com").one().role is Role.CUSTOMER


# --- ADMIN_EMAIL en Settings ---------------------------------------------

def test_settings_normalize_admin_email_like_register(monkeypatch, admin_hash):
    monkeypatch.setenv("ADMIN_EMAIL", "  Chief@Mail.COM ")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", admin_hash)

    assert Settings().admin_email == "chief@mail.com"


def test_settings_reject_an_invalid_admin_email(monkeypatch, admin_hash):
    monkeypatch.setenv("ADMIN_EMAIL", "not-an-email")
    monkeypatch.setenv("ADMIN_PASSWORD_HASH", admin_hash)

    with pytest.raises(ValidationError) as exc:
        Settings()
    assert "admin_email" in str(exc.value).lower()


# --- lifespan ------------------------------------------------------------

@pytest.fixture
def admin_env(monkeypatch, admin_hash):
    """ADMIN_* en el entorno y get_settings() sin caché, para que el lifespan los vea."""

    def set_admin(email):
        monkeypatch.setenv("ADMIN_EMAIL", email)
        monkeypatch.setenv("ADMIN_PASSWORD_HASH", admin_hash)
        get_settings.cache_clear()

    yield set_admin
    get_settings.cache_clear()


def test_startup_creates_the_admin_before_serving_requests(db, admin_env):
    admin_env("  Boss@Mail.com ")

    with TestClient(app) as client:  # el `with` corre el lifespan
        res = client.post("/auth/login", json={"email": "boss@mail.com", "password": PASSWORD})

    assert res.status_code == 200


def test_startup_twice_keeps_one_admin(db, admin_env):
    admin_env("boss@mail.com")

    with TestClient(app):
        pass
    with TestClient(app):
        pass

    assert count(db, "boss@mail.com") == 1


def test_startup_fails_when_the_admin_email_belongs_to_a_customer(client, db, admin_env):
    client.post("/auth/register", json={"email": "taken@mail.com", "password": "Secreta123!"})
    admin_env("taken@mail.com")

    with pytest.raises(RuntimeError, match="ADMIN_EMAIL belongs to a non-admin user"):
        with TestClient(app):
            pass


def test_startup_without_admin_vars_creates_nobody(db):
    with TestClient(app):
        pass

    assert db.query(User).count() == 0
