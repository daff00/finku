from datetime import date, datetime, timezone
from decimal import Decimal

import jwt
import pytest
from fastapi import FastAPI
from fastapi.responses import Response
from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitedError,
    UnauthenticatedError,
    ValidationError,
    register_domain_error_handlers,
)
from app.core.exceptions import register_exception_handlers
from app.core.money import quantize_money, to_money
from app.core.query import paginate, scoped_query
from app.core.security import (
    bump_token_version,
    clear_auth_cookie,
    create_access_token,
    decode_access_token,
    set_auth_cookie,
    validate_token_version,
)
from app.core.time import (
    month_range,
    parse_month,
    today_in_jakarta,
    utc_now,
)
from app.models.models import (
    Account,
    AccountTypeEnum,
    BankEnum,
    CurrencyEnum,
    User,
)


def test_config_has_cookie_defaults():
    assert settings.ACCESS_TOKEN_EXPIRE_MINUTES == 10080
    assert settings.COOKIE_SECURE is False
    assert settings.FORWARDED_ALLOW_IPS == "172.28.0.0/24"


def test_money_uses_decimal_and_rejects_float():
    assert to_money("12.34") == Decimal("12.34")
    assert quantize_money(Decimal("12.345")) == Decimal("12.35")
    with pytest.raises(TypeError):
        to_money(12.34)


def test_time_helpers_use_utc_and_jakarta():
    assert utc_now().tzinfo == timezone.utc
    assert isinstance(today_in_jakarta(), date)
    assert month_range(2026, 2) == (date(2026, 2, 1), date(2026, 2, 28))
    assert parse_month("2026-02") == (2026, 2)


def test_scoped_query_and_pagination(db):
    user = db.query(User).filter(User.username == "testuser").one()
    other = User(
        username="other",
        password_hash="hash",
        display_name="Other",
        is_active=True,
    )
    db.add(other)
    db.commit()

    account = Account(
        user_id=user.id,
        name="BCA",
        bank=BankEnum.BCA,
        type=AccountTypeEnum.SAVINGS,
        color="#0066AE",
        currency=CurrencyEnum.IDR,
    )
    other_account = Account(
        user_id=other.id,
        name="Other",
        bank=BankEnum.BCA,
        type=AccountTypeEnum.SAVINGS,
        color="#0066AE",
        currency=CurrencyEnum.IDR,
    )
    db.add_all([account, other_account])
    db.commit()

    scoped = scoped_query(db, Account, user.id).all()
    assert [item.id for item in scoped] == [account.id]
    assert paginate(
        scoped_query(db, Account, user.id),
        limit=1,
        offset=0,
    ).all() == [account]


def test_domain_error_handler_uses_safe_shape():
    app = FastAPI()
    register_domain_error_handlers(app)

    @app.get("/error")
    def error():
        raise ValidationError("Invalid input", details=["field"])

    response = TestClient(app).get("/error")
    assert response.status_code == 422
    assert response.json() == {
        "error": "Invalid input",
        "code": "VALIDATION_ERROR",
        "status_code": 422,
        "details": ["field"],
    }


def test_all_error_responses_include_code():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/error/{status_code}")
    def error(status_code: int):
        errors = {
            401: UnauthenticatedError("Unauthorized"),
            403: ForbiddenError("Forbidden"),
            404: NotFoundError("Not found"),
            409: ConflictError("Conflict"),
            422: ValidationError("Invalid"),
            429: RateLimitedError("Limited"),
        }
        if status_code == 500:
            raise RuntimeError("failure")
        raise errors[status_code]

    client = TestClient(app, raise_server_exceptions=False)
    for status_code in (401, 403, 404, 409, 422, 429, 500):
        response = client.get(f"/error/{status_code}")
        assert response.status_code == status_code
        assert response.json()["code"]


def test_token_version_security_helpers():
    token = create_access_token(
        {"sub": "testuser"},
        token_version=3,
    )
    payload = decode_access_token(token)

    assert payload is not None
    assert payload["sub"] == "testuser"
    assert payload["token_version"] == 3
    assert validate_token_version(payload, 3)
    assert not validate_token_version(payload, 4)
    assert bump_token_version(3) == 4


def test_security_create_access_token_requires_token_version():
    with pytest.raises(TypeError):
        create_access_token({"sub": "testuser"})


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"token_version": "3"},
        {"token_version": None},
        {"token_version": True},
    ],
)
def test_validate_token_version_rejects_missing_or_wrong_type(payload):
    assert not validate_token_version(payload, 3)


def test_validate_token_version_rejects_mismatch():
    assert not validate_token_version({"token_version": 4}, 3)


def test_decode_access_token_rejects_missing_exp():
    token = jwt.encode(
        {"sub": "testuser", "token_version": 3},
        settings.JWT_SECRET_KEY,
        algorithm="HS256",
    )
    assert decode_access_token(token) is None


def test_decode_access_token_rejects_tampered_token():
    token = create_access_token(
        {"sub": "testuser"},
        token_version=3,
    )
    tampered = token[:-1] + ("A" if token[-1] != "A" else "B")
    assert decode_access_token(tampered) is None


def test_decode_access_token_rejects_algorithm_none():
    token = jwt.encode(
        {
            "sub": "testuser",
            "token_version": 3,
            "exp": datetime.now(timezone.utc).timestamp() + 60,
        },
        key="",
        algorithm="none",
    )
    assert decode_access_token(token) is None


def test_decode_access_token_rejects_wrong_secret():
    token = jwt.encode(
        {
            "sub": "testuser",
            "token_version": 3,
            "exp": datetime.now(timezone.utc).timestamp() + 60,
        },
        "wrong-secret-that-is-at-least-32-bytes",
        algorithm="HS256",
    )
    assert decode_access_token(token) is None


def test_auth_cookie_settings():
    response = Response()
    set_auth_cookie(response, "token")
    cookie = response.headers["set-cookie"]

    assert "finku_auth=token" in cookie
    assert "HttpOnly" in cookie
    assert "SameSite=strict" in cookie
    assert "Max-Age=604800" in cookie
    assert "Expires" not in cookie
    assert "Secure" not in cookie

    clear_response = Response()
    clear_auth_cookie(clear_response)
    assert "finku_auth=" in clear_response.headers["set-cookie"]
