import bcrypt

from app.core.security import (
    create_access_token as create_security_access_token,
    decode_access_token,
)


# ── Password ──────────────────────────────────────────────────────
def create_access_token(data: dict, *, token_version: int = 0) -> str:
    return create_security_access_token(
        data,
        token_version=token_version,
    )


def hash_password(password: str) -> str:
    salt = bcrypt.gensalt()
    return bcrypt.hashpw(password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(
        plain_password.encode("utf-8"),
        hashed_password.encode("utf-8"),
    )


__all__ = [
    "create_access_token",
    "decode_access_token",
    "hash_password",
    "verify_password",
]
