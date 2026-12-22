from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy.orm import Session

from app.core.errors import ConflictError, NotFoundError, ValidationError
from app.core.money import quantize_money, to_money
from app.core.query import paginate, scoped_query
from app.core.time import today_in_jakarta, utc_now
from app.models.models import (
    Account,
    AccountTypeEnum,
    BankEnum,
    CategoryEnum,
    CurrencyEnum,
    SourceEnum,
    Transaction,
    TransactionTypeEnum,
)
from app.services.ledger import account_balance


def list_accounts(
    db: Session,
    user_id: int,
    *,
    include_inactive: bool = False,
    limit: int = 100,
    offset: int = 0,
) -> list[Account]:
    query = scoped_query(db, Account, user_id)
    if not include_inactive:
        query = query.filter(Account.is_active.is_(True))
    return paginate(query.order_by(Account.created_at.asc()), limit, offset).all()


def get_account(db: Session, user_id: int, account_id: int) -> Account:
    account = scoped_query(db, Account, user_id).filter(
        Account.id == account_id
    ).first()
    if account is None:
        raise NotFoundError("Account not found")
    return account


def create_account(
    db: Session,
    user_id: int,
    *,
    name: str,
    bank: BankEnum,
    account_type: AccountTypeEnum,
    color: str,
    currency: CurrencyEnum = CurrencyEnum.IDR,
    parent_id: int | None = None,
    account_number: str | None = None,
) -> Account:
    normalized_name = name.strip()
    if not normalized_name:
        raise ValidationError("Account name cannot be empty")
    if len(normalized_name) > 100:
        raise ValidationError("Account name must be at most 100 characters")
    if len(color) > 20:
        raise ValidationError("Account color must be at most 20 characters")
    if account_number is not None and len(account_number) > 4:
        raise ValidationError("Account number must be at most 4 characters")

    _ensure_unique_name(db, user_id, normalized_name, currency)
    if parent_id is not None:
        parent = get_account(db, user_id, parent_id)
        if not parent.is_active:
            raise ValidationError("Parent account must be active")

    account = Account(
        user_id=user_id,
        name=normalized_name,
        bank=bank,
        type=account_type,
        color=color,
        currency=currency,
        parent_id=parent_id,
        account_number=account_number,
    )
    try:
        db.add(account)
        db.flush()
        return account
    except Exception:
        db.rollback()
        raise


def update_account(
    db: Session,
    user_id: int,
    account_id: int,
    changes: dict[str, object],
) -> Account:
    account = get_account(db, user_id, account_id)
    allowed = {"name", "color", "currency", "parent_id", "account_number", "is_active"}
    unknown = set(changes) - allowed
    if unknown:
        raise ValidationError("Unsupported account fields")

    updated_name = changes.get("name", account.name)
    if not isinstance(updated_name, str) or not updated_name.strip():
        raise ValidationError("Account name cannot be empty")
    updated_name = updated_name.strip()
    if len(updated_name) > 100:
        raise ValidationError("Account name must be at most 100 characters")
    updated_currency = changes.get("currency", account.currency)
    if not isinstance(updated_currency, CurrencyEnum):
        raise ValidationError("Invalid account currency")
    if (
        updated_currency != account.currency
        and scoped_query(db, Transaction, user_id)
        .filter(Transaction.account_id == account_id)
        .first()
        is not None
    ):
        raise ConflictError("Account currency cannot change after ledger entries exist")
    if changes.get("parent_id") is not None:
        parent_id = changes["parent_id"]
        if isinstance(parent_id, bool) or not isinstance(parent_id, int):
            raise ValidationError("Parent account ID must be an integer")
        if parent_id == account_id:
            raise ValidationError("An account cannot be its own parent")
        parent = get_account(db, user_id, parent_id)
        if not parent.is_active:
            raise ValidationError("Parent account must be active")
    color = changes.get("color", account.color)
    if not isinstance(color, str) or len(color) > 20:
        raise ValidationError("Account color must be at most 20 characters")
    account_number = changes.get("account_number", account.account_number)
    if account_number is not None and (
        not isinstance(account_number, str) or len(account_number) > 4
    ):
        raise ValidationError("Account number must be at most 4 characters")

    is_active = changes.get("is_active", account.is_active)
    _ensure_unique_name(
        db,
        user_id,
        updated_name,
        updated_currency,
        exclude_id=account_id,
        active=bool(is_active),
    )
    account.name = updated_name
    for field in allowed - {"name"}:
        if field in changes:
            setattr(account, field, changes[field])
    try:
        db.flush()
        return account
    except Exception:
        db.rollback()
        raise


def delete_account(db: Session, user_id: int, account_id: int) -> bool:
    account = scoped_query(db, Account, user_id).filter(
        Account.id == account_id
    ).first()
    if account is None or not account.is_active:
        return False
    has_transactions = scoped_query(db, Transaction, user_id).filter(
        Transaction.account_id == account_id
    ).first()
    if has_transactions is not None:
        raise ConflictError("Cannot delete an account with ledger entries")
    has_children = scoped_query(db, Account, user_id).filter(
        Account.parent_id == account_id
    ).first()
    if has_children is not None:
        raise ConflictError("Cannot delete an account with child accounts")
    account.is_active = False
    try:
        db.flush()
        return True
    except Exception:
        db.rollback()
        raise


def create_balance_adjustment(
    db: Session,
    user_id: int,
    account_id: int,
    reported_balance: Decimal,
    *,
    note: str,
    adjustment_date: date | None = None,
) -> Transaction | None:
    account = get_account(db, user_id, account_id)
    try:
        target = quantize_money(to_money(reported_balance))
    except (InvalidOperation, TypeError, ValueError) as exc:
        raise ValidationError("Reported balance must be a decimal value") from exc
    if not target.is_finite() or target < 0:
        raise ValidationError("Reported balance cannot be negative")
    if len(note) > 255:
        raise ValidationError("Adjustment note must be at most 255 characters")

    amount = quantize_money(target - account_balance(db, user_id, account_id))
    if amount == 0:
        return None

    adjustment = Transaction(
        user_id=user_id,
        account_id=account_id,
        date=adjustment_date or today_in_jakarta(),
        amount=amount,
        type=TransactionTypeEnum.ADJUSTMENT,
        category=CategoryEnum.ADJUSTMENT,
        note=note,
        source=SourceEnum.MANUAL,
        currency=account.currency,
        created_at=utc_now(),
        updated_at=utc_now(),
    )
    try:
        db.add(adjustment)
        db.flush()
        resulting_balance = account_balance(db, user_id, account_id)
        if resulting_balance != target:
            raise ValidationError("Balance adjustment did not reconcile")
        return adjustment
    except Exception:
        db.rollback()
        raise


def _ensure_unique_name(
    db: Session,
    user_id: int,
    name: str,
    currency: CurrencyEnum,
    *,
    exclude_id: int | None = None,
    active: bool = True,
) -> None:
    if not active:
        return
    query = scoped_query(db, Account, user_id).filter(
        Account.name == name,
        Account.currency == currency,
        Account.is_active.is_(True),
    )
    if exclude_id is not None:
        query = query.filter(Account.id != exclude_id)
    if query.first() is not None:
        raise ConflictError("An active account with this name and currency already exists")
