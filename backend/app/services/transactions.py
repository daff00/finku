from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.money import quantize_money, to_money
from app.core.query import paginate, scoped_query
from app.core.time import today_in_jakarta
from app.models.models import (
    Account,
    CategoryEnum,
    CurrencyEnum,
    SourceEnum,
    Transaction,
    TransactionTypeEnum,
)
from app.services.ledger import account_balance, require_nonnegative_balance


def list_transactions(
    db: Session,
    user_id: int,
    *,
    account_id: int | None = None,
    transaction_type: TransactionTypeEnum | None = None,
    category: CategoryEnum | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    limit: int = 50,
    offset: int = 0,
) -> list[Transaction]:
    query = scoped_query(db, Transaction, user_id)
    if account_id is not None:
        query = query.filter(Transaction.account_id == account_id)
    if transaction_type is not None:
        query = query.filter(Transaction.type == transaction_type)
    if category is not None:
        query = query.filter(Transaction.category == category)
    if start_date is not None:
        query = query.filter(Transaction.date >= start_date)
    if end_date is not None:
        query = query.filter(Transaction.date <= end_date)
    return paginate(
        query.order_by(Transaction.date.desc(), Transaction.id.desc()),
        limit,
        offset,
    ).all()


def get_transaction(db: Session, user_id: int, transaction_id: int) -> Transaction:
    transaction = scoped_query(db, Transaction, user_id).filter(
        Transaction.id == transaction_id
    ).first()
    if transaction is None:
        raise NotFoundError("Transaction not found")
    return transaction


def create_transaction(
    db: Session,
    user_id: int,
    *,
    account_id: int,
    transaction_date: date,
    amount: Decimal,
    transaction_type: TransactionTypeEnum,
    category: CategoryEnum,
    note: str = "",
    currency: CurrencyEnum | None = None,
    source: SourceEnum = SourceEnum.MANUAL,
    idempotency_key: str | None = None,
) -> Transaction:
    positive_amount = _positive_amount(amount)
    if transaction_type not in (TransactionTypeEnum.INCOME, TransactionTypeEnum.EXPENSE):
        raise ValidationError("Ordinary transactions must be INCOME or EXPENSE")
    if len(note) > 255:
        raise ValidationError("Transaction note must be at most 255 characters")
    _validate_idempotency_key(idempotency_key)

    account = _get_active_account(db, user_id, account_id)
    transaction_currency = currency or account.currency
    if transaction_currency != account.currency:
        raise ValidationError("Transaction currency must match the account currency")
    signed_amount = (
        positive_amount
        if transaction_type == TransactionTypeEnum.INCOME
        else -positive_amount
    )

    if idempotency_key is not None:
        existing = scoped_query(db, Transaction, user_id).filter(
            Transaction.idempotency_key == idempotency_key
        ).first()
        if existing is not None:
            if _same_transaction_payload(
                existing,
                account_id=account_id,
                transaction_date=transaction_date,
                amount=signed_amount,
                transaction_type=transaction_type,
                category=category,
                note=note,
                source=source,
                currency=transaction_currency,
            ):
                return existing
            raise ValidationError("Idempotency-Key was already used with a different payload")

    transaction = Transaction(
        user_id=user_id,
        account_id=account_id,
        date=transaction_date,
        amount=signed_amount,
        type=transaction_type,
        category=category,
        note=note,
        source=source,
        currency=transaction_currency,
        idempotency_key=idempotency_key,
    )
    try:
        db.add(transaction)
        db.flush()
        require_nonnegative_balance(account_balance(db, user_id, account_id))
        return transaction
    except Exception:
        db.rollback()
        raise


def update_transaction(
    db: Session,
    user_id: int,
    transaction_id: int,
    changes: dict[str, object],
) -> Transaction:
    transaction = get_transaction(db, user_id, transaction_id)
    if transaction.type == TransactionTypeEnum.TRANSFER:
        raise ConflictError("Transfer rows cannot be edited directly")

    allowed = {"date", "amount", "type", "category", "note"}
    if set(changes) - allowed:
        raise ValidationError("Unsupported transaction fields")
    new_type = changes.get("type", transaction.type)
    if new_type not in (TransactionTypeEnum.INCOME, TransactionTypeEnum.EXPENSE):
        raise ValidationError("Ordinary transactions must be INCOME or EXPENSE")
    new_amount = _positive_amount(changes.get("amount", abs(transaction.amount)))
    new_note = changes.get("note", transaction.note)
    if not isinstance(new_note, str) or len(new_note) > 255:
        raise ValidationError("Transaction note must be at most 255 characters")
    transaction_type = new_type
    transaction.amount = (
        new_amount
        if transaction_type == TransactionTypeEnum.INCOME
        else -new_amount
    )
    transaction.type = transaction_type
    for field in ("date", "category", "note"):
        if field in changes:
            setattr(transaction, field, changes[field])
    try:
        db.flush()
        require_nonnegative_balance(
            account_balance(db, user_id, transaction.account_id)
        )
        return transaction
    except Exception:
        db.rollback()
        raise


def delete_transaction(
    db: Session,
    user_id: int,
    transaction_id: int,
) -> bool:
    transaction = scoped_query(db, Transaction, user_id).filter(
        Transaction.id == transaction_id
    ).first()
    if transaction is None:
        return False

    affected_account_ids = {transaction.account_id}
    if transaction.type == TransactionTypeEnum.EXPENSE and transaction.transfer_group_id:
        raise ConflictError("Delete the transfer group instead of its fee row")

    if transaction.type == TransactionTypeEnum.TRANSFER:
        if not transaction.transfer_group_id:
            raise ConflictError("Transfer row has no transfer group")
        group_rows = scoped_query(db, Transaction, user_id).filter(
            Transaction.transfer_group_id == transaction.transfer_group_id
        ).all()
        affected_account_ids.update(row.account_id for row in group_rows)
        for row in group_rows:
            db.delete(row)
    else:
        db.delete(transaction)

    try:
        db.flush()
        for account_id in affected_account_ids:
            require_nonnegative_balance(account_balance(db, user_id, account_id))
        return True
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


def _positive_amount(value: object) -> Decimal:
    if isinstance(value, bool) or not isinstance(value, (Decimal, str, int)):
        raise ValidationError("Amount must be a decimal value")
    try:
        amount = to_money(value)
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError("Amount must be a decimal value") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValidationError("Amount must be greater than zero")
    rounded = quantize_money(amount)
    if rounded <= 0:
        raise ValidationError("Amount must be at least one cent")
    return rounded


def _validate_idempotency_key(key: str | None) -> None:
    if key is not None and (not key or len(key) > 64):
        raise ValidationError("Idempotency-Key must contain 1 to 64 characters")


def _same_transaction_payload(
    transaction: Transaction,
    *,
    account_id: int,
    transaction_date: date,
    amount: Decimal,
    transaction_type: TransactionTypeEnum,
    category: CategoryEnum,
    note: str,
    source: SourceEnum,
    currency: CurrencyEnum,
) -> bool:
    return (
        transaction.transfer_group_id is None
        and transaction.account_id == account_id
        and transaction.date == transaction_date
        and transaction.amount == amount
        and transaction.type == transaction_type
        and transaction.category == category
        and transaction.note == note
        and transaction.source == source
        and transaction.currency == currency
    )
