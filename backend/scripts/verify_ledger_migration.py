"""Verify old snapshot-based and new ledger-based account balances."""

from __future__ import annotations

import argparse
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path


WIB = timezone(timedelta(hours=7))
CENT = Decimal("0.01")


def _safe_db_path(raw_path: str) -> Path:
    path = Path(raw_path).expanduser().resolve()
    if path.name.casefold() == "finku.db":
        raise ValueError("Refusing to read the real finku.db")
    if "data" in (part.casefold() for part in path.parts):
        raise ValueError("Refusing to read a /data database")
    if not path.is_file():
        raise ValueError(f"Database does not exist: {path}")
    return path


def _parse_datetime(raw: str) -> datetime:
    normalized = raw.replace("Z", "+00:00")
    parsed = datetime.fromisoformat(normalized)
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _old_balance(connection: sqlite3.Connection, account_id: int) -> Decimal:
    snapshot = connection.execute(
        """
        SELECT amount, recorded_at
        FROM balances
        WHERE account_id = ?
        ORDER BY recorded_at DESC, id DESC
        LIMIT 1
        """,
        (account_id,),
    ).fetchone()

    snapshot_amount = Decimal("0")
    cutoff = date.min
    if snapshot:
        snapshot_amount = Decimal(str(snapshot[0]))
        cutoff = _parse_datetime(snapshot[1]).astimezone(WIB).date()

    transfer_pair_rows = connection.execute(
        """
        SELECT from_transaction_id, to_transaction_id
        FROM transfer_pairs
        """
    ).fetchall()
    outgoing_ids = {row[0] for row in transfer_pair_rows}
    incoming_ids = {row[1] for row in transfer_pair_rows}

    effect = Decimal("0")
    transaction_rows = connection.execute(
        """
        SELECT id, date, amount, type, direction
        FROM transactions
        WHERE account_id = ? AND date > ?
        """,
        (account_id, cutoff.isoformat()),
    ).fetchall()
    for transaction_id, _, raw_amount, txn_type, direction in transaction_rows:
        amount = Decimal(str(raw_amount))
        if txn_type == "INCOME":
            effect += amount
        elif txn_type == "EXPENSE":
            effect -= amount
        elif txn_type == "TRANSFER":
            is_outgoing = direction == "OUT" or (
                direction is None and transaction_id in outgoing_ids
            )
            is_incoming = direction == "IN" or (
                direction is None and transaction_id in incoming_ids
            )
            if is_outgoing:
                effect -= amount
            elif is_incoming:
                effect += amount

    return snapshot_amount + effect


def _new_balance(connection: sqlite3.Connection, account_id: int) -> Decimal:
    row = connection.execute(
        """
        SELECT COALESCE(SUM(amount), 0)
        FROM transactions
        WHERE account_id = ?
        """,
        (account_id,),
    ).fetchone()
    return Decimal(str(row[0]))


def _accounts(connection: sqlite3.Connection) -> list[tuple[int, str]]:
    return connection.execute(
        "SELECT id, name FROM accounts ORDER BY id"
    ).fetchall()


def verify(before_db: Path, after_db: Path) -> bool:
    before = sqlite3.connect(before_db)
    after = sqlite3.connect(after_db)
    try:
        before_accounts = _accounts(before)
        after_accounts = {
            account_id: name for account_id, name in _accounts(after)
        }
        mismatches = []

        print("account_id | account_name | old_balance | new_balance | result")
        print("-" * 72)
        for account_id, account_name in before_accounts:
            if account_id not in after_accounts:
                mismatches.append((account_id, account_name, "missing"))
                continue

            old_balance = _old_balance(before, account_id).quantize(CENT)
            new_balance = _new_balance(after, account_id).quantize(CENT)
            matches = old_balance == new_balance
            if not matches:
                mismatches.append((account_id, account_name, "mismatch"))
            print(
                f"{account_id:10d} | {account_name:<13} | "
                f"{old_balance:>11.2f} | {new_balance:>11.2f} | "
                f"{'MATCH' if matches else 'MISMATCH'}"
            )

        if mismatches:
            print(f"FAILED: {len(mismatches)} account(s) did not match")
            return False
        print(f"PASSED: {len(before_accounts)} account(s) matched to the cent")
        return True
    finally:
        before.close()
        after.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before-db", required=True)
    parser.add_argument("--after-db", required=True)
    args = parser.parse_args()

    try:
        before_db = _safe_db_path(args.before_db)
        after_db = _safe_db_path(args.after_db)
    except ValueError as exc:
        parser.error(str(exc))

    return 0 if verify(before_db, after_db) else 1


if __name__ == "__main__":
    raise SystemExit(main())
