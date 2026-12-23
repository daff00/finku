from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings
from app.core.errors import CsrfError


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
REGISTER_PATH = "/api/v1/auth/register"


class OriginValidationMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        method = scope["method"].upper()
        is_register = method == "POST" and scope["path"] == REGISTER_PATH
        if method not in SAFE_METHODS and not is_register:
            origin = Headers(scope=scope).get("origin")
            if not origin or origin not in settings.ALLOWED_ORIGINS:
                raise CsrfError("Origin not allowed")

        await self.app(scope, receive, send)
