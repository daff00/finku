from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


_SECRET_NAMES = ("JWT_SECRET_KEY", "ADMIN_SECRET_KEY")
_MIN_SECRET_LENGTH = 32
_PLACEHOLDER_SECRETS = {
    "changeme",
    "change-me",
    "change-me-to-a-long-random-string",
    "secret",
    "your-secret",
    "your-secret-key",
    "password",
    "example",
    "placeholder",
}


def _is_placeholder_secret(value: str) -> bool:
    normalized = value.strip().casefold()
    return (
        not normalized
        or normalized in _PLACEHOLDER_SECRETS
        or normalized.startswith(("your-secret", "changeme", "change-me"))
        or "..." in normalized
        or "…" in normalized
    )


class Settings(BaseSettings):
    app_name: str = "Finku - Backend"
    ENVIRONMENT: str = "development"
    LOG_FILE: str | None = None
    DATABASE_URL: str
    JWT_SECRET_KEY: str
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 10080
    COOKIE_SECURE: bool = False
    AUTH_COOKIE_NAME: str = "finku_auth"
    ACCOUNTS_RATE_LIMIT: str = "100/minute"
    API_RATE_LIMIT: str = "100/minute"
    TRANSACTIONS_RATE_LIMIT: str = "100/minute"
    LOGIN_RATE_LIMIT: str = "10/minute"
    FORWARDED_ALLOW_IPS: str = "172.28.0.0/24"
    ALLOWED_ORIGINS: list[str] = ["http://localhost:5173"]
    ADMIN_SECRET_KEY: str
    REGISTRATION_MODE: str = "admin_only"

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.ENVIRONMENT.casefold() == "production":
            invalid_secrets = []
            for name in _SECRET_NAMES:
                value = getattr(self, name)
                if (
                    _is_placeholder_secret(value)
                    or len(value) < _MIN_SECRET_LENGTH
                ):
                    invalid_secrets.append(name)
            if invalid_secrets:
                raise ValueError(
                    "Production secrets must be non-empty and non-placeholder: "
                    + ", ".join(invalid_secrets)
                )
        return self

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

settings = Settings()
