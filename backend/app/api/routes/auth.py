import hmac

from fastapi import APIRouter, Depends, Header, Request, Response
from fastapi.security import OAuth2PasswordRequestForm

from app.core.config import settings
from app.core.dependencies import CurrentUser, DbSession
from app.core.errors import (
    ConflictError,
    ForbiddenError,
    UnauthenticatedError,
    ValidationError,
)
from app.core.rate_limit import limiter, login_limit
from app.core.security import (
    bump_token_version,
    clear_auth_cookie,
    create_access_token,
    set_auth_cookie,
)
from app.core.passwords import hash_password, verify_password
from app.models.models import User
from app.schemas.schemas import PasswordChange, ProfileUpdate, UserCreate, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])
auth_limit = limiter.shared_limit("10/hour", scope="auth")


def get_login_form(
    request: Request,
    form: OAuth2PasswordRequestForm = Depends(),
) -> OAuth2PasswordRequestForm:
    request.state.login_username = form.username.strip().casefold()
    return form


@router.post("/register", response_model=UserOut, status_code=201)
@auth_limit
def register(
    request: Request,
    response: Response,
    payload: UserCreate,
    db: DbSession,
    x_admin_key: str | None = Header(default=None, alias="X-Admin-Key"),
):
    if not hmac.compare_digest(
        x_admin_key or "",
        settings.ADMIN_SECRET_KEY,
    ):
        raise ForbiddenError("Invalid admin key")

    existing = db.query(User).filter(User.username == payload.username).first()
    if existing is not None:
        raise ConflictError("Username already taken")

    user = User(
        username=payload.username,
        password_hash=hash_password(payload.password),
        display_name=payload.display_name,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@router.post("/login")
@login_limit
def login(
    request: Request,
    response: Response,
    db: DbSession,
    form: OAuth2PasswordRequestForm = Depends(get_login_form),
):
    user = db.query(User).filter(User.username == form.username).first()
    if user is None or not verify_password(form.password, user.password_hash):
        raise UnauthenticatedError("Incorrect username or password")
    if not user.is_active:
        raise ForbiddenError("Account is inactive")

    token = create_access_token(
        {"sub": user.username},
        token_version=user.token_version,
    )
    set_auth_cookie(response, token)
    return {"message": "Login successful"}


@router.post("/logout")
def logout(current_user: CurrentUser, response: Response):
    clear_auth_cookie(response)
    return {"message": "Logged out"}


@router.get("/me", response_model=UserOut)
def get_me(current_user: CurrentUser):
    return current_user


@router.patch("/me", response_model=UserOut)
def update_profile(
    payload: ProfileUpdate,
    current_user: CurrentUser,
    db: DbSession,
):
    current_user.display_name = payload.display_name
    db.commit()
    db.refresh(current_user)
    return current_user


@router.post("/change-password")
@auth_limit
def change_password(
    request: Request,
    response: Response,
    payload: PasswordChange,
    current_user: CurrentUser,
    db: DbSession,
):
    if not verify_password(payload.current_password, current_user.password_hash):
        raise UnauthenticatedError("Current password is incorrect")
    if payload.new_password == payload.current_password:
        raise ValidationError("New password must be different from current password")

    current_user.password_hash = hash_password(payload.new_password)
    current_user.token_version = bump_token_version(current_user.token_version)
    db.commit()
    return {"message": "Password changed successfully"}
