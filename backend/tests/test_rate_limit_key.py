from starlette.requests import Request
from starlette.responses import JSONResponse
from starlette.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from app.core.config import settings
from app.core.rate_limit import get_rate_limit_key


def test_ip_rate_limit_key_uses_request_client_address():
    """SlowAPI keys IP-limited requests from client.host, set by Uvicorn's proxy headers."""
    request = Request(
        {
            "type": "http",
            "asgi": {"version": "3.0"},
            "http_version": "1.1",
            "method": "GET",
            "scheme": "http",
            "path": "/api/v1/accounts",
            "raw_path": b"/api/v1/accounts",
            "query_string": b"",
            "headers": [],
            "client": ("203.0.113.24", 43120),
            "server": ("backend", 8000),
        }
    )

    assert get_rate_limit_key(request) == "ip:203.0.113.24"


def test_x_forwarded_for_is_trusted_only_from_proxy_network():
    seen = {}

    async def app(scope, receive, send):
        seen["client"] = scope["client"]
        await JSONResponse({"ok": True})(scope, receive, send)

    proxy_app = ProxyHeadersMiddleware(
        app,
        trusted_hosts=settings.FORWARDED_ALLOW_IPS,
    )
    client = TestClient(
        proxy_app,
        client=("172.28.0.5", 43120),
    )
    client.get("/", headers={"X-Forwarded-For": "203.0.113.24"})
    assert seen["client"] == ("203.0.113.24", 0)

    seen.clear()
    client = TestClient(
        proxy_app,
        client=("198.51.100.7", 43120),
    )
    client.get("/", headers={"X-Forwarded-For": "203.0.113.24"})
    assert seen["client"] == ("198.51.100.7", 43120)
