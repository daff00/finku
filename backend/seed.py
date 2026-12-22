import os
import sys
from datetime import date
from decimal import Decimal
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.passwords import hash_password
from app.models.models import (
    Account,
    AccountTypeEnum,
    BankEnum,
    CategoryEnum,
    CurrencyEnum,
    SourceEnum,
    Transaction,
    TransactionTypeEnum,
    User,
)


def _add_transaction(
    db: Session,
    user: User,
    account: Account,
    tx_date: date,
    amount: Decimal,
    tx_type: TransactionTypeEnum,
    category: CategoryEnum,
    note: str,
    *,
    transfer_group_id: str | None = None,
) -> Transaction:
    transaction = Transaction(
        user_id=user.id,
        account_id=account.id,
        date=tx_date,
        amount=amount,
        type=tx_type,
        category=category,
        note=note,
        source=SourceEnum.MANUAL,
        currency=account.currency,
        transfer_group_id=transfer_group_id,
    )
    db.add(transaction)
    return transaction


def _add_transfer(
    db: Session,
    user: User,
    source: Account,
    destination: Account,
    tx_date: date,
    amount: Decimal,
    note: str,
) -> None:
    group_id = str(uuid4())
    _add_transaction(
        db,
        user,
        source,
        tx_date,
        -amount,
        TransactionTypeEnum.TRANSFER,
        CategoryEnum.TRANSFER,
        f"Transfer to {destination.name}: {note}",
        transfer_group_id=group_id,
    )
    _add_transaction(
        db,
        user,
        destination,
        tx_date,
        amount,
        TransactionTypeEnum.TRANSFER,
        CategoryEnum.TRANSFER,
        f"Transfer from {source.name}: {note}",
        transfer_group_id=group_id,
    )


def seed(db: Session | None = None) -> None:
    if os.getenv("ENVIRONMENT", "development").casefold() == "production":
        print("ERROR: seed.py must not be run in production!")
        sys.exit(1)

    owns_session = db is None
    session = db if db is not None else SessionLocal()

    try:
        user = User(
            username="admin",
            password_hash=hash_password("admin"),
            display_name="Admin User",
        )
        session.add(user)
        session.flush()

        accounts = {
            "bca": Account(
                user_id=user.id,
                name="BCA Main",
                bank=BankEnum.BCA,
                type=AccountTypeEnum.SAVINGS,
                color="#0066AE",
                currency=CurrencyEnum.IDR,
                account_number="9012",
            ),
            "mandiri": Account(
                user_id=user.id,
                name="Mandiri Tabungan",
                bank=BankEnum.MANDIRI,
                type=AccountTypeEnum.SAVINGS,
                color="#F5A623",
                currency=CurrencyEnum.IDR,
                account_number="0123",
            ),
            "jago_main": Account(
                user_id=user.id,
                name="Jago - Main",
                bank=BankEnum.JAGO,
                type=AccountTypeEnum.POCKET,
                color="#00B14F",
                currency=CurrencyEnum.IDR,
                account_number="1234",
            ),
            "jago_liburan": Account(
                user_id=user.id,
                name="Jago - Liburan",
                bank=BankEnum.JAGO,
                type=AccountTypeEnum.POCKET,
                color="#00B14F",
                currency=CurrencyEnum.IDR,
                account_number="2345",
            ),
            "jago_darurat": Account(
                user_id=user.id,
                name="Jago - Darurat",
                bank=BankEnum.JAGO,
                type=AccountTypeEnum.POCKET,
                color="#00B14F",
                currency=CurrencyEnum.IDR,
                account_number="3456",
            ),
            "seabank": Account(
                user_id=user.id,
                name="Seabank",
                bank=BankEnum.SEABANK,
                type=AccountTypeEnum.SAVINGS,
                color="#FF5C00",
                currency=CurrencyEnum.IDR,
                account_number="4567",
            ),
            "ovo": Account(
                user_id=user.id,
                name="OVO",
                bank=BankEnum.OVO,
                type=AccountTypeEnum.EWALLET,
                color="#4C3494",
                currency=CurrencyEnum.IDR,
                account_number="5678",
            ),
            "gopay": Account(
                user_id=user.id,
                name="GoPay",
                bank=BankEnum.GOPAY,
                type=AccountTypeEnum.EWALLET,
                color="#00AED6",
                currency=CurrencyEnum.IDR,
                account_number="6789",
            ),
            "rdn": Account(
                user_id=user.id,
                name="Mandiri RDN",
                bank=BankEnum.MANDIRI_RDN,
                type=AccountTypeEnum.INVESTMENT,
                color="#E8750A",
                currency=CurrencyEnum.IDR,
                account_number="7890",
            ),
        }
        session.add_all(accounts.values())
        session.flush()

        initial_balances = {
            "bca": Decimal("32000000"),
            "mandiri": Decimal("8000000"),
            "jago_main": Decimal("12000000"),
            "jago_liburan": Decimal("5000000"),
            "jago_darurat": Decimal("2000000"),
            "seabank": Decimal("3000000"),
            "ovo": Decimal("1000000"),
            "gopay": Decimal("500000"),
            "rdn": Decimal("10000000"),
        }
        start_date = date(2026, 3, 1)
        for key, amount in initial_balances.items():
            _add_transaction(
                session,
                user,
                accounts[key],
                start_date,
                amount,
                TransactionTypeEnum.ADJUSTMENT,
                CategoryEnum.ADJUSTMENT,
                "Opening balance",
            )

        for month in range(3, 9):
            salary_date = date(2026, month, 25)
            _add_transaction(
                session,
                user,
                accounts["bca"],
                salary_date,
                Decimal("12500000"),
                TransactionTypeEnum.INCOME,
                CategoryEnum.SALARY,
                f"Salary {salary_date.strftime('%B %Y')}",
            )
            for key, amount, category, note in (
                ("bca", "250000", CategoryEnum.BILLS, "Monthly bills"),
                ("ovo", "50000", CategoryEnum.TRANSPORT, "Transit"),
                ("gopay", "75000", CategoryEnum.FOOD, "Meals"),
                ("rdn", "1000000", CategoryEnum.INVESTMENT, "Investment"),
            ):
                _add_transaction(
                    session,
                    user,
                    accounts[key],
                    date(2026, month, 10),
                    -Decimal(amount),
                    TransactionTypeEnum.EXPENSE,
                    category,
                    note,
                )

            _add_transfer(
                session,
                user,
                accounts["bca"],
                accounts["jago_main"],
                date(2026, month, 26),
                Decimal("2000000"),
                "Monthly allocation",
            )
            _add_transfer(
                session,
                user,
                accounts["jago_main"],
                accounts["jago_liburan"],
                date(2026, month, 27),
                Decimal("500000"),
                "Holiday savings",
            )
            _add_transfer(
                session,
                user,
                accounts["jago_main"],
                accounts["jago_darurat"],
                date(2026, month, 28),
                Decimal("300000"),
                "Emergency savings",
            )

        session.commit()
        print("Seeded 9 accounts and six months of ledger transactions.")
        print("Development login: admin / admin")
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


if __name__ == "__main__":
    seed()
