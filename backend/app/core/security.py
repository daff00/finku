from datetime import timedelta

import jwt
from fastapi import Response
from jwt import InvalidTokenError

from app.core.config import settings
from app.core.time import utc_now


ALGORITHM = "HS256"
AUTH_COOKIE_NAME = settings.AUTH_COOKIE_NAME


def create_access_token(
    data: dict,
    *,
    token_version: int = 0,
) -> str:
    payload = data.copy()
    payload.setdefault("token_version", token_version)
    payload["exp"] = utc_now() + timedelta(
        minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES
    )
    return jwt.encode(
        payload,
        settings.JWT_SECRET_KEY,
        algorithm=ALGORITHM,
    )


def decode_access_token(token: str) -> dict | None:
    try:
        return jwt.decode(
            token,
            settings.JWT_SECRET_KEY,
            algorithms=[ALGORITHM],
        )
    except InvalidTokenError:
        return None


def validate_token_version(
    payload: dict,
    user_token_version: int,
) -> bool:
    return payload.get("token_version") == user_token_version


def bump_token_version(current_version: int) -> int:
    return current_version + 1


def set_auth_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=AUTH_COOKIE_NAME,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="strict",
        max_age=settings.AUTH_COOKIE_LIFETIME_DAYS * 24 * 60 * 60,
        expires=settings.AUTH_COOKIE_LIFETIME_DAYS * 24 * 60 * 60,
    )


def clear_auth_cookie(response: Response) -> None:
    response.delete_cookie(
        key=AUTH_COOKIE_NAME,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="strict",
    )
