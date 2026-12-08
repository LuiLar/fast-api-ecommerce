import pytest
from pydantic import ValidationError

from app.config import Settings

CONFIG_VARS = ["JWT_SECRET", "PORT", "ADMIN_EMAIL", "ADMIN_PASSWORD_HASH", "DATABASE_URL"]
GOOD_HASH = "$argon2id$v=19$m=65536,t=3,p=4$c2FsdHNhbHQ$aGFzaGhhc2hoYXNo"


@pytest.fixture
def env(monkeypatch):
    """Entorno limpio con las dos variables obligatorias."""
    for name in CONFIG_VARS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("JWT_SECRET", "s3cret")
    monkeypatch.setenv("DATABASE_URL", "postgresql://localhost/ecommerce_fastapi_test")
    return monkeypatch


def load(**overrides):
    # _env_file=None: el test nunca lee un .env del disco.
    return Settings(_env_file=None, **overrides)


# --- PORT ---------------------------------------------------------------

def test_port_defaults_to_3000(env):
    env.delenv("PORT", raising=False)
    assert load().port == 3000


def test_empty_port_defaults_to_3000(env):
    env.setenv("PORT", "")
    assert load().port == 3000


def test_port_is_read_from_env(env):
    env.setenv("PORT", "4000")
    assert load().port == 4000


# --- JWT_SECRET ---------------------------------------------------------

def test_jwt_secret_is_read(env):
    assert load().jwt_secret == "s3cret"


def test_missing_jwt_secret_fails_and_names_the_variable(env):
    env.delenv("JWT_SECRET")
    with pytest.raises(ValidationError) as exc:
        load()
    assert "jwt_secret" in str(exc.value).lower()


@pytest.mark.parametrize("value", ["", "   "])
def test_blank_jwt_secret_fails(env, value):
    env.setenv("JWT_SECRET", value)
    with pytest.raises(ValidationError):
        load()


# --- DATABASE_URL -------------------------------------------------------

def test_missing_database_url_fails_and_names_the_variable(env):
    env.delenv("DATABASE_URL")
    with pytest.raises(ValidationError) as exc:
        load()
    assert "database_url" in str(exc.value).lower()


def test_database_url_must_be_postgresql(env):
    env.setenv("DATABASE_URL", "mysql://localhost/ecommerce")
    with pytest.raises(ValidationError):
        load()


# --- ADMIN_EMAIL + ADMIN_PASSWORD_HASH ----------------------------------

def test_no_admin_config_is_valid(env):
    s = load()
    assert s.admin_email is None
    assert s.admin_password_hash is None


def test_empty_admin_vars_count_as_unset(env):
    env.setenv("ADMIN_EMAIL", "")
    env.setenv("ADMIN_PASSWORD_HASH", "")
    s = load()
    assert s.admin_email is None
    assert s.admin_password_hash is None


def test_admin_email_and_hash_together_are_valid(env):
    env.setenv("ADMIN_EMAIL", "admin@example.com")
    env.setenv("ADMIN_PASSWORD_HASH", GOOD_HASH)
    s = load()
    assert s.admin_email == "admin@example.com"
    assert s.admin_password_hash == GOOD_HASH


def test_admin_email_without_hash_fails_and_names_the_variable(env):
    env.setenv("ADMIN_EMAIL", "admin@example.com")
    with pytest.raises(ValidationError) as exc:
        load()
    assert "admin_password_hash" in str(exc.value).lower()


def test_admin_hash_without_email_fails_and_names_the_variable(env):
    env.setenv("ADMIN_PASSWORD_HASH", GOOD_HASH)
    with pytest.raises(ValidationError) as exc:
        load()
    assert "admin_email" in str(exc.value).lower()


def test_admin_hash_must_be_argon2id(env):
    env.setenv("ADMIN_EMAIL", "admin@example.com")
    env.setenv("ADMIN_PASSWORD_HASH", "$2b$12$abcdefghijklmnopqrstuv")
    with pytest.raises(ValidationError):
        load()


# --- .env ---------------------------------------------------------------

def test_tests_ignore_dotenv_in_cwd(env, tmp_path, monkeypatch):
    (tmp_path / ".env").write_text("PORT=5555\n")
    monkeypatch.chdir(tmp_path)
    env.delenv("PORT", raising=False)
    assert Settings(_env_file=None).port == 3000


def test_get_settings_never_reads_dotenv_in_tests(env, tmp_path, monkeypatch):
    # conftest apaga env_file para toda la suite, también para get_settings().
    (tmp_path / ".env").write_text("PORT=5555\n")
    monkeypatch.chdir(tmp_path)
    assert Settings().port == 3000
