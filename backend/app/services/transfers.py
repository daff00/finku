from datetime import date
from decimal import Decimal, InvalidOperation
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.errors import NotFoundError, ValidationError
from app.core.money import quantize_money, to_money
from app.core.query import scoped_query
from app.models.models import (
    Account,
    CategoryEnum,
    Transaction,
    TransactionTypeEnum,
)
from app.services.ledger import account_balance, require_nonnegative_balance
from app.services.transactions import _validate_idempotency_key


def create_transfer(
    db: Session,
    user_id: int,
    *,
    from_account_id: int,
    to_account_id: int,
    transfer_date: date,
    amount: Decimal | None = None,
    from_amount: Decimal | None = None,
    to_amount: Decimal | None = None,
    fee: Decimal = Decimal("0"),
    note: str = "",
    idempotency_key: str | None = None,
) -> list[Transaction]:
    if from_account_id == to_account_id:
        raise ValidationError("Cannot transfer to the same account")
    source = _get_active_account(db, user_id, from_account_id)
    destination = _get_active_account(db, user_id, to_account_id)
    fee_amount = _money_value(fee)
    if fee_amount < 0:
        raise ValidationError("Transfer fee cannot be negative")
    if len(note) > 255:
        raise ValidationError("Transfer note must be at most 255 characters")
    _validate_idempotency_key(idempotency_key)

    if source.currency == destination.currency:
        if amount is None or from_amount is not None or to_amount is not None:
            raise ValidationError(
                "A same-currency transfer requires one amount"
            )
        source_amount = destination_amount = _positive_amount(amount)
    else:
        if amount is not None or from_amount is None or to_amount is None:
            raise ValidationError(
                "A cross-currency transfer requires from_amount and to_amount"
            )
        source_amount = _positive_amount(from_amount)
        destination_amount = _positive_amount(to_amount)

    if idempotency_key is not None:
        existing_source = scoped_query(db, Transaction, user_id).filter(
            Transaction.idempotency_key == idempotency_key
        ).first()
        if existing_source is not None:
            return _replay_or_reject(
                db,
                user_id,
                existing_source,
                source=source,
                destination=destination,
                transfer_date=transfer_date,
                source_amount=source_amount,
                destination_amount=destination_amount,
                fee_amount=fee_amount,
                note=note,
            )

    group_id = str(uuid4())
    source_row = Transaction(
        user_id=user_id,
        account_id=source.id,
        date=transfer_date,
        amount=-source_amount,
        type=TransactionTypeEnum.TRANSFER,
        category=CategoryEnum.TRANSFER,
        note=note,
        currency=source.currency,
        transfer_group_id=group_id,
        idempotency_key=idempotency_key,
    )
    destination_row = Transaction(
        user_id=user_id,
        account_id=destination.id,
        date=transfer_date,
        amount=destination_amount,
        type=TransactionTypeEnum.TRANSFER,
        category=CategoryEnum.TRANSFER,
        note=note,
        currency=destination.currency,
        transfer_group_id=group_id,
    )
    rows = [source_row, destination_row]
    if fee_amount > 0:
        rows.append(
            Transaction(
                user_id=user_id,
                account_id=source.id,
                date=transfer_date,
                amount=-fee_amount,
                type=TransactionTypeEnum.EXPENSE,
                category=CategoryEnum.BILLS,
                note=f"{note} fee".strip(),
                currency=source.currency,
                transfer_group_id=group_id,
            )
        )

    try:
        db.add_all(rows)
        db.flush()
        require_nonnegative_balance(account_balance(db, user_id, source.id))
        account_balance(db, user_id, destination.id)
        return rows
    except Exception:
        db.rollback()
        raise


def _get_active_account(db: Session, user_id: int, account_id: int) -> Account:
    account = scoped_query(db, Account, user_id).filter(
        Account.id == account_id,
        Account.is_active.is_(True),
    ).first()
    if account is None:
        raise NotFoundError("Account not found")
    return account


def _replay_or_reject(
    db: Session,
    user_id: int,
    source_row: Transaction,
    *,
    source: Account,
    destination: Account,
    transfer_date: date,
    source_amount: Decimal,
    destination_amount: Decimal,
    fee_amount: Decimal,
    note: str,
) -> list[Transaction]:
    if (
        source_row.type != TransactionTypeEnum.TRANSFER
        or source_row.amount != -source_amount
        or source_row.account_id != source.id
        or source_row.currency != source.currency
        or source_row.date != transfer_date
        or source_row.note != note
        or source_row.transfer_group_id is None
    ):
        raise ValidationError("Idempotency-Key was already used with a different payload")

    rows = scoped_query(db, Transaction, user_id).filter(
        Transaction.transfer_group_id == source_row.transfer_group_id
    ).order_by(Transaction.id.asc()).all()
    transfer_rows = [row for row in rows if row.type == TransactionTypeEnum.TRANSFER]
    fee_rows = [
        row
        for row in rows
        if row.type == TransactionTypeEnum.EXPENSE
    ]
    matches = (
        len(transfer_rows) == 2
        and len(fee_rows) == (1 if fee_amount > 0 else 0)
        and any(
            row.account_id == destination.id
            and row.amount == destination_amount
            and row.date == transfer_date
            and row.note == note
            and row.currency == destination.currency
            for row in transfer_rows
            if row.id != source_row.id
        )
        and (
            not fee_rows
            or (
                fee_rows[0].amount == -fee_amount
                and fee_rows[0].account_id == source.id
                and fee_rows[0].currency == source.currency
                and fee_rows[0].note == f"{note} fee".strip()
            )
        )
    )
    if not matches:
        raise ValidationError("Idempotency-Key was already used with a different payload")
    return rows


def _positive_amount(value: Decimal | None) -> Decimal:
    if value is None:
        raise ValidationError("Transfer amount is required")
    amount = _money_value(value)
    if amount <= 0:
        raise ValidationError("Transfer amounts must be greater than zero")
    return amount


def _money_value(value: Decimal) -> Decimal:
    try:
        amount = to_money(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError("Money amount must be a decimal value") from exc
    if not amount.is_finite():
        raise ValidationError("Money amount must be finite")
    return quantize_money(amount)
