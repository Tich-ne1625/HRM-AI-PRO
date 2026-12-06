"""Worker-only settings; no provider or authentication secrets."""

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class ReminderSettings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore", hide_input_in_errors=True)
    database_url: SecretStr
    reminder_interval_seconds: int = Field(default=300, ge=10, le=3600)
    reminder_window_hours: int = Field(default=24, ge=1, le=72)
    reminder_batch_size: int = Field(default=100, ge=1, le=200)

    @model_validator(mode="after")
    def postgres_only(self) -> "ReminderSettings":
        url = make_url(self.database_url.get_secret_value())
        if url.drivername != "postgresql+psycopg" or not url.host or not url.database:
            raise ValueError("A PostgreSQL database is required")
        return self
