from starlette.requests import Request
from fastapi.testclient import TestClient

from app.api.routes import auth as auth_routes
from app.core.config import settings
from app.core.rate_limit import get_login_rate_limit_key
from app.core.security import create_access_token
from app.main import create_app
from app.models.models import User


def test_current_user_rejects_stale_token_version(client, db):
    user = db.query(User).filter(User.username == "testuser").one()
    token = create_access_token(
        {"sub": user.username},
        token_version=user.token_version,
    )
    user.token_version += 1
    db.commit()
    client.cookies.set(
        settings.AUTH_COOKIE_NAME,
        token,
        domain="testserver.local",
        path="/",
    )

    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401
    assert response.json()["error"] == "Could not validate credentials"


def test_password_change_invalidates_cookie_and_relogin_restores_access(
    client, db
):
    change = client.post(
        "/api/v1/auth/change-password",
        json={
            "current_password": "password",
            "new_password": "new-password",
        },
    )

    assert change.status_code == 200
    assert db.query(User).filter(User.username == "testuser").one().token_version == 1
    assert client.get("/api/v1/auth/me").status_code == 401

    login = client.post(
        "/api/v1/auth/login",
        data={"username": "testuser", "password": "new-password"},
    )
    assert login.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 200


def test_write_without_origin_is_rejected(client):
    client.headers.pop("Origin")
    response = client.post(
        "/api/v1/auth/login",
        data={"username": "testuser", "password": "password"},
    )

    assert response.status_code == 403
    assert response.json() == {
        "error": "Origin not allowed",
        "status_code": 403,
    }


def test_write_from_unlisted_origin_is_rejected(client):
    response = client.post(
        "/api/v1/auth/register",
        headers={"Origin": "https://unlisted.example"},
        json={
            "username": "blocked",
            "password": "password",
            "display_name": "Blocked",
        },
    )

    assert response.status_code == 403
    assert response.json()["error"] == "Origin not allowed"


def test_safe_request_skips_origin_validation(client):
    response = client.get(
        "/api/v1/auth/me",
        headers={"Origin": ""},
    )

    assert response.status_code == 200


def test_login_rate_limit_key_combines_real_ip_and_normalized_username():
    def request_for(ip, username):
        return Request(
            {
                "type": "http",
                "method": "POST",
                "headers": [],
                "client": (ip, 12345),
                "state": {"login_username": username},
            }
        )

    alice = get_login_rate_limit_key(
        request_for("192.0.2.1", "alice")
    )
    assert alice == "login:192.0.2.1:alice"
    assert (
        get_login_rate_limit_key(request_for("192.0.2.1", "bob"))
        != alice
    )
    assert (
        get_login_rate_limit_key(request_for("192.0.2.2", "alice"))
        != alice
    )


def test_login_attempts_are_rate_limited_by_username_and_client(client):
    amount = int(settings.LOGIN_RATE_LIMIT.split("/", 1)[0])
    form = {"username": "not-a-user", "password": "wrong"}

    for index in range(amount):
        form["username"] = (
            "NOT-A-USER" if index == 0 else "not-a-user"
        )
        assert client.post("/api/v1/auth/login", data=form).status_code == 401

    blocked = client.post("/api/v1/auth/login", data=form)
    assert blocked.status_code == 429


def test_admin_key_is_checked_with_constant_time_comparison(
    client, monkeypatch
):
    original_compare_digest = auth_routes.hmac.compare_digest
    comparisons = []

    def observed_compare_digest(left, right):
        comparisons.append((left, right))
        return original_compare_digest(left, right)

    monkeypatch.setattr(
        auth_routes.hmac,
        "compare_digest",
        observed_compare_digest,
    )
    response = client.post(
        "/api/v1/auth/register",
        headers={"X-Admin-Key": settings.ADMIN_SECRET_KEY},
        json={
            "username": "constant-time",
            "password": "password",
            "display_name": "Constant Time",
        },
    )

    assert response.status_code == 201
    assert [
        comparison
        for comparison in comparisons
        if isinstance(comparison[0], str)
    ] == [
        (settings.ADMIN_SECRET_KEY, settings.ADMIN_SECRET_KEY)
    ]


def test_production_docs_and_openapi_routes_are_disabled():
    with TestClient(create_app(environment="production")) as production:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert production.get(path).status_code == 404
        assert production.get("/").json()["docs"] is None


def test_nonproduction_docs_and_openapi_routes_remain_available():
    with TestClient(create_app(environment="development")) as development:
        for path in ("/docs", "/redoc", "/openapi.json"):
            assert development.get(path).status_code == 200
