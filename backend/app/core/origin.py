from starlette.datastructures import Headers
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings


SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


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

        if scope["method"].upper() not in SAFE_METHODS:
            origin = Headers(scope=scope).get("origin")
            if not origin or origin not in settings.ALLOWED_ORIGINS:
                response = JSONResponse(
                    status_code=403,
                    content={
                        "error": "Origin not allowed",
                        "status_code": 403,
                    },
                )
                await response(scope, receive, send)
                return

        await self.app(scope, receive, send)
