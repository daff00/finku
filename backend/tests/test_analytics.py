import pytest

pytest.skip(
    "Step 2 schema-only: old analytics routes are replaced in step 3",
    allow_module_level=True,
)

from datetime import datetime
from fastapi import HTTPException

from app.api.routes import exchange_rate

now = datetime.now()


@pytest.fixture(autouse=True)
def clear_exchange_rate_cache():
    exchange_rate._cache.update(
        {
            "rate": None,
            "fetched_at": None,
            "from_currency": "USD",
            "to_currency": "IDR",
        }
    )
    yield
    exchange_rate._cache.update(
        {
            "rate": None,
            "fetched_at": None,
            "from_currency": "USD",
            "to_currency": "IDR",
        }
    )


def test_networth_no_data(client):
    # ── Act ───────────────────────────────────
    response = client.get("/api/v1/analytics/networth")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == "0"
    assert data["per_account"] == []


def test_networth_with_snapshot(client, sample_account, sample_balance):
    # ── Act ───────────────────────────────────
    response = client.get("/api/v1/analytics/networth")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == "32100000.00"
    assert len(data["per_account"]) == 1
    assert data["per_account"][0]["balance"] == "32100000.00"
    assert data["per_account"][0]["name"] == "BCA Main"
    assert data["per_account"][0]["color"] == "#0066AE"


def test_networth_with_transactions_after_snapshot(client):
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "BCA After Snapshot",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    ).json()
    snapshot = client.post(
        "/api/v1/balances",
        json={
            "account_id": account["id"],
            "amount": "32100000",
            "recorded_at": "2026-07-01T08:42:00+00:00",
        },
    )
    assert snapshot.status_code == 201

    income = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "date": "2026-07-02",
            "amount": "12500000",
            "type": "INCOME",
            "category": "SALARY",
            "note": "Salary after snapshot",
        },
    )
    assert income.status_code == 201
    expense = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "date": "2026-07-03",
            "amount": "48000",
            "type": "EXPENSE",
            "category": "FOOD",
            "note": "Expense after snapshot",
        },
    )
    assert expense.status_code == 201

    # ── Assert ────────────────────────────────
    # snapshot = 32,100,000
    # + income  = 12,500,000
    # - expense =     48,000
    # = 44,552,000
    response = client.get("/api/v1/analytics/networth")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == "44552000.00"


def test_transfer_changes_balances_after_latest_snapshot(client):
    bca = client.post(
        "/api/v1/accounts",
        json={
            "name": "BCA Transfer Bug",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    ).json()
    cash = client.post(
        "/api/v1/accounts",
        json={
            "name": "Cash Transfer Bug",
            "bank": "CASH",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    ).json()

    snapshot = client.post(
        "/api/v1/balances",
        json={
            "account_id": bca["id"],
            "amount": "543670.65",
            "recorded_at": "2026-11-28T08:42:00+00:00",
        },
    )
    assert snapshot.status_code == 201

    income = client.post(
        "/api/v1/transactions",
        json={
            "account_id": cash["id"],
            "date": "2026-11-28",
            "amount": "76000",
            "type": "INCOME",
            "category": "OTHER",
            "note": "Cash income",
        },
    )
    assert income.status_code == 201

    transfer = client.post(
        "/api/v1/transactions/transfer",
        json={
            "from_account_id": bca["id"],
            "to_account_id": cash["id"],
            "date": "2026-11-29",
            "amount": "400000",
            "note": "Manual BCA to Cash",
        },
    )
    assert transfer.status_code == 201
    assert [leg["direction"] for leg in transfer.json()] == ["OUT", "IN"]

    bca_balance = client.get(f"/api/v1/balances/{bca['id']}/latest")
    cash_balance = client.get(f"/api/v1/balances/{cash['id']}/latest")
    networth = client.get("/api/v1/analytics/networth")

    assert bca_balance.status_code == cash_balance.status_code == 200
    assert bca_balance.json()["amount"] == "143670.65"
    assert cash_balance.json()["amount"] == "476000.00"

    assert networth.status_code == 200
    per_account = {
        account["account_id"]: account["balance"]
        for account in networth.json()["per_account"]
    }
    assert per_account[bca["id"]] == "143670.65"
    assert per_account[cash["id"]] == "476000.00"
    assert networth.json()["total"] == "619670.65"


def test_networth_no_snapshot_account(client, sample_account):
    # ── Act — account with no snapshot ────────
    response = client.get("/api/v1/analytics/networth")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == "0.00"
    assert data["per_account"][0]["balance"] == "0.00"


def test_networth_ignores_transactions_on_latest_snapshot_date(client):
    response = client.post(
        "/api/v1/accounts",
        json={
            "name": "BCA Manual",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    )
    account = response.json()

    response = client.post(
        "/api/v1/balances",
        json={
            "account_id": account["id"],
            "amount": "10000",
            "recorded_at": "2026-09-01T08:42:00+00:00",
        },
    )
    assert response.status_code == 201

    response = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "date": "2026-09-01",
            "amount": "5000",
            "type": "INCOME",
            "category": "SALARY",
            "note": "Monthly salary",
        },
    )
    assert response.status_code == 201

    response = client.post(
        "/api/v1/transactions",
        json={
            "account_id": account["id"],
            "date": "2026-09-01",
            "amount": "2000",
            "type": "EXPENSE",
            "category": "FOOD",
            "note": "Lunch",
        },
    )
    assert response.status_code == 201

    response = client.get("/api/v1/analytics/networth")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == "10000.00"
    assert data["per_account"][0]["balance"] == "10000.00"


def test_snapshot_cutoff_uses_transaction_dates_strictly_after_snapshot_day(client):
    account = client.post(
        "/api/v1/accounts",
        json={
            "name": "Snapshot Boundary",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    ).json()
    snapshot = client.post(
        "/api/v1/balances",
        json={
            "account_id": account["id"],
            "amount": "1000",
            "recorded_at": "2026-11-28T18:00:00+00:00",
        },
    )
    assert snapshot.status_code == 201

    for txn_date, amount, note in (
        ("2026-11-28", "100", "Before snapshot day"),
        ("2026-11-29", "200", "On snapshot day in WIB"),
        ("2026-11-30", "300", "After snapshot day"),
    ):
        response = client.post(
            "/api/v1/transactions",
            json={
                "account_id": account["id"],
                "date": txn_date,
                "amount": amount,
                "type": "INCOME",
                "category": "OTHER",
                "note": note,
            },
        )
        assert response.status_code == 201

    latest = client.get(f"/api/v1/balances/{account['id']}/latest")
    networth = client.get("/api/v1/analytics/networth")

    assert latest.status_code == networth.status_code == 200
    assert latest.json()["amount"] == "1300.00"
    assert networth.json()["per_account"][0]["balance"] == "1300.00"


def test_networth_counts_transactions_when_no_snapshot_exists(client, sample_account):
    # Arrange: no snapshot exists, but the account does have a new income transaction.
    response = client.post(
        "/api/v1/transactions",
        json={
            "account_id": sample_account["id"],
            "date": "2026-09-01",
            "amount": "25000.00",
            "type": "INCOME",
            "category": "SALARY",
            "note": "Monthly salary",
        },
    )
    assert response.status_code == 201

    # Act
    response = client.get("/api/v1/analytics/networth")

    # Assert
    assert response.status_code == 200
    data = response.json()
    assert data["per_account"][0]["balance"] == "25000.00"
    assert data["total"] == "25000.00"


def test_monthly_summary(client, sample_transaction, sample_expense):
    # ── Act ───────────────────────────────────
    response = client.get("/api/v1/analytics/monthly?months=1")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    july = data[0]
    assert july["month"] == f"{now.year}-{now.month:02d}"
    assert july["income"] == "12500000.00"
    assert july["expenses"] == "48000.00"
    assert july["savings"] == "12452000.00"


def test_monthly_summary_default_6_months(client):
    # ── Act ───────────────────────────────────
    response = client.get("/api/v1/analytics/monthly")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    assert len(response.json()) == 6


def test_monthly_summary_custom_months(client):
    # ── Act ───────────────────────────────────
    response = client.get("/api/v1/analytics/monthly?months=12")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    assert len(response.json()) == 12


def test_category_breakdown(client, sample_expense):
    from datetime import datetime
    now = datetime.now()
    current_month = f"{now.year}-{now.month:02d}"

    response = client.get(f"/api/v1/analytics/categories?month={current_month}")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["category"] == "FOOD"
    assert data[0]["total"] == "48000.00"
    assert data[0]["percentage"] == 100.0


def test_category_breakdown_empty(client):
    # ── Act ───────────────────────────────────
    response = client.get("/api/v1/analytics/categories?month=2026-01")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    assert response.json() == []


def test_category_breakdown_multiple_categories(
    client, sample_expense, sample_account
):
    from datetime import datetime
    now = datetime.now()
    current_month = f"{now.year}-{now.month:02d}"

    # ── Arrange — add shopping expense ────────
    client.post("/api/v1/transactions", json={
        "account_id": sample_account["id"],
        "date": f"{now.year}-{now.month:02d}-15",
        "amount": "215000",
        "type": "EXPENSE",
        "category": "SHOPPING",
        "note": "Shopee haul",
    })

    # ── Act ───────────────────────────────────
    response = client.get(f"/api/v1/analytics/categories?month={current_month}")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    assert data[0]["category"] == "SHOPPING"
    assert data[1]["category"] == "FOOD"
    total_pct = sum(item["percentage"] for item in data)
    assert round(total_pct, 1) == 100.0


def test_spending_by_account(client, sample_expense):
    from datetime import datetime
    now = datetime.now()
    current_month = f"{now.year}-{now.month:02d}"

    response = client.get(f"/api/v1/analytics/accounts?month={current_month}")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["balance"] == "48000.00"
    assert data[0]["color"] == "#0066AE"


def test_networth_mixed_currency_accounts(client, monkeypatch):
    async def fetch_rate(from_currency: str, to_currency: str) -> float:
        return 15750.0

    monkeypatch.setattr(exchange_rate, "_fetch_exchange_rate", fetch_rate)

    usd_account = client.post(
        "/api/v1/accounts",
        json={
            "name": "USD Savings",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "USD",
        },
    )
    idr_account = client.post(
        "/api/v1/accounts",
        json={
            "name": "IDR Savings",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "IDR",
        },
    )

    client.post(
        "/api/v1/transactions",
        json={
            "account_id": usd_account.json()["id"],
            "date": "2026-09-01",
            "amount": "20",
            "type": "INCOME",
            "category": "SALARY",
            "note": "USD salary",
            "currency": "USD",
        },
    )
    client.post(
        "/api/v1/transactions",
        json={
            "account_id": idr_account.json()["id"],
            "date": "2026-09-01",
            "amount": "100000",
            "type": "INCOME",
            "category": "SALARY",
            "note": "IDR salary",
            "currency": "IDR",
        },
    )

    response = client.get("/api/v1/analytics/networth")
    assert response.status_code == 200
    data = response.json()
    assert data["total"] == "415000.00"
    balances_by_account = {
        account["name"]: account for account in data["per_account"]
    }
    assert balances_by_account["USD Savings"]["balance"] == "20.00"
    assert balances_by_account["USD Savings"]["currency"] == "USD"
    assert balances_by_account["USD Savings"]["idr_balance"] == "315000.00"
    assert balances_by_account["IDR Savings"]["balance"] == "100000.00"
    assert balances_by_account["IDR Savings"]["currency"] == "IDR"
    assert balances_by_account["IDR Savings"]["idr_balance"] == "100000.00"


def test_networth_with_usd_values_returns_503_without_exchange_rate(
    client, monkeypatch
):
    async def fail_fetch(from_currency: str, to_currency: str) -> float:
        raise HTTPException(status_code=503, detail="provider unavailable")

    monkeypatch.setattr(exchange_rate, "_fetch_exchange_rate", fail_fetch)
    client.post(
        "/api/v1/accounts",
        json={
            "name": "USD Savings",
            "bank": "BCA",
            "type": "SAVINGS",
            "color": "#0066AE",
            "currency": "USD",
        },
    )

    response = client.get("/api/v1/analytics/networth")

    assert response.status_code == 503
    assert "no cached rate exists" in response.json()["error"]


def test_spending_by_account_empty(client):
    # ── Act ───────────────────────────────────
    response = client.get("/api/v1/analytics/accounts?month=2026-01")

    # ── Assert ────────────────────────────────
    assert response.status_code == 200
    assert response.json() == []