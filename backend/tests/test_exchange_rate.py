from datetime import timedelta
from decimal import Decimal

import pytest

from app.core.time import utc_now
from app.services.exchange_rate import (
    CACHE_TTL,
    ExchangeRate,
    ExchangeRateUnavailableError,
    _cache,
    clear_cache,
)


@pytest.fixture(autouse=True)
def clear_rate_cache():
    clear_cache()
    yield
    clear_cache()


def test_fresh_exchange_rate_is_decimal_string_and_not_stale(
    client, monkeypatch
):
    async def fetch_rate(_from_currency, _to_currency):
        return Decimal("15750")

    monkeypatch.setattr("app.services.exchange_rate._fetch_exchange_rate", fetch_rate)
    response = client.get("/api/v1/exchange-rate/USD")

    assert response.status_code == 200
    assert response.json()["from"] == "USD"
    assert response.json()["to"] == "IDR"
    assert response.json()["rate"] == "15750"
    assert response.json()["is_stale"] is False


def test_provider_failure_returns_matching_cached_rate_as_stale(
    client, monkeypatch
):
    _cache[("USD", "IDR")] = ExchangeRate(
        "USD",
        "IDR",
        Decimal("15000"),
        utc_now() - CACHE_TTL - timedelta(minutes=1),
        True,
        False,
    )

    async def fail_fetch(_from_currency, _to_currency):
        raise ExchangeRateUnavailableError("Provider unavailable")

    monkeypatch.setattr("app.services.exchange_rate._fetch_exchange_rate", fail_fetch)
    response = client.get(
        "/api/v1/exchange-rate/USD",
        params={"force_refresh": "true"},
    )

    assert response.status_code == 200
    assert response.json()["rate"] == "15000"
    assert response.json()["is_stale"] is True


def test_provider_failure_without_cache_returns_service_unavailable(
    client, monkeypatch
):
    async def fail_fetch(_from_currency, _to_currency):
        raise ExchangeRateUnavailableError("Provider unavailable")

    monkeypatch.setattr("app.services.exchange_rate._fetch_exchange_rate", fail_fetch)
    response = client.get(
        "/api/v1/exchange-rate/USD",
        params={"force_refresh": "true"},
    )

    assert response.status_code == 503
    assert response.json()["code"] == "EXCHANGE_RATE_UNAVAILABLE"


def test_exchange_rate_clear_cache_requires_admin(client):
    response = client.post("/api/v1/exchange-rate/clear-cache")
    assert response.status_code == 403
