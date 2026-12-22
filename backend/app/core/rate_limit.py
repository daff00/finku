# app/core/rate_limit.py
from fastapi import Request
from fastapi.responses import JSONResponse
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

from app.core.config import settings
from app.core.security import decode_access_token


def get_rate_limit_key(request: Request) -> str:
    token = request.cookies.get(settings.AUTH_COOKIE_NAME)
    if token:
        payload = decode_access_token(token)
        if payload:
            username = payload.get("sub")
            if username:
                return f"user:{username}"

    client_ip = get_remote_address(request) or "unknown"
    return f"ip:{client_ip}"


def get_login_rate_limit_key(request: Request) -> str:
    client_ip = get_remote_address(request) or "unknown"
    username = getattr(request.state, "login_username", "unknown")
    return f"login:{client_ip}:{username}"


limiter = Limiter(
    key_func=get_rate_limit_key,
    headers_enabled=True,
    key_style="endpoint",
)

accounts_limit = limiter.shared_limit(
    settings.ACCOUNTS_RATE_LIMIT,
    scope="accounts",
)

transactions_limit = limiter.shared_limit(
    settings.TRANSACTIONS_RATE_LIMIT,
    scope="transactions",
)

analytics_limit = limiter.shared_limit(
    settings.API_RATE_LIMIT,
    scope="analytics",
)

imports_limit = limiter.shared_limit(
    settings.API_RATE_LIMIT,
    scope="imports",
)

login_limit = limiter.shared_limit(
    settings.LOGIN_RATE_LIMIT,
    scope="login",
    key_func=get_login_rate_limit_key,
)


def rate_limit(limit: int, per: int):
    """
    Generic rate limit decorator.
    Usage: @rate_limit(limit=60, per=60)  # 60 requests per minute
    """
    rate_string = f"{limit}/{per}s"
    return limiter.shared_limit(rate_string, scope="exchange_rate")


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded):
    return JSONResponse(
        status_code=429,
        content={
            "error": "Too many requests",
            "status_code": 429,
        },
    )