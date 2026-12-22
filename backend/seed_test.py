import os
import sys

from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.passwords import hash_password
from app.models.models import (
    Account,
    AccountTypeEnum,
    BankEnum,
    CurrencyEnum,
    User,
)


def seed_empty(db: Session | None = None) -> None:
    if os.getenv("ENVIRONMENT", "development").casefold() == "production":
        print("ERROR: seed_test.py must not be run in production!")
        sys.exit(1)

    owns_session = db is None
    session = db if db is not None else SessionLocal()
    try:
        user = User(
            username="testuser",
            password_hash=hash_password("testpass"),
            display_name="Test User",
        )
        session.add(user)
        session.flush()

        bca = Account(
            user_id=user.id,
            name="BCA Main",
            bank=BankEnum.BCA,
            type=AccountTypeEnum.SAVINGS,
            color="#0066AE",
            currency=CurrencyEnum.IDR,
        )
        session.add(bca)
        session.commit()

        print("Created test user and zero-balance BCA account.")
        print("Development login: testuser / testpass")
    except Exception:
        session.rollback()
        raise
    finally:
        if owns_session:
            session.close()


if __name__ == "__main__":
    seed_empty()