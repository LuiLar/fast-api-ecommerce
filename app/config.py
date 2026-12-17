from functools import lru_cache
from typing import Self

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from app.schemas import Email


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_ignore_empty=True)

    jwt_secret: str
    database_url: str
    port: int = 3000
    admin_email: Email | None = None
    admin_password_hash: str | None = None

    @field_validator("jwt_secret")
    @classmethod
    def jwt_secret_not_blank(cls, value: str) -> str:
        if value.strip() == "":
            raise ValueError("JWT_SECRET must not be blank")
        return value

    @field_validator("database_url")
    @classmethod
    def database_url_is_postgresql(cls, value: str) -> str:
        if not value.startswith("postgresql://"):
            raise ValueError("DATABASE_URL must start with postgresql://")
        return value

    @model_validator(mode="after")
    def admin_pair(self) -> Self:
        if self.admin_email is not None and self.admin_password_hash is None:
            raise ValueError("ADMIN_PASSWORD_HASH is required when ADMIN_EMAIL is set")
        if self.admin_password_hash is not None and self.admin_email is None:
            raise ValueError("ADMIN_EMAIL is required when ADMIN_PASSWORD_HASH is set")
        if (
            self.admin_password_hash is not None
            and not self.admin_password_hash.startswith("$argon2id$")
        ):
            raise ValueError(
                "ADMIN_PASSWORD_HASH must be an argon2id hash ($argon2id$...)"
            )

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
