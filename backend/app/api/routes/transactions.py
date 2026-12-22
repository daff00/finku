from datetime import date

from fastapi import APIRouter, Header, Query, Request, Response

from app.core.dependencies import CurrentUser, DbSession
from app.core.errors import ValidationError
from app.core.rate_limit import transactions_limit
from app.core.time import month_range, parse_month
from app.models.models import CategoryEnum, TransactionTypeEnum
from app.schemas.schemas import TransactionCreate, TransactionOut, TransactionUpdate, TransferCreate
from app.services.transactions import (
    create_transaction as create_transaction_service,
    delete_transaction as delete_transaction_service,
    get_transaction,
    list_transactions,
    update_transaction as update_transaction_service,
)
from app.services.transfers import create_transfer as create_transfer_service

router = APIRouter(prefix="/transactions", tags=["transactions"])


@router.post("/transfer", response_model=list[TransactionOut], status_code=201)
@transactions_limit
def create_transfer(
    request: Request,
    response: Response,
    payload: TransferCreate,
    current_user: CurrentUser,
    db: DbSession,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    rows = create_transfer_service(
        db,
        current_user.id,
        from_account_id=payload.from_account_id,
        to_account_id=payload.to_account_id,
        transfer_date=payload.date,
        amount=payload.amount,
        from_amount=payload.from_amount,
        to_amount=payload.to_amount,
        fee=payload.fee,
        note=payload.note,
        idempotency_key=idempotency_key,
    )
    db.commit()
    for row in rows:
        db.refresh(row)
    return rows


@router.get("", response_model=list[TransactionOut])
@transactions_limit
def get_transactions(
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
    account_id: int | None = None,
    type: TransactionTypeEnum | None = None,
    category: CategoryEnum | None = None,
    month: str | None = None,
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    start_date: date | None = None
    end_date: date | None = None
    if month is not None:
        try:
            year, month_number = parse_month(month)
        except ValueError as exc:
            raise ValidationError("Month must use YYYY-MM") from exc
        start_date, end_date = month_range(year, month_number)
    return list_transactions(
        db,
        current_user.id,
        account_id=account_id,
        transaction_type=type,
        category=category,
        start_date=start_date,
        end_date=end_date,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=TransactionOut, status_code=201)
@transactions_limit
def create_transaction(
    request: Request,
    response: Response,
    payload: TransactionCreate,
    current_user: CurrentUser,
    db: DbSession,
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    transaction = create_transaction_service(
        db,
        current_user.id,
        account_id=payload.account_id,
        transaction_date=payload.date,
        amount=payload.amount,
        transaction_type=payload.type,
        category=payload.category,
        note=payload.note,
        currency=payload.currency,
        idempotency_key=idempotency_key,
    )
    db.commit()
    db.refresh(transaction)
    return transaction


@router.get("/{transaction_id}", response_model=TransactionOut)
@transactions_limit
def get_transaction_route(
    transaction_id: int,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
):
    return get_transaction(db, current_user.id, transaction_id)


@router.patch("/{transaction_id}", response_model=TransactionOut)
@transactions_limit
def update_transaction(
    transaction_id: int,
    request: Request,
    response: Response,
    payload: TransactionUpdate,
    current_user: CurrentUser,
    db: DbSession,
):
    transaction = update_transaction_service(
        db,
        current_user.id,
        transaction_id,
        payload.model_dump(exclude_unset=True, exclude_none=True),
    )
    db.commit()
    db.refresh(transaction)
    return transaction


@router.delete("/{transaction_id}", status_code=204)
@transactions_limit
def delete_transaction(
    transaction_id: int,
    request: Request,
    response: Response,
    current_user: CurrentUser,
    db: DbSession,
):
    delete_transaction_service(db, current_user.id, transaction_id)
    db.commit()
    return Response(status_code=204)
