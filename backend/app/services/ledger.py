from datetime import date
from decimal import Decimal

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.core.errors import InsufficientFundsError, NotFoundError
from app.core.money import quantize_money
from app.core.query import scoped_query
from app.core.time import today_in_jakarta
from app.models.models import Account, Transaction


def account_balance(
    db: Session,
    user_id: int,
    account_id: int,
    *,
    as_of: date | None = None,
) -> Decimal:
    account = scoped_query(db, Account, user_id).filter(
        Account.id == account_id
    ).first()
    if account is None:
        raise NotFoundError("Account not found")

    balance_date = as_of if as_of is not None else today_in_jakarta()
    total = (
        scoped_query(db, Transaction, user_id)
        .filter(
            Transaction.account_id == account_id,
            Transaction.date <= balance_date,
        )
        .with_entities(func.coalesce(func.sum(Transaction.amount), 0))
        .scalar()
    )
    return quantize_money(Decimal(str(total or 0)))


def require_nonnegative_balance(balance: Decimal) -> None:
    if balance < 0:
        raise InsufficientFundsError("Mutation would make the account balance negative")
