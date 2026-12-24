from datetime import datetime, timezone
from decimal import Decimal

import pytest

from app.core.time import today_in_jakarta
from app.services.exchange_rate import (
    ExchangeRate,
    ExchangeRateUnavailableError,
    clear_cache,
)


@pytest.fixture(autouse=True)
def clear_rate_cache():
    clear_cache()
    yield
    clear_cache()


def _create_account(client, name, *, bank="BCA", currency="IDR"):
    response = client.post(
        "/api/v1/accounts",
        json={
            "name": name,
            "bank": bank,
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": currency,
        },
    )
    assert response.status_code == 201
    return response.json()


def _add_transaction(
    client,
    account_id,
    amount,
    transaction_type,
    category="OTHER",
    txn_date=None,
):
    response = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account_id,
            "date": (txn_date or today_in_jakarta()).isoformat(),
            "amount": str(amount),
            "type": transaction_type,
            "category": category,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_networth_no_data(client):
    response = client.get("/api/v1/analytics/networth")

    assert response.status_code == 200
    assert response.json() == {"total": "0.00", "per_account": []}


def test_networth_reflects_balance_adjustment(client, sample_account):
    response = client.post(
        f"/api/v1/accounts/{sample_account['id']}/balance-adjustments",
        json={"reported_balance": "32100000"},
    )
    assert response.status_code == 201

    networth = client.get("/api/v1/analytics/networth")
    assert networth.status_code == 200
    assert networth.json()["total"] == "32100000.00"
    assert networth.json()["per_account"][0]["balance"] == "32100000.00"


def test_bca_to_cash_400000_changes_live_balances_and_networth(client):
    bca = _create_account(client, "BCA Transfer Bug")
    cash = _create_account(client, "Cash Transfer Bug", bank="CASH")
    adjustment = client.post(
        f"/api/v1/accounts/{bca['id']}/balance-adjustments",
        json={"reported_balance": "543670.65"},
    )
    assert adjustment.status_code == 201
    _add_transaction(client, cash["id"], "76000", "INCOME")

    transfer = client.post(
        "/api/v1/transactions/transfer",
        json={
            "from_account_id": bca["id"],
            "to_account_id": cash["id"],
            "date": today_in_jakarta().isoformat(),
            "amount": "400000",
            "note": "Manual BCA to Cash",
        },
    )
    assert transfer.status_code == 201
    assert [row["amount"] for row in transfer.json()] == [
        "-400000.00",
        "400000.00",
    ]

    bca_balance = client.get(f"/api/v1/accounts/{bca['id']}/balance")
    cash_balance = client.get(f"/api/v1/accounts/{cash['id']}/balance")
    networth = client.get("/api/v1/analytics/networth")

    assert bca_balance.json()["balance"] == "143670.65"
    assert cash_balance.json()["balance"] == "476000.00"
    assert networth.json()["total"] == "619670.65"


def test_future_transaction_does_not_change_current_networth(
    client, sample_account
):
    from datetime import timedelta

    _add_transaction(
        client,
        sample_account["id"],
        "25000",
        "INCOME",
        txn_date=today_in_jakarta() + timedelta(days=1),
    )
    response = client.get("/api/v1/analytics/networth")

    assert response.status_code == 200
    assert response.json()["total"] == "0.00"


def test_monthly_summary_and_category_analytics(
    client, sample_account
):
    today = today_in_jakarta()
    _add_transaction(
        client,
        sample_account["id"],
        "12500000",
        "INCOME",
        "SALARY",
        today,
    )
    _add_transaction(
        client,
        sample_account["id"],
        "48000",
        "EXPENSE",
        "FOOD",
        today,
    )

    monthly = client.get("/api/v1/analytics/monthly?months=1")
    assert monthly.status_code == 200
    assert monthly.json() == [
        {
            "month": today.strftime("%Y-%m"),
            "income": "12500000.00",
            "expenses": "48000.00",
            "savings": "12452000.00",
        }
    ]

    categories = client.get(
        "/api/v1/analytics/categories",
        params={"month": today.strftime("%Y-%m")},
    )
    assert categories.status_code == 200
    assert categories.json() == [
        {"category": "FOOD", "total": "48000.00", "percentage": 100.0}
    ]

    spending = client.get(
        "/api/v1/analytics/accounts",
        params={"month": today.strftime("%Y-%m")},
    )
    assert spending.status_code == 200
    assert spending.json()[0]["balance"] == "48000.00"


def test_monthly_summary_defaults_to_six_months(client):
    response = client.get("/api/v1/analytics/monthly")

    assert response.status_code == 200
    data = response.json()
    assert len(data) == 6
    assert data[-1]["month"] == today_in_jakarta().strftime("%Y-%m")


def test_category_breakdown_orders_categories_and_sums_percentages(
    client, sample_account
):
    today = today_in_jakarta()
    _add_transaction(
        client,
        sample_account["id"],
        "100000",
        "INCOME",
        "SALARY",
        today,
    )
    for amount, category in (
        ("50000", "FOOD"),
        ("30000", "TRANSPORT"),
        ("20000", "SHOPPING"),
    ):
        _add_transaction(
            client,
            sample_account["id"],
            amount,
            "EXPENSE",
            category,
            today,
        )

    response = client.get(
        "/api/v1/analytics/categories",
        params={"month": today.strftime("%Y-%m")},
    )

    assert response.status_code == 200
    data = response.json()
    assert [row["category"] for row in data] == [
        "FOOD",
        "TRANSPORT",
        "SHOPPING",
    ]
    assert [row["percentage"] for row in data] == [50.0, 30.0, 20.0]
    assert sum(row["percentage"] for row in data) == 100.0


@pytest.mark.parametrize("endpoint", ("categories", "accounts"))
def test_empty_month_analytics_return_empty_lists(client, endpoint):
    response = client.get(
        f"/api/v1/analytics/{endpoint}",
        params={"month": "2000-01"},
    )

    assert response.status_code == 200
    assert response.json() == []


def test_transfer_is_excluded_from_income_and_expense_analytics(
    client, sample_account
):
    destination = _create_account(client, "Transfer destination", bank="JAGO")
    _add_transaction(
        client,
        sample_account["id"],
        "100000",
        "INCOME",
        "SALARY",
    )
    response = client.post(
        "/api/v1/transactions/transfer",
        json={
            "from_account_id": sample_account["id"],
            "to_account_id": destination["id"],
            "date": today_in_jakarta().isoformat(),
            "amount": "50000",
        },
    )
    assert response.status_code == 201

    monthly = client.get(
        "/api/v1/analytics/monthly",
        params={"months": 1},
    )

    assert monthly.status_code == 200
    assert monthly.json()[0]["income"] == "100000.00"
    assert monthly.json()[0]["expenses"] == "0.00"


def test_analytics_month_parameter_is_validated(client):
    response = client.get(
        "/api/v1/analytics/categories",
        params={"month": "not-a-month"},
    )
    assert response.status_code == 422
    assert response.json()["error"] == "Month must use YYYY-MM"


def test_networth_returns_native_usd_and_idr_values(client, monkeypatch):
    async def fixed_rate(_from_currency, _to_currency):
        return Decimal("15750")

    monkeypatch.setattr("app.services.exchange_rate._fetch_exchange_rate", fixed_rate)
    usd = _create_account(client, "USD Savings", currency="USD")
    idr = _create_account(client, "IDR Savings")
    _add_transaction(client, usd["id"], "20", "INCOME")
    _add_transaction(client, idr["id"], "100000", "INCOME")

    response = client.get("/api/v1/analytics/networth")
    assert response.status_code == 200
    result = {
        account["name"]: account
        for account in response.json()["per_account"]
    }
    assert response.json()["total"] == "415000.00"
    assert result["USD Savings"]["balance"] == "20.00"
    assert result["USD Savings"]["currency"] == "USD"
    assert result["USD Savings"]["idr_balance"] == "315000.00"
    assert result["USD Savings"]["is_stale"] is False
    assert result["IDR Savings"]["balance"] == "100000.00"
    assert result["IDR Savings"]["idr_balance"] == "100000.00"


def test_networth_marks_stale_rate(client, monkeypatch):
    async def stale_rate(_from_currency, _to_currency):
        return ExchangeRate(
            "USD",
            "IDR",
            Decimal("15750"),
            datetime.now(timezone.utc),
            True,
            True,
        )

    monkeypatch.setattr("app.services.analytics.get_exchange_rate", stale_rate)
    usd = _create_account(client, "Stale USD", currency="USD")
    _add_transaction(client, usd["id"], "1", "INCOME")

    response = client.get("/api/v1/analytics/networth")
    assert response.status_code == 200
    assert response.json()["per_account"][0]["is_stale"] is True


def test_networth_returns_503_without_required_rate(client, monkeypatch):
    async def no_rate(_from_currency, _to_currency):
        raise ExchangeRateUnavailableError("No matching exchange rate")

    monkeypatch.setattr("app.services.exchange_rate._fetch_exchange_rate", no_rate)
    usd = _create_account(client, "Unavailable USD", currency="USD")

    response = client.get("/api/v1/analytics/networth")
    assert response.status_code == 503
    assert "exchange rate" in response.json()["error"].lower()
    assert usd["currency"] == "USD"


def test_networth_excludes_adjustments_from_spending(client, sample_account):
    client.post(
        f"/api/v1/accounts/{sample_account['id']}/balance-adjustments",
        json={"reported_balance": "1000"},
    )
    spending = client.get(
        "/api/v1/analytics/accounts",
        params={"month": today_in_jakarta().strftime("%Y-%m")},
    )
    categories = client.get(
        "/api/v1/analytics/categories",
        params={"month": today_in_jakarta().strftime("%Y-%m")},
    )
    monthly = client.get(
        "/api/v1/analytics/monthly",
        params={"months": 1},
    )

    assert spending.json() == []
    assert categories.json() == []
    assert monthly.json()[0]["income"] == "0.00"
    assert monthly.json()[0]["expenses"] == "0.00"
