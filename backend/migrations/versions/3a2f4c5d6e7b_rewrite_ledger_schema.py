"""rewrite ledger schema

Revision ID: 3a2f4c5d6e7b
Revises: b0689d2c4b51
"""

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from typing import Sequence, Union
from uuid import uuid4

import sqlalchemy as sa
from alembic import op


revision: str = "3a2f4c5d6e7b"
down_revision: Union[str, Sequence[str], None] = "b0689d2c4b51"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

WIB = timezone(timedelta(hours=7))
CENT = Decimal("0.01")


def _parse_datetime(raw: str) -> datetime:
    parsed = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def _print_preflight(connection: sa.Connection) -> None:
    active_accounts = connection.execute(
        sa.text(
            """
            SELECT id, user_id, name, currency
            FROM accounts
            WHERE is_active = 1
            ORDER BY user_id, name, currency, id
            """
        )
    ).mappings().all()
    duplicate_groups: dict[tuple[int, str, str], list[int]] = {}
    for account in active_accounts:
        key = (account["user_id"], account["name"], account["currency"])
        duplicate_groups.setdefault(key, []).append(account["id"])
    duplicate_count = sum(
        len(ids) - 1 for ids in duplicate_groups.values() if len(ids) > 1
    )
    print(f"PREFLIGHT duplicate_active_accounts={duplicate_count}")
    for key, ids in duplicate_groups.items():
        if len(ids) > 1:
            print(
                "PREFLIGHT duplicate_active_account "
                f"user={key[0]} name={key[1]} currency={key[2]} ids={ids}"
            )

    original_count = connection.execute(
        sa.text(
            """
            SELECT COUNT(*)
            FROM transactions
            WHERE original_amount IS NOT NULL
               OR original_currency IS NOT NULL
            """
        )
    ).scalar_one()
    print(f"PREFLIGHT original_metadata_rows={original_count}")

    balance_candidates = connection.execute(
        sa.text(
            """
            SELECT id, note
            FROM transactions
            WHERE type = 'INCOME'
              AND (note LIKE '%Saldo%' OR note LIKE '%saldo%')
            ORDER BY id
            """
        )
    ).mappings().all()
    print(
        "PREFLIGHT balance_entry_candidates="
        f"{len(balance_candidates)}"
    )
    for row in balance_candidates:
        print(
            "PREFLIGHT balance_entry_candidate "
            f"id={row['id']} note={row['note']}"
        )

    malformed_pairs = connection.execute(
        sa.text(
            """
            SELECT tp.id
            FROM transfer_pairs tp
            LEFT JOIN transactions source_tx
              ON source_tx.id = tp.from_transaction_id
            LEFT JOIN transactions dest_tx
              ON dest_tx.id = tp.to_transaction_id
            WHERE source_tx.id IS NULL
               OR dest_tx.id IS NULL
               OR source_tx.user_id != dest_tx.user_id
            """
        )
    ).scalars().all()
    print(f"PREFLIGHT malformed_transfer_pairs={len(malformed_pairs)}")


def _resolve_duplicate_accounts(connection: sa.Connection) -> None:
    rows = connection.execute(
        sa.text(
            """
            SELECT id, user_id, name, currency
            FROM accounts
            WHERE is_active = 1
            ORDER BY user_id, name, currency, id
            """
        )
    ).mappings().all()
    used: set[tuple[int, str, str]] = set()
    for row in rows:
        key = (row["user_id"], row["name"], row["currency"])
        if key not in used:
            used.add(key)
            continue

        suffix_index = 2
        while True:
            suffix = f" ({suffix_index})"
            candidate = row["name"][: 100 - len(suffix)] + suffix
            candidate_key = (row["user_id"], candidate, row["currency"])
            if candidate_key not in used:
                break
            suffix_index += 1
        connection.execute(
            sa.text("UPDATE accounts SET name = :name WHERE id = :id"),
            {"name": candidate, "id": row["id"]},
        )
        print(
            "PREFLIGHT renamed_duplicate_account "
            f"id={row['id']} name={candidate}"
        )
        used.add(candidate_key)


def _migrate_transfer_groups(connection: sa.Connection) -> None:
    pairs = connection.execute(
        sa.text(
            """
            SELECT id, from_transaction_id, to_transaction_id,
                   fee_transaction_id
            FROM transfer_pairs
            ORDER BY id
            """
        )
    ).mappings().all()
    for pair in pairs:
        group_id = str(uuid4())
        for transaction_id, is_source in (
            (pair["from_transaction_id"], True),
            (pair["to_transaction_id"], False),
        ):
            transaction = connection.execute(
                sa.text(
                    """
                    SELECT id, amount, type
                    FROM transactions
                    WHERE id = :id
                    """
                ),
                {"id": transaction_id},
            ).mappings().one()
            signed = -abs(Decimal(str(transaction["amount"]))) if is_source else abs(
                Decimal(str(transaction["amount"]))
            )
            connection.execute(
                sa.text(
                    """
                    UPDATE transactions
                    SET amount = :amount,
                        transfer_group_id = :group_id
                    WHERE id = :id
                    """
                ),
                {
                    "amount": str(signed),
                    "group_id": group_id,
                    "id": transaction_id,
                },
            )

        if pair["fee_transaction_id"]:
            connection.execute(
                sa.text(
                    """
                    UPDATE transactions
                    SET amount = -ABS(amount),
                        transfer_group_id = :group_id
                    WHERE id = :id
                    """
                ),
                {
                    "group_id": group_id,
                    "id": pair["fee_transaction_id"],
                },
            )


def _append_original_metadata(connection: sa.Connection) -> None:
    rows = connection.execute(
        sa.text(
            """
            SELECT id, note, original_amount, original_currency
            FROM transactions
            WHERE original_amount IS NOT NULL
               OR original_currency IS NOT NULL
            ORDER BY id
            """
        )
    ).mappings().all()
    for row in rows:
        parts = []
        if row["original_amount"] is not None:
            parts.append(str(row["original_amount"]))
        if row["original_currency"] is not None:
            parts.append(str(row["original_currency"]))
        suffix = "Original: " + " ".join(parts)
        note = row["note"] or ""
        combined = f"{note} {suffix}".strip()
        if len(combined) > 255:
            combined = f"{note[: 255 - len(suffix) - 1]} {suffix}".strip()
        connection.execute(
            sa.text("UPDATE transactions SET note = :note WHERE id = :id"),
            {"note": combined, "id": row["id"]},
        )
    print(f"PREFLIGHT migrated_original_metadata_rows={len(rows)}")


def _old_current_balance(
    connection: sa.Connection,
    account_id: int,
) -> Decimal:
    snapshot = connection.execute(
        sa.text(
            """
            SELECT amount, recorded_at
            FROM balances
            WHERE account_id = :account_id
            ORDER BY recorded_at DESC, id DESC
            LIMIT 1
            """
        ),
        {"account_id": account_id},
    ).mappings().first()
    snapshot_amount = Decimal("0")
    cutoff = date.min
    if snapshot:
        snapshot_amount = Decimal(str(snapshot["amount"]))
        cutoff = _parse_datetime(snapshot["recorded_at"]).astimezone(WIB).date()

    pairs = connection.execute(
        sa.text(
            """
            SELECT from_transaction_id, to_transaction_id
            FROM transfer_pairs
            """
        )
    ).all()
    source_ids = {row[0] for row in pairs}

    effect = Decimal("0")
    rows = connection.execute(
        sa.text(
            """
            SELECT id, amount, type
            FROM transactions
            WHERE account_id = :account_id
              AND date > :cutoff
            """
        ),
        {"account_id": account_id, "cutoff": cutoff.isoformat()},
    ).mappings().all()
    for row in rows:
        amount = Decimal(str(row["amount"]))
        if row["type"] == "INCOME":
            effect += amount
        elif row["type"] == "EXPENSE":
            effect -= amount
        elif row["type"] == "TRANSFER":
            is_source = row["id"] in source_ids
            effect += -amount if is_source else amount
    return snapshot_amount + effect


def _create_opening_adjustments(connection: sa.Connection) -> None:
    accounts = connection.execute(
        sa.text(
            """
            SELECT id, created_at
            FROM accounts
            ORDER BY id
            """
        )
    ).mappings().all()
    pairs = connection.execute(
        sa.text(
            """
            SELECT from_transaction_id, to_transaction_id
            FROM transfer_pairs
            """
        )
    ).all()
    source_ids = {row[0] for row in pairs}

    for account in accounts:
        tx_rows = connection.execute(
            sa.text(
                """
                SELECT id, date, amount, type
                FROM transactions
                WHERE account_id = :account_id
                ORDER BY date, id
                """
            ),
            {"account_id": account["id"]},
        ).mappings().all()
        if tx_rows:
            opening_date = tx_rows[0]["date"]
        else:
            opening_date = _parse_datetime(account["created_at"]).astimezone(
                WIB
            ).date().isoformat()

        signed_total = Decimal("0")
        for row in tx_rows:
            amount = Decimal(str(row["amount"]))
            if row["type"] == "INCOME":
                signed_total += amount
            elif row["type"] == "EXPENSE":
                signed_total -= amount
            elif row["type"] == "TRANSFER":
                is_source = row["id"] in source_ids
                signed_total += -amount if is_source else amount

        old_balance = _old_current_balance(connection, account["id"])
        adjustment = (old_balance - signed_total).quantize(CENT)
        if adjustment == 0:
            continue
        connection.execute(
            sa.text(
                """
                INSERT INTO transactions (
                    user_id, account_id, date, amount, type, category,
                    note, source, currency, created_at, updated_at
                )
                SELECT user_id, :account_id, :date, :amount,
                       'ADJUSTMENT', 'ADJUSTMENT',
                       'Opening adjustment from legacy balance',
                       'MIGRATION', currency, :created_at, :created_at
                FROM accounts
                WHERE id = :account_id
                """
            ),
            {
                "account_id": account["id"],
                "date": opening_date,
                "amount": str(adjustment),
                "created_at": account["created_at"],
            },
        )


def upgrade() -> None:
    connection = op.get_bind()
    _print_preflight(connection)
    _resolve_duplicate_accounts(connection)
    _append_original_metadata(connection)

    connection.execute(
        sa.text(
            "UPDATE transactions SET source = 'MANUAL' "
            "WHERE source = 'CSV'"
        )
    )
    connection.execute(
        sa.text(
            "UPDATE transactions SET amount = ABS(amount) "
            "WHERE type = 'INCOME'"
        )
    )
    connection.execute(
        sa.text(
            "UPDATE transactions SET amount = -ABS(amount) "
            "WHERE type = 'EXPENSE'"
        )
    )

    with op.batch_alter_table("users") as batch_op:
        batch_op.add_column(
            sa.Column("token_version", sa.Integer(), nullable=False, server_default="0")
        )

    with op.batch_alter_table("transactions") as batch_op:
        batch_op.add_column(sa.Column("transfer_group_id", sa.String(36), nullable=True))
        batch_op.add_column(sa.Column("idempotency_key", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("source_row_hash", sa.String(64), nullable=True))
        batch_op.add_column(sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.alter_column(
            "type",
            existing_type=sa.Enum(
                "INCOME",
                "EXPENSE",
                "TRANSFER",
                name="transactiontypeenum",
            ),
            type_=sa.Enum(
                "INCOME",
                "EXPENSE",
                "TRANSFER",
                "ADJUSTMENT",
                name="transactiontypeenum",
            ),
        )
        batch_op.alter_column(
            "category",
            existing_type=sa.Enum(
                "FOOD",
                "TRANSPORT",
                "SHOPPING",
                "BILLS",
                "INVESTMENT",
                "SALARY",
                "ENTERTAINMENT",
                "HEALTH",
                "EDUCATION",
                "TRANSFER",
                "OTHER",
                name="categoryenum",
            ),
            type_=sa.Enum(
                "FOOD",
                "TRANSPORT",
                "SHOPPING",
                "BILLS",
                "INVESTMENT",
                "SALARY",
                "ENTERTAINMENT",
                "HEALTH",
                "EDUCATION",
                "TRANSFER",
                "ADJUSTMENT",
                "OTHER",
                name="categoryenum",
            ),
        )
        batch_op.alter_column(
            "source",
            existing_type=sa.Enum(
                "MANUAL",
                "CSV",
                "PDF",
                name="sourceenum",
            ),
            type_=sa.Enum(
                "MANUAL",
                "PDF",
                "MIGRATION",
                name="sourceenum",
            ),
        )
        batch_op.drop_column("ref_id")
        batch_op.drop_column("original_amount")
        batch_op.drop_column("original_currency")
        batch_op.drop_column("direction")

    connection.execute(
        sa.text(
            "UPDATE transactions SET updated_at = created_at "
            "WHERE updated_at IS NULL"
        )
    )
    _migrate_transfer_groups(connection)
    _create_opening_adjustments(connection)
    with op.batch_alter_table("transactions") as batch_op:
        batch_op.alter_column(
            "updated_at",
            existing_type=sa.DateTime(timezone=True),
            nullable=False,
        )
        batch_op.create_unique_constraint(
            "uq_transactions_user_idempotency",
            ["user_id", "idempotency_key"],
        )
        batch_op.create_unique_constraint(
            "uq_transactions_user_source_row_hash",
            ["user_id", "source_row_hash"],
        )
        batch_op.create_check_constraint(
            "ck_transactions_amount_not_zero",
            "amount != 0",
        )
        batch_op.create_check_constraint(
            "ck_transactions_income_positive",
            "(type != 'INCOME' OR amount > 0)",
        )
        batch_op.create_check_constraint(
            "ck_transactions_expense_negative",
            "(type != 'EXPENSE' OR amount < 0)",
        )
        batch_op.create_check_constraint(
            "ck_transactions_transfer_group",
            "(type != 'TRANSFER' OR transfer_group_id IS NOT NULL)",
        )

    op.drop_table("transfer_pairs")
    op.drop_table("balances")

    op.create_index(
        "ix_transactions_user_account_date",
        "transactions",
        ["user_id", "account_id", "date"],
    )
    op.create_index(
        "ix_transactions_user_type_date",
        "transactions",
        ["user_id", "type", "date"],
    )
    op.create_index(
        "ix_transactions_transfer_group",
        "transactions",
        ["transfer_group_id"],
    )
    op.create_index(
        "ix_accounts_user_is_active",
        "accounts",
        ["user_id", "is_active"],
    )
    op.create_index(
        "uq_accounts_active_user_name_currency",
        "accounts",
        ["user_id", "name", "currency"],
        unique=True,
        sqlite_where=sa.text("is_active = 1"),
    )


def downgrade() -> None:
    raise NotImplementedError(
        "Restore from the verified backup; downgrade is not supported."
    )
