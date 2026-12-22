"""Verify a temporary old-schema database against its migrated ledger copy."""

from __future__ import annotations

import argparse
import sqlite3
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path


WIB = timezone(timedelta(hours=7))
CENT = Decimal("0.01")
LARGE_ADJUSTMENT = Decimal("1000000")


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
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _accounts(connection: sqlite3.Connection) -> dict[int, tuple[str, str]]:
    return {
        row[0]: (row[1], row[2])
        for row in connection.execute(
            "SELECT id, name, currency FROM accounts ORDER BY id"
        )
    }


def _old_snapshot(
    connection: sqlite3.Connection,
    account_id: int,
) -> tuple[Decimal, date]:
    row = connection.execute(
        """
        SELECT amount, recorded_at
        FROM balances
        WHERE account_id = ?
        ORDER BY recorded_at DESC, id DESC
        LIMIT 1
        """,
        (account_id,),
    ).fetchone()
    if not row:
        return Decimal("0"), date.min
    return (
        Decimal(str(row[0])),
        _parse_datetime(row[1]).astimezone(WIB).date(),
    )


def _old_transfer_ids(connection: sqlite3.Connection) -> tuple[set[int], set[int]]:
    pairs = connection.execute(
        "SELECT from_transaction_id, to_transaction_id FROM transfer_pairs"
    ).fetchall()
    return (
        {row[0] for row in pairs},
        {row[1] for row in pairs},
    )


def _old_balance(connection: sqlite3.Connection, account_id: int) -> Decimal:
    snapshot, cutoff = _old_snapshot(connection, account_id)
    source_ids, destination_ids = _old_transfer_ids(connection)
    effect = Decimal("0")
    rows = connection.execute(
        """
        SELECT id, amount, type, direction
        FROM transactions
        WHERE account_id = ? AND date > ?
        """,
        (account_id, cutoff.isoformat()),
    )
    for transaction_id, raw_amount, txn_type, direction in rows:
        amount = Decimal(str(raw_amount))
        if txn_type == "INCOME":
            effect += amount
        elif txn_type == "EXPENSE":
            effect -= amount
        elif txn_type == "TRANSFER":
            is_source = direction == "OUT" or (
                direction is None and transaction_id in source_ids
            )
            is_destination = direction == "IN" or (
                direction is None and transaction_id in destination_ids
            )
            if is_source:
                effect -= amount
            elif is_destination:
                effect += amount
    return snapshot + effect


def _new_balance(connection: sqlite3.Connection, account_id: int) -> Decimal:
    row = connection.execute(
        "SELECT COALESCE(SUM(amount), 0) FROM transactions WHERE account_id = ?",
        (account_id,),
    ).fetchone()
    return Decimal(str(row[0]))


def _independent_opening_adjustment(
    connection: sqlite3.Connection,
    account_id: int,
) -> Decimal:
    snapshot, cutoff = _old_snapshot(connection, account_id)
    source_ids, destination_ids = _old_transfer_ids(connection)
    before_cutoff = Decimal("0")
    rows = connection.execute(
        """
        SELECT id, amount, type, direction
        FROM transactions
        WHERE account_id = ? AND date <= ?
        """,
        (account_id, cutoff.isoformat()),
    )
    for transaction_id, raw_amount, txn_type, direction in rows:
        amount = Decimal(str(raw_amount))
        if txn_type == "INCOME":
            before_cutoff += amount
        elif txn_type == "EXPENSE":
            before_cutoff -= amount
        elif txn_type == "TRANSFER":
            is_source = direction == "OUT" or (
                direction is None and transaction_id in source_ids
            )
            is_destination = direction == "IN" or (
                direction is None and transaction_id in destination_ids
            )
            if is_source:
                before_cutoff -= amount
            elif is_destination:
                before_cutoff += amount
    return snapshot - before_cutoff


def _old_transfer_effects(connection: sqlite3.Connection) -> dict[int, Decimal]:
    source_ids, destination_ids = _old_transfer_ids(connection)
    effects: dict[int, Decimal] = {}
    rows = connection.execute(
        "SELECT id, account_id, amount, direction FROM transactions "
        "WHERE type = 'TRANSFER'"
    )
    for transaction_id, account_id, raw_amount, direction in rows:
        amount = Decimal(str(raw_amount))
        is_source = direction == "OUT" or (
            direction is None and transaction_id in source_ids
        )
        is_destination = direction == "IN" or (
            direction is None and transaction_id in destination_ids
        )
        if is_source:
            effects[account_id] = effects.get(account_id, Decimal("0")) - amount
        elif is_destination:
            effects[account_id] = effects.get(account_id, Decimal("0")) + amount
    return effects


def _new_transfer_effects(connection: sqlite3.Connection) -> dict[int, Decimal]:
    effects: dict[int, Decimal] = {}
    rows = connection.execute(
        "SELECT account_id, amount FROM transactions WHERE type = 'TRANSFER'"
    )
    for account_id, raw_amount in rows:
        effects[account_id] = effects.get(account_id, Decimal("0")) + Decimal(
            str(raw_amount)
        )
    return effects


def _verify_transfer_groups(
    connection: sqlite3.Connection,
    accounts: dict[int, tuple[str, str]],
) -> list[str]:
    errors = []
    groups = connection.execute(
        """
        SELECT transfer_group_id
        FROM transactions
        WHERE type = 'TRANSFER'
        GROUP BY transfer_group_id
        """
    ).fetchall()
    for (group_id,) in groups:
        rows = connection.execute(
            """
            SELECT account_id, amount, type
            FROM transactions
            WHERE transfer_group_id = ?
            ORDER BY id
            """,
            (group_id,),
        ).fetchall()
        transfer_rows = [row for row in rows if row[2] == "TRANSFER"]
        fee_rows = [row for row in rows if row[2] == "EXPENSE"]
        if len(transfer_rows) != 2:
            errors.append(f"group {group_id}: expected 2 transfer rows")
            continue
        signs = [Decimal(str(row[1])) for row in transfer_rows]
        if signs[0] * signs[1] >= 0:
            errors.append(f"group {group_id}: transfer signs are not opposite")
        if any(Decimal(str(row[1])) >= 0 for row in fee_rows):
            errors.append(f"group {group_id}: fee row is not negative")
        currencies = [accounts[row[0]][1] for row in transfer_rows]
        if currencies[0] == currencies[1] and sum(signs) != 0:
            errors.append(f"group {group_id}: same-currency sum is not zero")
    return errors


def verify(
    before_db: Path,
    after_db: Path,
    *,
    usd_rate: Decimal,
) -> bool:
    before = sqlite3.connect(before_db)
    after = sqlite3.connect(after_db)
    errors: list[str] = []
    try:
        before_accounts = _accounts(before)
        after_accounts = _accounts(after)
        if before_accounts.keys() != after_accounts.keys():
            errors.append("account IDs differ")

        before_count = before.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]
        after_count = after.execute(
            "SELECT COUNT(*) FROM transactions"
        ).fetchone()[0]
        opening_count = after.execute(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE source = 'MIGRATION'
              AND type = 'ADJUSTMENT'
              AND category = 'ADJUSTMENT'
            """
        ).fetchone()[0]
        if after_count != before_count + opening_count:
            errors.append("transaction row count mismatch")

        before_income = Decimal(
            str(before.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM transactions "
                "WHERE type = 'INCOME'"
            ).fetchone()[0])
        )
        after_income = Decimal(
            str(after.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM transactions "
                "WHERE type = 'INCOME'"
            ).fetchone()[0])
        )
        if before_income != after_income:
            errors.append("income total mismatch")

        before_expense = Decimal(
            str(before.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM transactions "
                "WHERE type = 'EXPENSE'"
            ).fetchone()[0])
        )
        after_expense = Decimal(
            str(after.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM transactions "
                "WHERE type = 'EXPENSE'"
            ).fetchone()[0])
        )
        if before_expense != -after_expense:
            errors.append("absolute expense total mismatch")

        old_transfer = _old_transfer_effects(before)
        new_transfer = _new_transfer_effects(after)
        if old_transfer != new_transfer:
            errors.append("net transfer balance mismatch")

        errors.extend(_verify_transfer_groups(after, after_accounts))

        print(
            "account_id | account_name | old_native | new_native "
            "| old_idr | new_idr | result"
        )
        print("-" * 96)
        for account_id, (account_name, currency) in before_accounts.items():
            if account_id not in after_accounts:
                errors.append(f"account {account_id} missing")
                continue
            old_native = _old_balance(before, account_id).quantize(CENT)
            new_native = _new_balance(after, account_id).quantize(CENT)
            rate = usd_rate if currency == "USD" else Decimal("1")
            old_idr = (old_native * rate).quantize(CENT)
            new_idr = (new_native * rate).quantize(CENT)
            match = old_native == new_native and old_idr == new_idr
            if not match:
                errors.append(f"account {account_id} balance mismatch")

            opening_rows = after.execute(
                """
                SELECT amount
                FROM transactions
                WHERE account_id = ?
                  AND source = 'MIGRATION'
                  AND type = 'ADJUSTMENT'
                  AND category = 'ADJUSTMENT'
                """,
                (account_id,),
            ).fetchall()
            expected_opening = _independent_opening_adjustment(
                before,
                account_id,
            ).quantize(CENT)
            actual_opening = (
                sum((Decimal(str(row[0])) for row in opening_rows), Decimal("0"))
                .quantize(CENT)
            )
            if expected_opening != actual_opening:
                errors.append(f"account {account_id} opening adjustment mismatch")
            if (
                not before.execute(
                    "SELECT 1 FROM balances WHERE account_id = ? LIMIT 1",
                    (account_id,),
                ).fetchone()
                and abs(actual_opening) >= LARGE_ADJUSTMENT
            ):
                print(
                    f"WARNING account {account_id}: large opening adjustment "
                    "without a real snapshot"
                )

            print(
                f"{account_id:10d} | {account_name:<13} | "
                f"{old_native:>10.2f} | {new_native:>10.2f} | "
                f"{old_idr:>10.2f} | {new_idr:>10.2f} | "
                f"{'MATCH' if match else 'MISMATCH'}"
            )

        if errors:
            print(f"FAILED: {len(errors)} check(s)")
            for error in errors:
                print(f"- {error}")
            return False
        print(f"PASSED: {len(before_accounts)} account(s) matched")
        return True
    finally:
        before.close()
        after.close()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--before-db", required=True)
    parser.add_argument("--after-db", required=True)
    parser.add_argument("--usd-rate", required=True)
    args = parser.parse_args()
    try:
        before_db = _safe_db_path(args.before_db)
        after_db = _safe_db_path(args.after_db)
        usd_rate = Decimal(args.usd_rate)
    except (ValueError, ArithmeticError) as exc:
        parser.error(str(exc))
    return 0 if verify(before_db, after_db, usd_rate=usd_rate) else 1


if __name__ == "__main__":
    raise SystemExit(main())
