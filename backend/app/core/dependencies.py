from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.core.security import decode_access_token, validate_token_version
from app.core.errors import ForbiddenError, UnauthenticatedError
from app.core.config import settings
from app.core.database import get_db
from app.models.models import User


def get_current_user(
    request: Request,
    db: Annotated[Session, Depends(get_db)],
) -> User:
    token = request.cookies.get(settings.AUTH_COOKIE_NAME)
    if token is None:
        raise UnauthenticatedError("Authentication required")

    payload = decode_access_token(token)
    if payload is None:
        raise UnauthenticatedError("Could not validate credentials")
    username = payload.get("sub")
    if username is None:
        raise UnauthenticatedError("Invalid token payload")
    user = db.query(User).filter(User.username == username).first()
    if user is None:
        raise UnauthenticatedError("Could not validate credentials")
    if not validate_token_version(payload, user.token_version):
        raise UnauthenticatedError("Could not validate credentials")
    if not user.is_active:
        raise ForbiddenError("Inactive user")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]