from datetime import date, timedelta, timezone
from decimal import Decimal

from sqlalchemy import and_, case, func
from sqlalchemy.orm import Session

from app.models.models import (
    Balance,
    Transaction,
    TransactionTypeEnum,
    TransferDirectionEnum,
    TransferPair,
)

WIB = timezone(timedelta(hours=7))


def compute_current_balance(db: Session, user_id: int, account_id: int) -> Decimal:
    """Return snapshot balance plus effects dated strictly after its calendar day."""
    latest_snapshot = (
        db.query(Balance)
        .filter(Balance.account_id == account_id, Balance.user_id == user_id)
        .order_by(Balance.recorded_at.desc(), Balance.id.desc())
        .first()
    )
    snapshot_amount = latest_snapshot.amount if latest_snapshot else Decimal("0")
    if latest_snapshot:
        recorded_at = latest_snapshot.recorded_at
        if recorded_at.tzinfo is None:
            recorded_at = recorded_at.replace(tzinfo=timezone.utc)
        snapshot_date = recorded_at.astimezone(WIB).date()
    else:
        snapshot_date = date.min

    outgoing_pair = (
        db.query(TransferPair.id)
        .filter(TransferPair.from_transaction_id == Transaction.id)
        .exists()
    )
    incoming_pair = (
        db.query(TransferPair.id)
        .filter(TransferPair.to_transaction_id == Transaction.id)
        .exists()
    )
    transaction_effect = case(
        (Transaction.type == TransactionTypeEnum.INCOME, Transaction.amount),
        (Transaction.type == TransactionTypeEnum.EXPENSE, -Transaction.amount),
        (
            and_(
                Transaction.type == TransactionTypeEnum.TRANSFER,
                Transaction.direction == TransferDirectionEnum.IN,
            ),
            Transaction.amount,
        ),
        (
            and_(
                Transaction.type == TransactionTypeEnum.TRANSFER,
                Transaction.direction == TransferDirectionEnum.OUT,
            ),
            -Transaction.amount,
        ),
        (
            and_(
                Transaction.type == TransactionTypeEnum.TRANSFER,
                Transaction.direction.is_(None),
                incoming_pair,
            ),
            Transaction.amount,
        ),
        (
            and_(
                Transaction.type == TransactionTypeEnum.TRANSFER,
                Transaction.direction.is_(None),
                outgoing_pair,
            ),
            -Transaction.amount,
        ),
        else_=Decimal("0"),
    )
    effects = (
        db.query(func.coalesce(func.sum(transaction_effect), Decimal("0")))
        .filter(
            Transaction.account_id == account_id,
            Transaction.user_id == user_id,
            Transaction.date > snapshot_date,
        )
        .scalar()
    )
    return Decimal(str(snapshot_amount)) + Decimal(str(effects or 0))
