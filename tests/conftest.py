import os

import pytest

# Variables de test. Se setean antes de importar la app: las env vars del proceso
# ganan sobre cualquier .env que pydantic-settings encuentre en el cwd.
os.environ["JWT_SECRET"] = "test-secret"
os.environ["DATABASE_URL"] = "postgresql://localhost/ecommerce_fastapi_test"
os.environ.pop("ADMIN_EMAIL", None)
os.environ.pop("ADMIN_PASSWORD_HASH", None)
os.environ.pop("PORT", None)

# Los tests nunca leen .env, tampoco get_settings(): se apaga antes de importar app.db.
from app.config import Settings  # noqa: E402

Settings.model_config["env_file"] = None


@pytest.fixture(scope="session")
def migrated_db():
    """Lleva la base de test a base y de vuelta a head: prueba downgrade y upgrade."""
    from alembic import command
    from alembic.config import Config

    cfg = Config("alembic.ini")
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture
def db(migrated_db):
    """Una sesión contra la base de test; las tablas quedan vacías después de cada test."""
    from sqlalchemy import text

    from app.db import SessionLocal

    with SessionLocal() as session:
        yield session
        session.rollback()
        session.execute(
            text("TRUNCATE users, products, orders, order_items RESTART IDENTITY CASCADE")
        )
        session.commit()


@pytest.fixture
def client(db):
    """La app real contra la base de test. Depende de `db`: las tablas se vacían al final."""
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)
