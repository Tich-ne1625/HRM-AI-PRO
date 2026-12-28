from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Literal, Self
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError

DEVELOPMENT_ACCESS_SECRET = "development-only-change-me-signing-key"
DEVELOPMENT_GITHUB_WEBHOOK_SECRET = "dev-github-webhook-secret"


class Settings(BaseSettings):
    """Environment-backed application settings with secret-safe representation."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        hide_input_in_errors=True,
        populate_by_name=True,
    )

    app_name: str = "InsightHR API"
    app_env: Literal["development", "test", "production"] = "development"
    database_url: SecretStr
    cors_allowed_origins: list[str] = []
    alembic_config_path: Path = Path("alembic.ini")
    access_signing_key: SecretStr = Field(
        default=SecretStr(DEVELOPMENT_ACCESS_SECRET), validation_alias="AUTH_ACCESS_SECRET"
    )
    web_origin: str = "http://localhost:3000"
    cookie_secure: bool = False
    access_token_minutes: int = Field(default=15, gt=0)
    refresh_session_days: int = Field(default=7, gt=0)
    api_max_request_bytes: int = Field(default=131072, ge=1024, le=1048576)
    auth_login_max_attempts: int = Field(default=10, ge=1, le=1000)
    auth_login_window_seconds: int = Field(default=300, ge=1, le=86400)
    coaching_max_running: int = Field(default=4, ge=1, le=16)
    coaching_requests_per_10_minutes: int = Field(default=5, ge=1, le=100)
    coaching_requests_per_day: int = Field(default=50, ge=1, le=1000)
    gemini_enabled: bool = False
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = Field(default="", max_length=128, pattern=r"^[A-Za-z0-9._/-]*$")
    gemini_timeout_seconds: int = Field(default=20, ge=5, le=30)
    gemini_max_output_tokens: int = Field(default=2048, ge=512, le=4096)
    demo_mode: bool = False
    demo_password: str = Field(default="demo1234", min_length=1, max_length=128)
    ai_mode: Literal["auto", "gemini", "demo_mock", "off"] = "auto"
    embedding_mode: Literal["auto", "test_hash", "local_fastembed", "gemini"] = "auto"
    github_webhook_secret: SecretStr = SecretStr(DEVELOPMENT_GITHUB_WEBHOOK_SECRET)

    @property
    def effective_ai_mode(self) -> Literal["gemini", "demo_mock", "off"]:
        if self.ai_mode == "off":
            return "off"
        if self.ai_mode == "gemini":
            return "gemini" if self.gemini_enabled else "off"
        if self.ai_mode == "demo_mock":
            return "demo_mock" if self.app_env != "production" else "off"
        if self.gemini_enabled:
            return "gemini"
        if self.demo_mode and self.app_env != "production":
            return "demo_mock"
        return "off"

    @property
    def ai_configured(self) -> bool:
        return self.effective_ai_mode in {"gemini", "demo_mock"}

    @property
    def active_ai_model(self) -> str:
        mode = self.effective_ai_mode
        if mode == "gemini":
            return self.gemini_model
        if mode == "demo_mock":
            return "insighthr-demo-grounded-v1"
        return ""

    @property
    def effective_embedding_mode(self) -> Literal["test_hash", "local_fastembed", "gemini"]:
        if self.embedding_mode == "test_hash":
            return "test_hash"
        if self.embedding_mode == "local_fastembed":
            return "local_fastembed"
        if self.embedding_mode == "gemini":
            if self.gemini_enabled:
                return "gemini"
            return "test_hash" if self.app_env == "test" else "local_fastembed"
        if self.app_env == "test":
            return "test_hash"
        if self.gemini_enabled:
            return "gemini"
        return "local_fastembed"

    @property
    def effective_github_webhook_secret(self) -> str | None:
        secret = self.github_webhook_secret.get_secret_value().strip()
        if not secret:
            return None
        if self.app_env == "production" and secret == DEVELOPMENT_GITHUB_WEBHOOK_SECRET:
            return None
        return secret

    @model_validator(mode="after")
    def validate_security_constraints(self) -> Self:
        if self.app_env == "production" and self.demo_mode:
            raise ValueError("Demo mode is not allowed in production")
        if self.app_env == "production" and self.ai_mode == "demo_mock":
            raise ValueError("Demo mock AI is not allowed in production")
        if self.gemini_enabled and (
            not self.gemini_api_key.get_secret_value().strip() or not self.gemini_model
        ):
            raise ValueError("Enabled Gemini requires an API key and model")
        database_url = self.database_url.get_secret_value()
        if not database_url.startswith("postgresql+psycopg://"):
            raise ValueError("PostgreSQL with the psycopg driver is required")

        try:
            parsed_database_url = make_url(database_url)
            _ = parsed_database_url.port
        except (ArgumentError, ValueError) as error:
            raise ValueError("database_url must be a valid PostgreSQL connection URL") from error
        if not parsed_database_url.host or not parsed_database_url.database:
            raise ValueError("database_url must be a valid PostgreSQL connection URL")

        for origin in self.cors_allowed_origins:
            if origin == "*":
                if self.app_env == "production":
                    raise ValueError("Production CORS origins must use HTTPS")
                continue
            try:
                parsed = urlsplit(origin)
                _ = parsed.port
            except ValueError as error:
                raise ValueError("CORS entries must be valid HTTP(S) origins") from error
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.hostname == "*"
                or parsed.username is not None
                or parsed.password is not None
                or parsed.path not in {"", "/"}
                or parsed.query
                or parsed.fragment
            ):
                raise ValueError("CORS entries must be valid HTTP(S) origins")
            if self.app_env == "production" and (
                parsed.scheme != "https" or parsed.hostname in {"localhost", "127.0.0.1", "::1"}
            ):
                raise ValueError("Production CORS origins must use HTTPS")

        key = self.access_signing_key.get_secret_value()
        if self.app_env != "development" and (key == DEVELOPMENT_ACCESS_SECRET or len(key) < 32):
            raise ValueError("A nondefault signing key of at least 32 characters is required")
        webhook_secret = self.github_webhook_secret.get_secret_value()
        if (
            self.app_env == "production"
            and "github_webhook_secret" in self.model_fields_set
            and (not webhook_secret.strip() or webhook_secret == DEVELOPMENT_GITHUB_WEBHOOK_SECRET)
        ):
            raise ValueError("A nondefault GitHub webhook secret is required in production")
        if self.app_env == "production" and not self.cookie_secure:
            raise ValueError("Production requires secure cookies")

        if any(ord(character) < 32 or ord(character) == 127 for character in self.web_origin):
            raise ValueError("WEB_ORIGIN must be one exact HTTP(S) origin")
        try:
            web_origin = urlsplit(self.web_origin)
            _ = web_origin.port
        except ValueError:
            raise ValueError("WEB_ORIGIN must be one exact HTTP(S) origin") from None
        if (
            web_origin.scheme not in {"http", "https"}
            or not web_origin.hostname
            or web_origin.hostname == "*"
            or web_origin.username is not None
            or web_origin.password is not None
            or web_origin.path
            or web_origin.query
            or web_origin.fragment
            or web_origin.netloc.endswith(":")
            or re.fullmatch(r"(?:\[[0-9a-fA-F:.]+\]|[\w.-]+)(?::[0-9]+)?", web_origin.netloc)
            is None
            or any(character.isspace() for character in self.web_origin)
            or any(character in self.web_origin for character in "?#\\,")
        ):
            raise ValueError("WEB_ORIGIN must be one exact HTTP(S) origin")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
