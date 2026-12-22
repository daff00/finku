from datetime import datetime, timedelta
from decimal import Decimal

from app.core.time import today_in_jakarta
from app.models.models import Transaction


def test_current_balance_starts_at_zero(client, sample_account):
    response = client.get(
        f"/api/v1/accounts/{sample_account['id']}/balance"
    )

    assert response.status_code == 200
    data = response.json()
    assert data["account_id"] == sample_account["id"]
    assert data["currency"] == "IDR"
    assert data["balance"] == "0.00"
    as_of = datetime.fromisoformat(data["as_of"].replace("Z", "+00:00"))
    assert as_of.utcoffset() == timedelta(0)


def test_adjust_reported_balance_creates_signed_ledger_entry(
    client, sample_account
):
    response = client.post(
        f"/api/v1/accounts/{sample_account['id']}/balance-adjustments",
        json={"reported_balance": "150000", "note": "Bank statement"},
    )

    assert response.status_code == 201
    adjustment = response.json()
    assert adjustment["type"] == "ADJUSTMENT"
    assert adjustment["amount"] == "150000.00"
    assert adjustment["note"] == "Bank statement"

    balance = client.get(
        f"/api/v1/accounts/{sample_account['id']}/balance"
    )
    assert balance.json()["balance"] == "150000.00"


def test_adjustment_can_reduce_reported_balance(client, sample_account):
    path = f"/api/v1/accounts/{sample_account['id']}/balance-adjustments"
    first = client.post(path, json={"reported_balance": "150000"})
    second = client.post(path, json={"reported_balance": "100000"})

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["amount"] == "-50000.00"
    balance = client.get(
        f"/api/v1/accounts/{sample_account['id']}/balance"
    )
    assert balance.json()["balance"] == "100000.00"


def test_zero_difference_adjustment_creates_no_row(
    client, sample_account, db
):
    response = client.post(
        f"/api/v1/accounts/{sample_account['id']}/balance-adjustments",
        json={"reported_balance": "0"},
    )

    assert response.status_code == 200
    assert response.json() is None
    assert db.query(Transaction).count() == 0


def test_adjustment_rejects_negative_reported_balance(client, sample_account):
    response = client.post(
        f"/api/v1/accounts/{sample_account['id']}/balance-adjustments",
        json={"reported_balance": "-1"},
    )

    assert response.status_code == 422


def test_balance_endpoint_hides_foreign_accounts(client, db):
    from app.models.models import Account, AccountTypeEnum, BankEnum, User

    other_user = User(
        username="balance-owner",
        password_hash="unused",
        display_name="Balance Owner",
    )
    db.add(other_user)
    db.flush()
    account = Account(
        user_id=other_user.id,
        name="Private account",
        bank=BankEnum.BCA,
        type=AccountTypeEnum.SAVINGS,
        color="#0066AE",
    )
    db.add(account)
    db.commit()

    response = client.get(f"/api/v1/accounts/{account.id}/balance")
    assert response.status_code == 404


def test_current_balance_excludes_future_dated_transactions(
    client, sample_account, db
):
    from app.models.models import (
        CategoryEnum,
        CurrencyEnum,
        TransactionTypeEnum,
    )

    future_date = today_in_jakarta() + timedelta(days=1)
    db.add(
        Transaction(
            user_id=1,
            account_id=sample_account["id"],
            date=future_date,
            amount=Decimal("1000"),
            type=TransactionTypeEnum.INCOME,
            category=CategoryEnum.OTHER,
            note="Future income",
            currency=CurrencyEnum.IDR,
        )
    )
    db.commit()

    response = client.get(
        f"/api/v1/accounts/{sample_account['id']}/balance"
    )
    assert response.status_code == 200
    assert response.json()["balance"] == "0.00"


def test_legacy_balance_snapshot_routes_are_removed(client):
    assert client.get("/api/v1/balances").status_code == 404
    assert client.post(
        "/api/v1/balances",
        json={"account_id": 1, "amount": "100"},
    ).status_code == 404
