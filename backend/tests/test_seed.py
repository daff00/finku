import pytest

import seed
from app.models.models import (
    Account,
    Transaction,
    TransactionTypeEnum,
)


def test_seed_refuses_production_environment_before_writing(
    monkeypatch, capsys
):
    monkeypatch.setenv("ENVIRONMENT", "production")
    monkeypatch.setattr(
        seed,
        "SessionLocal",
        lambda: pytest.fail("production guard must run before DB access"),
    )

    with pytest.raises(SystemExit) as exc_info:
        seed.seed()

    assert exc_info.value.code == 1
    assert "must not be run in production" in capsys.readouterr().out


def test_seed_writes_signed_ledger_data_to_injected_session(db):
    seed.seed(db)

    assert db.query(Account).count() == 9
    assert db.query(Transaction).count() == 75
    assert (
        db.query(Transaction)
        .filter(
            Transaction.type == TransactionTypeEnum.EXPENSE,
            Transaction.amount >= 0,
        )
        .count()
        == 0
    )
    assert (
        db.query(Transaction)
        .filter(
            Transaction.type == TransactionTypeEnum.INCOME,
            Transaction.amount <= 0,
        )
        .count()
        == 0
    )
    assert (
        db.query(Transaction)
        .filter(
            Transaction.type == TransactionTypeEnum.TRANSFER,
            Transaction.transfer_group_id.is_(None),
        )
        .count()
        == 0
    )
