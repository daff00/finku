import shutil
import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from app.core.config import settings
from scripts.verify_ledger_migration import verify


OLD_REVISION = "b0689d2c4b51"


def _create_old_database(path: Path) -> None:
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE alembic_version (
            version_num VARCHAR(32) NOT NULL
        );
        INSERT INTO alembic_version VALUES ('b0689d2c4b51');

        CREATE TABLE users (
            id INTEGER PRIMARY KEY,
            username VARCHAR(50) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL,
            display_name VARCHAR(100) NOT NULL,
            is_active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL
        );
        CREATE TABLE accounts (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            parent_id INTEGER,
            account_number VARCHAR(4),
            name VARCHAR(100) NOT NULL,
            bank VARCHAR(30) NOT NULL,
            type VARCHAR(30) NOT NULL,
            color VARCHAR(20) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            is_active BOOLEAN NOT NULL,
            created_at DATETIME NOT NULL
        );
        CREATE TABLE balances (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL,
            amount NUMERIC(18,2) NOT NULL,
            recorded_at DATETIME NOT NULL
        );
        CREATE TABLE transactions (
            id INTEGER PRIMARY KEY,
            user_id INTEGER NOT NULL,
            account_id INTEGER NOT NULL,
            date DATE NOT NULL,
            amount NUMERIC(18,2) NOT NULL,
            type VARCHAR(30) NOT NULL,
            category VARCHAR(30) NOT NULL,
            note VARCHAR(255) NOT NULL,
            source VARCHAR(30) NOT NULL,
            currency VARCHAR(3) NOT NULL,
            ref_id VARCHAR(255) UNIQUE,
            original_amount NUMERIC(18,2),
            original_currency VARCHAR(3),
            created_at DATETIME NOT NULL,
            direction VARCHAR(10)
        );
        CREATE TABLE transfer_pairs (
            id INTEGER PRIMARY KEY,
            from_transaction_id INTEGER NOT NULL,
            to_transaction_id INTEGER NOT NULL,
            fee_transaction_id INTEGER,
            created_at DATETIME NOT NULL
        );
        """
    )
    connection.execute(
        """
        INSERT INTO users
        VALUES (1, 'testuser', 'hash', 'Test User', 1,
                '2026-01-01T00:00:00+00:00')
        """
    )
    accounts = [
        (1, 1, None, None, "BCA Main", "BCA", "SAVINGS", "#0066AE", "IDR", 1,
         "2026-01-01T00:00:00+00:00"),
        (2, 1, None, None, "Cash", "CASH", "SAVINGS", "#0066AE", "IDR", 1,
         "2026-01-01T00:00:00+00:00"),
        (3, 1, None, None, "USD Wallet", "BCA", "SAVINGS", "#0066AE", "USD", 1,
         "2026-01-01T00:00:00+00:00"),
        (4, 1, None, None, "No Transactions", "OTHER", "SAVINGS", "#0066AE",
         "IDR", 1, "2026-01-01T00:00:00+00:00"),
        (5, 1, None, None, "Duplicate", "BCA", "SAVINGS", "#0066AE", "IDR", 1,
         "2026-01-01T00:00:00+00:00"),
        (6, 1, None, None, "Duplicate", "BCA", "SAVINGS", "#0066AE", "IDR", 1,
         "2026-01-01T00:00:00+00:00"),
        (7, 1, None, None, "Fee Source", "BCA", "SAVINGS", "#0066AE", "IDR", 1,
         "2026-01-01T00:00:00+00:00"),
        (8, 1, None, None, "Fee Destination", "JAGO", "POCKET", "#00B14F",
         "IDR", 1, "2026-01-01T00:00:00+00:00"),
    ]
    connection.executemany(
        """
        INSERT INTO accounts
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        accounts,
    )
    connection.executemany(
        "INSERT INTO balances VALUES (?, ?, ?, ?, ?)",
        [
            (1, 1, 1, "553670.65", "2026-11-28T08:42:00+00:00"),
            (2, 1, 3, "50", "2026-11-28T08:42:00+00:00"),
            (3, 1, 7, "100000", "2026-11-28T08:42:00+00:00"),
        ],
    )
    transactions = [
        (1, 1, 1, "2026-11-27", "100000", "INCOME", "SALARY", "Saldo",
         "MANUAL", "IDR", "old1", "100000", "IDR",
         "2026-11-27T00:00:00+00:00", None),
        (2, 1, 1, "2026-11-29", "10000", "EXPENSE", "FOOD", "Expense",
         "MANUAL", "IDR", "old2", None, None,
         "2026-11-29T00:00:00+00:00", None),
        (3, 1, 1, "2026-11-29", "400000", "TRANSFER", "TRANSFER",
         "BCA to Cash", "MANUAL", "IDR", "old3", None, None,
         "2026-11-29T00:00:00+00:00", "OUT"),
        (4, 1, 2, "2026-11-28", "76000", "INCOME", "OTHER", "Cash income",
         "MANUAL", "IDR", "old4", None, None,
         "2026-11-28T00:00:00+00:00", None),
        (5, 1, 2, "2026-11-29", "400000", "TRANSFER", "TRANSFER",
         "Cash receive", "MANUAL", "IDR", "old5", None, None,
         "2026-11-29T00:00:00+00:00", "IN"),
        (6, 1, 3, "2026-11-29", "5", "EXPENSE", "FOOD", "USD expense",
         "MANUAL", "USD", "old6", None, None,
         "2026-11-29T00:00:00+00:00", None),
        (7, 1, 7, "2026-11-29", "20000", "TRANSFER", "TRANSFER",
         "Fee source", "MANUAL", "IDR", "old7", None, None,
         "2026-11-29T00:00:00+00:00", "OUT"),
        (8, 1, 8, "2026-11-29", "20000", "TRANSFER", "TRANSFER",
         "Fee destination", "MANUAL", "IDR", "old8", None, None,
         "2026-11-29T00:00:00+00:00", "IN"),
        (9, 1, 7, "2026-11-29", "1000", "EXPENSE", "OTHER",
         "BI-FAST fee", "MANUAL", "IDR", "old9", None, None,
         "2026-11-29T00:00:00+00:00", None),
        (10, 1, 5, "2026-11-29", "100", "INCOME", "OTHER",
         "Duplicate account 5 transaction", "MANUAL", "IDR", "old10",
         None, None, "2026-11-29T00:00:00+00:00", None),
        (11, 1, 6, "2026-11-29", "200", "INCOME", "OTHER",
         "Duplicate account 6 transaction", "MANUAL", "IDR", "old11",
         None, None, "2026-11-29T00:00:00+00:00", None),
    ]
    connection.executemany(
        """
        INSERT INTO transactions
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        transactions,
    )
    connection.executemany(
        "INSERT INTO transfer_pairs VALUES (?, ?, ?, ?, ?)",
        [
            (1, 3, 5, None, "2026-11-29T00:00:00+00:00"),
            (2, 7, 8, 9, "2026-11-29T00:00:00+00:00"),
        ],
    )
    connection.commit()
    connection.close()


@pytest.fixture
def migrated_fixture(tmp_path: Path, monkeypatch):
    before_db = tmp_path / "before.db"
    after_db = tmp_path / "after.db"
    _create_old_database(before_db)
    shutil.copy(before_db, after_db)

    url = f"sqlite:///{after_db.as_posix()}"
    monkeypatch.setattr(settings, "DATABASE_URL", url)
    config = Config("alembic.ini")
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")
    return before_db, after_db


def test_migration_fixture_verifier_passes(migrated_fixture):
    before_db, after_db = migrated_fixture
    assert verify(
        before_db,
        after_db,
        usd_rate=Decimal("16000"),
    )


def test_null_original_metadata_does_not_add_note_suffix(migrated_fixture):
    _, after_db = migrated_fixture
    connection = sqlite3.connect(after_db)
    try:
        note = connection.execute(
            "SELECT note FROM transactions WHERE id = 2"
        ).fetchone()[0]
    finally:
        connection.close()

    assert note == "Expense"
    assert "Original:" not in note


def test_verifier_fails_for_flipped_transfer_sign(migrated_fixture, tmp_path):
    before_db, after_db = migrated_fixture
    corrupted = tmp_path / "flipped.db"
    shutil.copy(after_db, corrupted)
    connection = sqlite3.connect(corrupted)
    connection.execute(
        """
        UPDATE transactions
        SET amount = ABS(amount)
        WHERE transfer_group_id = (
            SELECT transfer_group_id
            FROM transactions
            WHERE type = 'TRANSFER' AND amount < 0
            LIMIT 1
        )
          AND amount < 0
        """
    )
    connection.commit()
    connection.close()
    assert not verify(
        before_db,
        corrupted,
        usd_rate=Decimal("16000"),
    )


def test_verifier_fails_for_wrong_opening_adjustment(
    migrated_fixture,
    tmp_path,
):
    before_db, after_db = migrated_fixture
    corrupted = tmp_path / "opening.db"
    shutil.copy(after_db, corrupted)
    connection = sqlite3.connect(corrupted)
    connection.execute(
        """
        UPDATE transactions
        SET amount = amount + 0.01
        WHERE source = 'MIGRATION'
          AND type = 'ADJUSTMENT'
          AND category = 'ADJUSTMENT'
        """
    )
    connection.commit()
    connection.close()
    assert not verify(
        before_db,
        corrupted,
        usd_rate=Decimal("16000"),
    )


def test_verifier_fails_for_missing_account(migrated_fixture, tmp_path):
    before_db, after_db = migrated_fixture
    corrupted = tmp_path / "missing.db"
    shutil.copy(after_db, corrupted)
    connection = sqlite3.connect(corrupted)
    connection.execute("DELETE FROM accounts WHERE id = 4")
    connection.commit()
    connection.close()
    assert not verify(
        before_db,
        corrupted,
        usd_rate=Decimal("16000"),
    )
