import pytest
from pydantic import ValidationError

from app.core.config import Settings


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("JWT_SECRET_KEY", ""),
        ("JWT_SECRET_KEY", "short"),
        ("JWT_SECRET_KEY", "change-me-to-a-long-random-string"),
        ("ADMIN_SECRET_KEY", ""),
        ("ADMIN_SECRET_KEY", "short"),
        ("ADMIN_SECRET_KEY", "..."),
    ],
)
def test_production_settings_reject_empty_or_placeholder_secrets(field, value):
    settings_values = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "sqlite:////data/finku.db",
        "JWT_SECRET_KEY": "real-jwt-secret-value-32-characters",
        "ADMIN_SECRET_KEY": "real-admin-secret-value-32-characters",
    }
    settings_values[field] = value

    with pytest.raises(ValidationError, match="non-placeholder"):
        Settings(_env_file=None, **settings_values)


def test_production_settings_accept_configured_secrets():
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DATABASE_URL="sqlite:////data/finku.db",
        JWT_SECRET_KEY="generated-jwt-secret-value-32-characters",
        ADMIN_SECRET_KEY="generated-admin-secret-value-32-characters",
    )

    assert settings.ENVIRONMENT == "production"


def test_development_settings_allow_placeholders():
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        DATABASE_URL="sqlite:///./finku.db",
        JWT_SECRET_KEY="your-secret...",
        ADMIN_SECRET_KEY="",
    )

    assert settings.ENVIRONMENT == "development"


def test_unused_secret_key_is_ignored():
    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        DATABASE_URL="sqlite:///./finku.db",
        JWT_SECRET_KEY="your-secret...",
        ADMIN_SECRET_KEY="",
        SECRET_KEY="unused",
    )

    assert settings.ENVIRONMENT == "development"
