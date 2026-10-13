from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from .passwords import validate_password_hash


class Settings(BaseSettings):
    """Application settings loaded from environment variables / .env file.

    Field names map to UPPER_CASE env vars (case-insensitive), e.g.
    `app_username` <- APP_USERNAME.
    """

    # --- Auth ---
    app_username: str = "admin"
    app_password: str = "change-me"
    app_password_hash: SecretStr | None = None
    secret_key: str = "dev-insecure-secret-change-me"
    token_ttl_hours: int = 24
    # Set True when served behind HTTPS so the auth cookie gets the Secure flag.
    cookie_secure: bool = False

    # --- Downloads ---
    max_concurrent_downloads: int = 2
    job_ttl_minutes: int = 60
    # Base directory for per-job temporary working dirs.
    data_dir: str = "./data"

    # --- Dev CORS (only used when frontend runs on a separate origin) ---
    cors_origins: list[str] = ["http://localhost:5173"]

    @field_validator("app_password_hash")
    @classmethod
    def valid_password_hash(cls, value: SecretStr | None) -> SecretStr | None:
        if value is not None:
            validate_password_hash(value.get_secret_value())
        return value

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", hide_input_in_errors=True,
    )


settings = Settings()
