from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    environment: Literal["local", "test", "production"] = "local"
    go_adapter: Literal["fake", "http"] = "fake"
    database_url: SecretStr = SecretStr(
        "postgresql+psycopg://br_runtime:local-runtime@127.0.0.1:5433/br_python"
    )
    migration_database_url: SecretStr | None = None
    go_internal_base_url: str = "http://127.0.0.1:8080"
    go_ca_file: str | None = None
    go_service_token: SecretStr = SecretStr("local-only")
    cursor_secret: SecretStr = SecretStr("local-only-cursor-change-me-123456789")
    redis_url: SecretStr = SecretStr("redis://127.0.0.1:6380/0")
    allowed_origins: list[str] = []
    smtp_mode: Literal["mock", "disabled", "tls"] = "mock"
    smtp_host: str = "localhost"
    smtp_port: int = 465
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "alerts@example.invalid"
    webhook_hosts: list[str] = []
    webhook_secrets: dict[str, SecretStr] = {}
    python_port: int = 5000
    read_limit: int = 60
    search_limit: int = 20
    export_limit: int = 3
    mutation_limit: int = 10

    @model_validator(mode="after")
    def validate_deployment(self):
        url = urlsplit(self.go_internal_base_url)
        if (
            url.scheme not in ("http", "https")
            or not url.hostname
            or url.username
            or url.password
            or url.path not in ("", "/")
            or url.query
            or url.fragment
        ):
            raise ValueError("Go base URL must be an origin")
        if (
            len(self.cursor_secret.get_secret_value()) < 32
            or min(self.read_limit, self.search_limit, self.export_limit, self.mutation_limit) < 1
        ):
            raise ValueError("Invalid cursor secret or rate limits")
        if self.go_adapter == "fake" and self.smtp_mode != "mock":
            raise ValueError("Fake identities cannot send external email")
        if "*" in self.allowed_origins:
            raise ValueError("Wildcard origins are prohibited")
        if self.environment == "production":
            if self.go_adapter != "http" or url.scheme != "https":
                raise ValueError("Production requires real TLS policy adapter")
            for secret in (self.go_service_token, self.cursor_secret, self.database_url, self.redis_url):
                value = secret.get_secret_value()
                if not value or "local-" in value or "127.0.0.1" in value:
                    raise ValueError("Production requires explicit non-demo credentials")
            if (
                len(self.go_service_token.get_secret_value()) < 32
                or urlsplit(self.redis_url.get_secret_value()).password is None
            ):
                raise ValueError("Production requires service and Redis authentication")
            if self.smtp_mode == "mock":
                raise ValueError("Production SMTP must be disabled or real TLS")
            if self.smtp_mode == "tls" and (not self.smtp_user or not self.smtp_password.get_secret_value()):
                raise ValueError("SMTP credentials required")
        return self


@lru_cache
def settings() -> Settings:
    return Settings()
